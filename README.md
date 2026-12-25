# 客户门户快递追踪（增强）

Odoo 14 Enterprise 增强模块，依赖 `portal_express_tracking`。

在出库送货单的**产品行（详细信息 / Detailed Operations）**上直接录入快递单号与快递公司，支持一行多号、逐行单独查询物流、一次验证；客户门户按产品行分开显示各自的快递单号。

---

## 一、背景与原始行为

原始模块 `portal_express_tracking` 的快递单号只保存在**发货单表头** `stock.picking.carrier_tracking_ref`：

- 后台只能在发货单的“物流信息”里录入表头单号；
- 一个送货单有多个产品、多个淘宝店、多个快递时，只能把多个单号堆在表头；
- 门户订单页把表头单号解析后，显示在**每一个**产品行下面，无法按产品区分；
- 没有“产品行级快递公司”；
- 用户需要逐行填号、逐行验证，无法一次填完一次验证。

增强模块解决的正是这些问题，且**不修改 Odoo 核心代码**，全部通过继承实现。

---

## 二、修改原理

1. **单一数据源放在产品行（`stock.move`）**
   - 新增 `express_tracking_number` 与 `express_carrier_id`。
   - “一行一个号；多个号用分号 `;` 分隔”。
   - 一行多号仍由 `.split` 解析。

2. **在“详细信息”（`stock.move.line`）录入**
   - `stock.move.line` 上增加**可写 related 字段**，指回 `move_id` 的字段。
   - Odoo 的 related + `readonly=False` 会把写入透传到父级 `stock.move`，因此用户在 Detailed Operations 里填的值，本质仍保存在产品行上，不会出现两份数据。

3. **汇总回写表头，保持向后兼容**
   - 产品行单号变化时，自动汇总去重写回 `carrier_tracking_ref`。
   - 这样原模块的门户模板、表头“查询物流”按钮、旧订单逻辑继续可用。

4. **验证保护放在 `_action_done`**
   - Odoo 14 的所有验证路径（普通验证、Immediate Transfer、欠单确认）最终都会走到 `_action_done`。
   - 在这里统一拦截，能覆盖所有分支，避免未填单号的行被静默验证/关闭。

5. **复用现有模型**
   - 查询仍走 `express.tracking.wizard` / `express.tracking.cache`，不新增查询模型。
   - 仅为支持“行级快递公司”给 base 增加可选 `carrier` 参数（向后兼容）。

---

## 三、具体修改

### 3.1 base 模块 `portal_express_tracking`（向后兼容的小改动）

| 文件 | 修改 | 说明 |
|------|------|------|
| `models/express_tracking_cache.py` | `_get_or_query(..., carrier=None)` | 未传时仍用 `picking.carrier_id` |
| `wizard/tracking_wizard.py` | `_build_multi_tracking_vals(..., carrier=None)` | 透传 carrier 给查询与展示 |
| `wizard/tracking_wizard.py` | `_prepare_wizard_vals(..., carrier=None)` | 快递公司名称取传入的 carrier |
| `wizard/tracking_wizard.py` | 新增 `carrier_id` 字段 | 向导保存本次查询使用的承运商，刷新时沿用 |
| `wizard/tracking_wizard.py` | `action_refresh()` | 刷新时使用 `self.carrier_id or picking.carrier_id` |

> 这些改动都带默认值，原调用方不传 carrier 时行为与之前完全一致。

### 3.2 增强模块模型

#### `models/stock_move.py`

| 字段/方法 | 说明 |
|-----------|------|
| `express_tracking_number` | Char，`copy=False`；一行一个号，多号用 `;` 分隔 |
| `express_carrier_id` | Many2one `delivery.carrier`，行级快递公司 |
| `create()` | 创建时若带单号或快递公司，触发表头汇总 |
| `write()` | 写入单号或快递公司时触发表头汇总 |
| `action_track_express_move()` | 按产品行查询物流（单号 + 行级快递公司） |

#### `models/stock_move_line.py`

| 字段/方法 | 说明 |
|-----------|------|
| `express_tracking_number` | related 到 `move_id.express_tracking_number`，`readonly=False`，可在详细信息中编辑 |
| `express_carrier_id` | related 到 `move_id.express_carrier_id`，`readonly=False` |
| `action_track_express_line()` | 详细信息行级查询，优先使用本行快递公司，未填回退到发货单承运商 |

#### `models/stock_picking.py`

| 字段/方法 | 说明 |
|-----------|------|
| `express_carrier_names` | 计算字段（只读）：按产品行去重汇总非取消行的 `express_carrier_id`，用 `, ` 连接；无行物流商时回退 `carrier_id` |
| `_split_tracking_numbers(raw)` | 统一解析 `；，; , 空格 换行 Tab`，去中文前缀（ascii 清洗），过滤长度 < 6 |
| `_sync_carrier_tracking_ref()` | 汇总所有未取消产品行的单号，去重后用 `; ` 写回表头；同时把第一行的 `express_carrier_id` 写回 `carrier_id` |
| `_action_done()` | 仅对出库单生效的验证保护（见下） |

> 标准 `stock.picking.carrier_id` 是 Many2one，只能保存一个物流商，因此取第一行物流商以兼容 Odoo 原生按钮/报表条件；多物流商展示使用只读计算字段 `express_carrier_names`。

`_action_done` 保护规则：

1. 数量 > 0 但未填快递单号的产品行 -> 禁止验证，列出产品名；
2. 用户选择“不创建欠单”（`cancel_backorder`）且存在数量 <= 0 的未完成行 -> 禁止，提示改用“创建欠单”或先处理；
3. 选择“创建欠单”时放行，未完成行正常转入欠单。

### 3.3 视图修改

`views/stock_picking_views.xml` 继承两个详细信息树，在 `qty_done`（数量）后插入字段：

| 视图 | 使用场景 |
|------|----------|
| `stock.view_stock_move_line_detailed_operation_tree` | 发货单“详细信息”页 |
| `stock.view_stock_move_line_operation_tree` | 作业页“Detailed Operations”弹窗 |

插入内容：

- `express_tracking_number`（可选显示列）
- `express_carrier_id`（可选显示列）
- `action_track_express_line` 查询按钮（有单号才显示）

注意事项：

- 原来的“作业”页不再显示快递单号（已从 `move_ids_without_package` 移除）。
- Odoo 14 中 `column_invisible` 的字段路径**必须**是 `parent.xxx`，否则前端会在 `_evalColumnInvisibleFields` 报 `Cannot read properties of undefined (reading 'split')`。
  - 详细信息页父级是 `stock.picking`，使用 `parent.picking_type_code`；
  - 弹窗父级是 `stock.move`，使用 `parent.picking_code`。

表单与交货单报表：

- `views/stock_picking_views.xml` 继承 `delivery.view_picking_withcarrier_out_form`，在“发货信息”组的 `carrier_id` 后插入只读 `express_carrier_names`（标签“物流商”，显示全部物流商），并将 `carrier_id` 标签改为“主物流商”；
- 继承 Studio 交货单报表副本（`studio_customization.report_delivery_docu_*` copy_1/copy_2/copy_3），把 `o.carrier_id` / `o.carrier_id.display_name` 的显示替换为 `o.express_carrier_names or o.carrier_id.display_name`，使交货单报表“物流商:”显示全部物流商。

> 两个报表继承引用了生产环境 Studio 定制的交货单模板；若在无这些 Studio 视图的数据库安装，需要调整或移除这三个报表继承。

### 3.4 门户模板

`views/portal_templates.xml` 继承 `sale.sale_order_portal_content`，在销售订单表格中新增“交货单 / 快递单号”列，并把原生独立“交货单”列表并入产品行：

- 表头在“Products”后插入 `<th>交货单 / 快递单号</th>`；
- 每个产品行在 `td#product_name` 后插入一个单元格，按该行 move 对应的交货单逐张显示：交货单号（链接到 PDF）、日期、状态；
- 每张交货单下显示该产品行的快递单号与快递公司；
- 有行级单号时按 move 逐个渲染；没有时回退到交货单表头 `carrier_tracking_ref`（兼容旧订单）；
- 单号显示为去掉中文前缀的实际单号（与链接参数一致），链接携带 `tracking_number` 与 `access_token`，多号分别可点、可单独查询；
- 继承 `sale_stock.sale_order_portal_content_inherit_sale_stock`，把页面顶部原生的“交货单”独立列表隐藏，避免重复；
- 保留退货标签链接（如有）。

### 3.5 生产环境 Studio 视图修复

生产库存在一个 Studio 定制视图（`stock.picking.form customization`），它曾把 `express_tracking_number` 通过 `position="move"` 移到“作业”页。字段从作业页移除后该 Studio 视图失效。

处理方式：

- 移除失效的 move xpath；
- 把快递单号、快递公司、查询按钮插入该 Studio 视图自带的“详细信息”内联树（`move_line_ids_without_package`）的 `qty_done` 后；
- 原始 arch 备份：`/srv/odoo/data/studio_view_3571_before_fix.xml`。

> 这是生产数据层面的定制修复。日后若在 Studio 中重新编辑并保存发货单表单，需要再次确认“详细信息”中的两列是否仍然存在。

---

## 四、效果

### 4.1 用户操作

1. 打开出库送货单 -> “详细信息”；
2. 在数量后的“快递单号”填单号，多个号用 `;` 分隔；
3. 在“快递公司”选择该行对应的快递公司；
4. 需要核对时点该行的查询按钮，弹窗按单号分别展示轨迹；
5. 全部填好后点一次原生“验证”；
6. 部分行未完成时，按需选择“创建欠单”或处理完再验证。

### 4.2 验证保护

| 场景 | 结果 |
|------|------|
| 数量 > 0 且已填单号 | 正常验证 |
| 数量 > 0 但没填单号 | 拦截，列出产品名 |
| 有未完成行，选择“创建欠单” | 允许，未完成行进欠单 |
| 有未完成行，选择“不创建欠单” | 拦截，避免未填行被静默关闭 |
| 全部数量为 0 的 Immediate Transfer | 补齐数量后仍会检查单号，缺号拦截 |

### 4.3 门户

- 销售订单表格新增“交货单 / 快递单号”列，位于产品列之后；
- 每个产品行只显示该行对应的交货单：交货单号、日期、发货状态；
- 同一交货单下显示该产品行的快递单号（一行多号分别显示）和快递公司；
- 旧订单没有行级单号时，回退到交货单表头汇总显示；
- 页面顶部原生的“交货单”独立列表已隐藏，信息并入明细行；
- 点击交货单号打开交货单 PDF；点击快递单号进入 `/my/tracking/<picking_id>?tracking_number=...&access_token=...`。

### 4.4 交货单表头与报表

- 交货单表单“物流商”字段显示全部物流商（`express_carrier_names`），单物流商/旧单回退 `carrier_id`；
- 标准 `carrier_id`（表单标签“主物流商”）保存第一行物流商，供原生按钮与报表条件使用；
- 交货单打印/门户 PDF 的“物流商:”显示全部物流商；
- 历史已填行物流商的交货单在模块升级时自动回填 `carrier_id`。

### 4.5 兼容性

- 表头 `carrier_tracking_ref` 和 `carrier_id` 由产品行自动汇总，原模块门户与“查询物流”按钮无需修改；
- 不新增查询模型，复用 `express.tracking.wizard` 与 `express.tracking.cache`；
- 不修改 Odoo 核心模块；
- 验证保护仅作用于出库单（`picking_type_code == 'outgoing'`）。

---

## 五、数据结构

### `stock.move`

| 字段 | 类型 | 说明 |
|------|------|------|
| `express_tracking_number` | Char | 产品行快递单号，多号 `;` 分隔 |
| `express_carrier_id` | Many2one `delivery.carrier` | 产品行快递公司 |

### `stock.move.line`

| 字段 | 类型 | 说明 |
|------|------|------|
| `express_tracking_number` | Char（related，可写） | 透传到 `move_id.express_tracking_number` |
| `express_carrier_id` | Many2one（related，可写） | 透传到 `move_id.express_carrier_id` |

### `express.tracking.wizard`（base 模块扩展）

| 字段 | 类型 | 说明 |
|------|------|------|
| `carrier_id` | Many2one `delivery.carrier` | 本次查询使用的承运商 |

---

## 六、目录结构

```
portal_express_tracking_enhanced/
├── __init__.py
├── __manifest__.py
├── models/
│   ├── __init__.py
│   ├── stock_move.py            # 行级字段 + 单行查询 + 表头汇总触发
│   ├── stock_move_line.py       # 详细信息可写 related 字段 + 行级查询
│   └── stock_picking.py         # 单号解析、表头汇总、验证保护
├── views/
│   ├── stock_picking_views.xml  # 两个详细信息树插入单号/快递公司/按钮
│   └── portal_templates.xml     # 门户表格新增交货单/快递单号列并隐藏独立交货单列表
└── static/description/icon.png
```

---

## 七、安装与部署

依赖：`portal_express_tracking`（已安装）。

```bash
# 更新 base（仅当同步了 carrier 参数改动）
odoo-bin -c /etc/odoo/odoo.conf -d <db> -u portal_express_tracking --stop-after-init

# 安装增强模块
odoo-bin -c /etc/odoo/odoo.conf -d <db> -i portal_express_tracking_enhanced --stop-after-init

# 重启服务
```

> 生产部署时若同时更新了 base，请先备份：
> `models/express_tracking_cache.py` 与 `wizard/tracking_wizard.py`。

---

## 八、已知限制与注意事项

1. **Studio 视图**：门户/表单上的 Studio 定制属于生产数据。若在 Studio 中重新保存发货单表单，可能覆盖我们在“详细信息”内联树里插入的字段，需要复查。
2. **一行一个数据源**：单号与快递公司保存在 `stock.move`；同一 move 的多条 move line 会显示相同的值（一行多号请用 `;`）。
3. **行级快递公司查询**：优先使用行级 `express_carrier_id`，未填时回退发货单 `carrier_id`；查询服务商与快递编码仍由原 `express.tracking.cache` 决定。
4. **验证保护范围**：仅出库单；入库/内部调拨不受影响。
5. **旧订单**：没有行级单号的历史订单，门户仍按原表头方式显示。
6. **`column_invisible`**：继承树视图时务必使用 `parent.xxx`，避免 Odoo 14 前端 `split` 报错。

---

## 九、生产验证记录

- 数据库：`Lightway20220402`，Odoo 14 Enterprise，容器 `odoo14`
- `portal_express_tracking` 与 `portal_express_tracking_enhanced` 均为 `installed`
- `stock.move` / `stock.move.line` 上相关字段存在
- `read_combined` 校验通过：
  - `stock.view_picking_form`
  - `stock.view_stock_move_line_detailed_operation_tree`
  - `stock.view_stock_move_line_operation_tree`
  - `sale.sale_order_portal_content`
- 无 invalid custom view 警告
- 已修复 `column_invisible` 裸字段导致的 `split` 前端错误

---

## 十、许可证

LGPL-3

作者：Lightway - [www.lightway.net.cn](https://www.lightway.net.cn)

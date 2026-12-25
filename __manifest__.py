{
    'name': '客户门户快递追踪（增强）',
    'version': '14.0.1.0.1',
    'category': 'Sales',
    'summary': '在出库单产品行录入快递单号，单行多号可分别查询，一次验证',
    'description': """
Portal Express Tracking Enhanced
================================
* 在出库送货单的产品明细行直接填写快递单号
* 同一产品行支持多个单号（分号 ; 分隔）
* 每个产品行（含多号）可单独查询物流轨迹
* 行单号自动汇总回写发货单的追踪参考，门户物流查询继续可用
* 保持 Odoo 原生验证流程，欠单由用户确认创建
    """,
    'author': 'Lightway',
    'website': 'https://www.lightway.net.cn',
    'depends': ['portal_express_tracking'],
    'data': [
        'views/stock_picking_views.xml',
        'views/portal_templates.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'LGPL-3',
}

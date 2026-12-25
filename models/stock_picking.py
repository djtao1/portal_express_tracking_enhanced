from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    express_carrier_names = fields.Char(
        string='物流商',
        compute='_compute_express_carrier_names',
    )

    @api.depends('move_lines.express_carrier_id', 'move_lines.state', 'carrier_id')
    def _compute_express_carrier_names(self):
        for picking in self:
            names = []
            for move in picking.move_lines:
                if move.state == 'cancel' or not move.express_carrier_id:
                    continue
                name = move.express_carrier_id.display_name
                if name and name not in names:
                    names.append(name)
            if not names and picking.carrier_id:
                names = [picking.carrier_id.display_name]
            picking.express_carrier_names = ', '.join(names) or False

    @staticmethod
    def _split_tracking_numbers(raw):
        if not raw:
            return []
        normalized = (raw.replace('；', ',')
                      .replace('，', ',')
                      .replace(';', ',')
                      .replace('\r', ',')
                      .replace('\n', ',')
                      .replace('\t', ',')
                      .replace(' ', ','))
        parts = [p.strip() for p in normalized.split(',') if p.strip()]
        clean = [p.encode('ascii', 'ignore').decode().strip() for p in parts]
        return [n for n in clean if len(n) >= 6]

    def _sync_carrier_tracking_ref(self):
        for picking in self:
            numbers = []
            for move in picking.move_lines:
                if move.state == 'cancel':
                    continue
                for number in self._split_tracking_numbers(
                        move.express_tracking_number):
                    if number not in numbers:
                        numbers.append(number)
            new_ref = '; '.join(numbers)
            if (picking.carrier_tracking_ref or '') != new_ref:
                picking.carrier_tracking_ref = new_ref

            carriers = picking.move_lines.filtered(
                lambda m: m.state != 'cancel' and m.express_carrier_id
            ).mapped('express_carrier_id')
            if carriers:
                first_carrier = carriers[0]
                if picking.carrier_id != first_carrier:
                    picking.carrier_id = first_carrier

    def _action_done(self):
        for picking in self.filtered(lambda p: p.picking_type_code == 'outgoing'):
            pending = picking.move_lines.filtered(
                lambda m: m.state not in ('done', 'cancel'))
            missing = pending.filtered(
                lambda m: m.quantity_done > 0 and not m.express_tracking_number)
            if missing:
                raise UserError(_(
                    '以下产品行已填写数量但未填写快递单号，禁止验证：\n%s'
                ) % '\n'.join(missing.mapped('product_id.display_name')))
            if self.env.context.get('cancel_backorder'):
                unfinished = pending.filtered(lambda m: m.quantity_done <= 0)
                if unfinished:
                    raise UserError(_(
                        '存在未填写数量/快递单号的明细行，禁止“不创建欠单”。\n'
                        '请选择“创建欠单”，或先处理以下产品行：\n%s'
                    ) % '\n'.join(unfinished.mapped('product_id.display_name')))
        return super()._action_done()

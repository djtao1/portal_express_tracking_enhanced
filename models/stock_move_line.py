from odoo import _, fields, models
from odoo.exceptions import UserError


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    express_tracking_number = fields.Char(
        string='快递单号',
        related='move_id.express_tracking_number',
        readonly=False,
        help='同一行多个单号用分号 ; 分隔',
    )
    express_carrier_id = fields.Many2one(
        'delivery.carrier',
        string='快递公司',
        related='move_id.express_carrier_id',
        readonly=False,
    )

    def action_track_express_line(self):
        self.ensure_one()
        move = self.move_id
        picking = move.picking_id
        if not picking:
            raise UserError(_('该明细行未关联发货单'))
        numbers = picking._split_tracking_numbers(move.express_tracking_number)
        if not numbers:
            raise UserError(_('该明细行暂无有效快递单号'))

        WizardModel = self.env['express.tracking.wizard']
        vals = WizardModel._build_multi_tracking_vals(
            picking, numbers,
            carrier=move.express_carrier_id or picking.carrier_id,
        )
        vals['picking_id'] = picking.id
        wizard = WizardModel.create(vals)

        return {
            'name': _('物流查询'),
            'type': 'ir.actions.act_window',
            'res_model': 'express.tracking.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

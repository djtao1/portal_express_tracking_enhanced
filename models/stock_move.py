from odoo import _, api, fields, models
from odoo.exceptions import UserError


class StockMove(models.Model):
    _inherit = 'stock.move'

    express_tracking_number = fields.Char(
        string='快递单号',
        copy=False,
        help='每个产品行填写一个快递单号；同一行多个单号用分号 ; 分隔',
    )
    express_carrier_id = fields.Many2one(
        'delivery.carrier', string='快递公司',
    )

    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)
        vals_list = vals_list if isinstance(vals_list, list) else [vals_list]
        if any(vals.get('express_tracking_number') or vals.get('express_carrier_id')
               for vals in vals_list):
            moves.mapped('picking_id')._sync_carrier_tracking_ref()
        return moves

    def write(self, vals):
        res = super().write(vals)
        if 'express_tracking_number' in vals or 'express_carrier_id' in vals:
            self.mapped('picking_id')._sync_carrier_tracking_ref()
        return res

    def action_track_express_move(self):
        self.ensure_one()
        picking = self.picking_id
        if not picking:
            raise UserError(_('该产品行未关联发货单'))
        numbers = picking._split_tracking_numbers(self.express_tracking_number)
        if not numbers:
            raise UserError(_('该产品行暂无有效快递单号'))

        WizardModel = self.env['express.tracking.wizard']
        vals = WizardModel._build_multi_tracking_vals(
            picking, numbers,
            carrier=self.express_carrier_id or picking.carrier_id,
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

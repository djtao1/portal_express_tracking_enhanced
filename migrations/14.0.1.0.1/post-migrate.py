from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    pickings = env['stock.picking'].search([
        ('move_lines.express_carrier_id', '!=', False),
    ])
    pickings._sync_carrier_tracking_ref()

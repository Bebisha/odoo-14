from odoo import api, fields, models, _


class PurchaseRequisition(models.Model):
    _inherit = 'purchase.requisition'

    requested_user_id = fields.Many2one(
        'res.users', string='Requested By',
        default=lambda self: self.env.user, check_company=True)
    approved_user_id = fields.Many2one(
        'res.users', string='Approved By',
        default=lambda self: self.env.user, check_company=True)


class PurchaseRequisitionLine(models.Model):
    _inherit = 'purchase.requisition.line'

    pcs = fields.Integer(string='PCS')

    @api.onchange('product_id')
    def onchange_product_id(self):
        for each in self:
            each.product_description_variants = each.product_id.name
            each.price_unit = each.product_id.standard_price

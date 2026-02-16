from odoo import models, fields


class KGProductPriceList(models.Model):
    _inherit = "product.pricelist.item"

    fixed_price = fields.Float('Selling Price', digits='Product Price')
    unit_price = fields.Char(string="Unit Price")

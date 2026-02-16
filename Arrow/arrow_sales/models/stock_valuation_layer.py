from odoo import fields, models, api


class StockValuationLayer(models.Model):
    """Stock Valuation Layer"""

    _inherit = 'stock.valuation.layer'
    _description = 'Stock Valuation Layer'

    brand_id = fields.Many2one(related='product_id.brand_id', string="Brand")
    product_name = fields.Char(related='product_id.name', string="Name")
    origin_id = fields.Many2one(related='product_id.origin_id', string="Origin")
    group_id = fields.Many2one(related='product_id.group_id', string="Group")
    sub_group_id = fields.Many2one(related='product_id.sub_group_id', string="Sub Group")
    size_id = fields.Many2one(related='product_id.size_id', string="Size")
    schedule_id = fields.Many2one(related='product_id.schedule_id', string="Schedule")
    grade_id = fields.Many2one(related='product_id.grade_id', string="Grade")

    @api.model
    def create(self, vals):
        res = super(StockValuationLayer, self).create(vals)
        picking = res.stock_move_id.picking_id
        if picking.company_id.backdate_for_stock_move:
            if picking.scheduled_date:
                res.account_move_id.date = picking.scheduled_date
        return res

    def write(self, vals):
        res = super(StockValuationLayer, self).write(vals)
        if vals.get('account_move_id'):
            move_id = self.env['account.move'].browse(vals['account_move_id'])
            stock_move_id = self.stock_move_id
            picking = stock_move_id.picking_id
            if picking.company_id.backdate_for_stock_move:
                if picking.scheduled_date:
                    move_id.write({'date' : picking.scheduled_date})
        return res

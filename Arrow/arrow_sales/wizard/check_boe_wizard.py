from odoo import fields, models, _
from odoo.exceptions import UserError


class CheckBOEWizard(models.TransientModel):
    _name = "check.boe.wizard"

    name = fields.Char(string="Name")
    so_line_id = fields.Many2one("sale.order.line", string="Sale Order Line Id")
    product_id = fields.Many2one("product.product", string="Product")
    stock_boe_ids = fields.One2many("check.boe.line.wizard", 'check_boe_id', string="Stock BOE")

    def action_select_boe(self):
        if self.stock_boe_ids:
            if len(self.stock_boe_ids.filtered(lambda x: x.is_select)) > 1:
                raise UserError(_("Please select one Stock BOE"))
            for line in self.stock_boe_ids:
                if line.is_select:
                    line.check_boe_id.so_line_id.stock_boe_id = line.stock_bill_of_entry_id.id
                    line.check_boe_id.so_line_id.stock_boe_qty = line.available_qty


class CheckBOELineWizard(models.TransientModel):
    _name = "check.boe.line.wizard"

    name = fields.Char(string="Name")
    check_boe_id = fields.Many2one('check.boe.wizard')
    stock_bill_of_entry_id = fields.Many2one('stock.bill.of.entry')
    complete_name = fields.Char('Complete Name')
    bill_no = fields.Char("Bill No")
    qty = fields.Float("Quantity")
    available_qty = fields.Float("Available Quantity")
    is_select = fields.Boolean(default=False, string="Select")

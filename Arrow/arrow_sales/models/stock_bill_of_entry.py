from odoo import api, fields, models, _
from odoo.exceptions import UserError


class StockBillOfMaterial(models.Model):
    _name = 'stock.bill.of.entry'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'complete_name'

    boe_id = fields.Many2one('bill.of.entry', 'BOE', tracking=True, domain="[('company_id', '=', company_id)]")
    name = fields.Char(related='boe_id.name', tracking=True)
    complete_name = fields.Char('Complete Name', compute='comp_name', store=True)
    product_id = fields.Many2one('product.product', 'Product', tracking=True)
    quantity = fields.Float('Quantity', compute='compute_qty')
    on_hand = fields.Float('On Hand', tracking=True, compute='compute_qty')
    available_qty = fields.Float('Available Quantity', tracking=True, compute='compute_qty', store=True)
    uom_id = fields.Many2one('uom.uom', 'Unit', tracking=True)
    boe_type = fields.Selection([('local', 'Local'), ('import', 'Import'), ('b2b', 'Back to Back')],
                                'Bill of Entry Type', related='boe_id.boe_type', tracking=True)

    all_stock = fields.One2many('stock.move.line', 'stock_boe_id', 'All Stock', tracking=True)
    company_id = fields.Many2one('res.company', 'Company', required=True, index=True,
                                 default=lambda self: self.env.company, tracking=True)

    cost = fields.Float('Cost', index=True)
    warehouse_id = fields.Many2one('stock.warehouse', string='Warehouse', domain="[('company_id', '=', company_id)]",
                                   tracking=True)
    partner_id = fields.Many2one('res.partner')
    comments = fields.Char("Comments")

    @api.depends('boe_id', 'name')
    def comp_name(self):
        for rec in self:
            rec.compute_qty()
            if rec.boe_id:
                rec.complete_name = rec.name + '-' + str(rec.boe_id.be_date)
                add_qty = sum(li.qty_done for li in rec.all_stock if
                              li.location_dest_id.usage == 'internal' and li.state == 'done')
                diff_qty = 0
                for li in rec.all_stock:
                    if li.location_dest_id.usage != 'internal' and li.state != 'cancel':
                        if li.qty_done == 0 and li.move_id.picking_id.state not in ['done', 'cancel']:
                            diff_qty += li.product_uom_qty
                        else:
                            diff_qty += li.qty_done

                if add_qty and diff_qty:
                    rec.available_qty = add_qty - diff_qty
                elif add_qty and not diff_qty:
                    rec.available_qty = add_qty - diff_qty
                elif not add_qty and diff_qty:
                    rec.available_qty = add_qty - diff_qty
                else:
                    rec.available_qty = 0.00

                rec.on_hand = add_qty - diff_qty
            else:
                rec.complete_name = rec.name

    @api.depends('all_stock', 'all_stock.qty_done', 'boe_id')
    def compute_qty(self):
        for rec in self:
            add_qty = sum(
                li.qty_done for li in rec.all_stock if li.location_dest_id.usage == 'internal' and li.state == 'done')
            diff_qty = 0
            for li in rec.all_stock:
                if li.location_dest_id.usage != 'internal' and li.state != 'cancel':
                    if li.qty_done == 0 and li.move_id.picking_id.state not in ['done', 'cancel']:
                        diff_qty += li.product_uom_qty
                    else:
                        diff_qty += li.qty_done
            rec.quantity = add_qty

            if add_qty and diff_qty:
                rec.available_qty = add_qty - diff_qty
            elif add_qty and not diff_qty:
                rec.available_qty = add_qty - diff_qty
            elif not add_qty and diff_qty:
                rec.available_qty = add_qty - diff_qty
            else:
                rec.available_qty = 0.00

            rec.on_hand = add_qty - diff_qty

    def find_reserved_stock(self):
        related_recordset = self.all_stock.filtered(lambda x: x.state == 'assigned')
        if related_recordset:
            self.reserved_stock = related_recordset.ids
        else:
            self.reserved_stock = False

    reserved_stock = fields.One2many('stock.move.line', 'stock_boe_id', 'Reserved Stock', compute='find_reserved_stock')

    def name_get(self):
        name = ''
        result = []
        for rec in self:
            add_qty = sum(
                li.qty_done for li in rec.all_stock if li.location_dest_id.usage == 'internal' and li.state == 'done')
            # diff_qty =sum(li.qty_done for li in rec.all_stock if li.location_dest_id.usage in ('customer','supplier','inventory') and li.state == 'done')
            diff_qty = 0
            for li in rec.all_stock:
                if li.location_dest_id.usage != 'internal' and li.state != 'cancel':
                    if li.qty_done == 0 and li.move_id.picking_id.state not in ['done', 'cancel']:
                        diff_qty += li.product_uom_qty
                    else:
                        diff_qty += li.qty_done
            available_qty = add_qty - diff_qty
            if rec.boe_id and available_qty > 0:
                if rec.complete_name != False:
                    name = rec.complete_name + " : " + str(round(available_qty, 2))
            else:
                if rec.complete_name != False:
                    name = rec.complete_name + " : " + str(round(0.00, 2))
            result.append((rec.id, name))
        return result

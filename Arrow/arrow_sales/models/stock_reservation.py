from odoo import api, fields, models, _
from odoo.exceptions import UserError
from datetime import datetime, date, timedelta
from dateutil.relativedelta import relativedelta, TH


class StockReservation(models.Model):
    _name = 'stock.reservation'
    _inherit = ['mail.thread']


    def get_picking_ids(self):
        for res in self:
            picking_ids = self.env['stock.picking'].search([('reservation_id', '=', res.id)])
            res.picking_ids = picking_ids
            res.picking_count = len(picking_ids)

    name = fields.Char('Name', default=lambda self: _('New'))
    partner_id = fields.Many2one('res.partner', 'Customer', required=True)
    reserved_date = fields.Datetime('Reserved Date', default=fields.Datetime.now)
    validity_date = fields.Date('Validity')
    client_po_id = fields.Many2one('client.purchase.order', 'Client PO',copy=False)
    quotation_id = fields.Many2one('sale.quotation', 'Quotation',copy=False)
    reservation_line = fields.One2many('stock.reservation.line', 'reservation_id', 'Lines',copy=True)
    state = fields.Selection([('draft', 'Draft'), ('confirm', 'Confirmed')], 'State', default='draft')
    currency_id = fields.Many2one("res.currency", string="Currency")
    picking_ids = fields.Many2many('stock.picking', string='Picking', compute='get_picking_ids')
    picking_count = fields.Integer(compute='get_picking_ids')
    company_id = fields.Many2one('res.company', 'Company', required=True, index=True,
                                 default=lambda self: self.env.company)

    sales_coordinator = fields.Many2one('res.users', 'Sales Coordinator')
    user_id = fields.Many2one(
        'res.users', string='Salesperson', index=True, tracking=2)
    prepared_by_id = fields.Many2one('res.users',default=lambda self: self.env.user, string='Prepared By')


    @api.onchange('reserved_date')
    def onchange_reserved_date(self):
        for rec in self:
            if rec.reserved_date:
                rec.validity_date = rec.reserved_date + relativedelta(days=7)
    # def write(self, vals):
    #     if vals.get('reserved_date'):
    #         vals['validity_date'] = fields.Date.from_string(vals['reserved_date']) + relativedelta(days=10)
    #     return super(StockReservation, self).write(vals)



    @api.model
    def create(self, vals):
        vals['name'] = self.env['ir.sequence'].next_by_code('stock.reservation')
       # vals['validity_date'] = fields.Date.from_string(vals['reserved_date']) + relativedelta(days=7)
        if not vals.get('reservation_line'):
            raise UserError('Please add products!')
        return super(StockReservation, self).create(vals)

    @api.onchange('quotation_id')
    def _onchange_quotation_id(self):
        if not self.quotation_id:
            self.reservation_line = False
            return
        self.partner_id = self.quotation_id.partner_id.id
        self.currency_id = self.quotation_id.currency_id
        order_lines = []
        for line in self.quotation_id.quotation_line:
            if line.product_id:
                quotation_line_values = {
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.product_uom_qty,
                    'name': line.product_id.default_code,
                    'product_uom': line.product_uom.id,

                }
                order_lines.append((0, 0, quotation_line_values))
        if len(order_lines) != 0:
            self.reservation_line = False
        self.reservation_line = order_lines

    @api.onchange('client_po_id')
    def _onchange_client_po_id(self):
        if not self.client_po_id:
            self.reservation_line = False
            return
        self.partner_id = self.client_po_id.partner_id.id
        self.currency_id = self.client_po_id.currency_id
        order_lines = []

        for line in self.client_po_id.purchase_line:
            if line.product_id:
                quotation_line_values = {
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.product_uom_qty,

                    'product_uom': line.product_uom.id,
                    'name': line.name,

                }
                order_lines.append((0, 0, quotation_line_values))
        if len(order_lines) != 0:
            self.reservation_line = False
        self.reservation_line = order_lines

    def action_view_picking(self):

        return {
            "type": "ir.actions.act_window",
            "res_model": "stock.picking",
            "domain": [("id", "in", self.picking_ids.ids)],
            'view_type': 'form',
            'view_mode': 'tree,form',
            "name": "Pickings"

        }

    def confirm(self):
        for res in self:
            if not res.reservation_line:
                raise UserError('Please add products or select client PO/Sales quotation!')
            else:
                move_lines = []
                warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.company_id.id)], limit=1)
                stock_location = warehouse.lot_stock_id
                dest_location = self.env['stock.location'].search([('reserved_location', '=', True),('company_id', '=', self.company_id.id)])
                if dest_location:
                    dest_location = dest_location[0]
                else:
                    dest_location = self.env['stock.location'].create(
                        {'name': 'Reserved', 'location_id': stock_location.id, 'usage': 'internal',
                         'reserved_location': True})

                for line in self.reservation_line:
                    move_vals = {
                        'product_id': line.product_id.id,
                        'name': line.product_id.name,
                        'product_uom_qty': line.product_uom_qty,
                        'product_uom': line.product_uom.id,
                        'location_id': stock_location.id,
                        'location_dest_id': dest_location.id,
                        'stock_boe_id': line.stock_boe_id.id
                    }
                    move_lines.append((0, 0, move_vals))

                vals = {

                    'partner_id': self.partner_id.id,
                    'picking_type_id': self.env['stock.picking.type'].search([('code', '=', 'internal'),('company_id', '=', self.company_id.id)], limit=1).id,
                    'location_id': stock_location.id,
                    'location_dest_id': dest_location.id,
                    'move_lines': move_lines,
                    'reservation_id': res.id

                }
                picking = self.env['stock.picking'].create(vals)
                res.state = 'confirm'
                picking.action_confirm()
                picking.action_assign()


class StockReservationLine(models.Model):
    _name = 'stock.reservation.line'

    name = fields.Char('Description')
    product_id = fields.Many2one('product.product', 'Product')
    product_uom_qty = fields.Float('Quantity')
    product_uom = fields.Many2one('uom.uom', 'UoM')
    stock_boe_id = fields.Many2one('stock.bill.of.entry', 'BOE')
    reservation_id = fields.Many2one('stock.reservation', 'Reservation')

    @api.onchange('product_id')
    def onchange_product_id(self):
        for record in self:
            if record.product_id:
                record.product_uom = record.product_id.uom_id
                record.name = record.product_id.name



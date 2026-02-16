from odoo import api, fields, models, _
from odoo.exceptions import UserError

from datetime import datetime

class BillOfEntry(models.Model):
    _name = 'bill.of.entry'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _sql_constraints = [
        ('name_uniq', 'CHECK(1=1)', 'Exists ! Bill No must be unique !'),
    ]
    _rec_name = 'complete_name'
    @api.constrains('name')
    def check_name(self):
        for x in self:
            if x.name:
                boe_rec = self.env['bill.of.entry'].search(
                    [('name', '=', x.name), ('id', '!=', x.id)])
                if boe_rec:
                    raise UserError(_('Exists ! Bill No must be unique !'))

    name = fields.Char('Bill No',size=15,required=True, tracking=True)
    complete_name = fields.Char('Complete Name',compute='comp_name',store=True)
    picking_id = fields.Many2one('stock.picking', 'GRN', tracking=True)
    partner_id = fields.Many2one('res.partner','Supplier',required=True, tracking=True)
    grn_no = fields.Char('GRN No', tracking=True)
    grn_date = fields.Date('GRN Date', tracking=True)
    boe_type = fields.Selection([('local', 'Local'), ('import', 'Import'),('b2b', 'Back to Back')], 'Bill of Entry Type',
                                default='local',required=True, tracking=True)
    deposit_ref = fields.Char('Deposit Ref', tracking=True)
    bl_awb_no = fields.Char('BL/AWB No', tracking=True)
    carriers_agent = fields.Char('Carriers Agent', tracking=True)
    point_of_shipment = fields.Char('Port of Shipment', tracking=True)
    port_of_discharge = fields.Char('Port of Discharge', tracking=True)
    vessel_fight_no = fields.Char('Vessel / Flight no', tracking=True)

    boe_weight = fields.Char('Kg / Lbs', tracking=True)
    boe_volume = fields.Float('Volume', tracking=True)
    packages = fields.Char('Packages', tracking=True)
    shipment = fields.Char('Shipment', tracking=True)

    port_expiry = fields.Date('Port Expiry', tracking=True)
    po_number = fields.Char('PO Number',required=True, tracking=True)
    boe_value = fields.Monetary('BE Value',required=True, tracking=True)
    ttl_containers = fields.Integer('Total Containers', tracking=True)
    boe_expiry = fields.Date('BE Expiry', tracking=True)
    arrival_date = fields.Date('Arrival Date', tracking=True)
    voyage_no = fields.Char('Voyage No', tracking=True)
    origin_country_id = fields.Many2many('res.country','boe_country_rel','boe_id','country_id', 'Country of Origin',required=True, tracking=True)
    currency_id = fields.Many2one('res.currency', 'Currency',required=True, tracking=True,  default=lambda self: self.env.user.company_id.currency_id)
    remarks = fields.Text('Remarks')
    amount = fields.Monetary('Amount', tracking=True)
    state = fields.Selection([('draft','Draft'),('confirm','Confirmed')],'State',default='draft', tracking=True)
    company_id = fields.Many2one('res.company', 'Company', required=True, index=True,default=lambda self: self.env.company, tracking=True)
    carrier_name = fields.Char('Carriers Name')
    warehouse_id = fields.Many2one('stock.warehouse', string='Warehouse', domain="[('company_id', '=', company_id)]", tracking=True)

    do_number = fields.Char('DO Number',required=True, tracking=True)
    do_date = fields.Date('DO Date',required=True, tracking=True)
    be_date = fields.Date('BE Date',required=True, tracking=True)
    #
    # @api.model
    # def create(self,vals):
    #     vals['name'] = str(datetime.today().strftime('%y-%m-%d')) + '-' + self.env['ir.sequence'].next_by_code('bill.of.entry')
    #     return super(BillOfEntry, self).create(vals)


    @api.depends('be_date','name')
    def comp_name(self):
        for rec in self:
            if rec.be_date:
                rec.complete_name = rec.name + '-' + str(rec.be_date)
            else:
                rec.complete_name = rec.name
    def confirm(self):
        self.state = 'confirm'

    @api.onchange('picking_id')
    def onchange_picking_id(self):
        if self.picking_id:
            self.partner_id = self.picking_id.partner_id.id
            self.amount = self.picking_id.amount_total
            self.grn_date = self.picking_id.create_date
            self.arrival_date = self.picking_id.scheduled_date
            self.currency_id = self.picking_id.currency_id.id
        else:
            self.partner_id = False
            self.amount = False
            self.grn_date = False
            self.arrival_date = False
            self.currency_id = False


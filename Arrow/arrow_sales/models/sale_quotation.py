from odoo import api, fields, models, _
from odoo import api, fields, models, _
from odoo.exceptions import UserError,ValidationError
import odoo.addons.decimal_precision as dp


class SalesQuotation(models.Model):
    _name = 'sale.quotation'

    _inherit = ['mail.thread', "base.revision", 'mail.activity.mixin']

    current_revision_id = fields.Many2one(
        comodel_name="sale.quotation",
    )
    old_revision_ids = fields.One2many(
        comodel_name="sale.quotation",
    )

    # Overwrite as sales.order can be multi-company
    _sql_constraints = [
        (
            "revision_unique",
            "unique(unrevisioned_name, revision_number, company_id)",
            "Order Reference and revision must be unique per Company.",
        )
    ]

    @api.depends('other_charge_ids.amount','currency_rate')
    def compute_other_charges(self):
        for order in self:
            if order.other_charge_ids:
                order.amount_other_charges = (sum(line.amount for line in order.other_charge_ids))
            else:
                order.amount_other_charges = 0


    @api.model
    def _default_note(self):
        return self.env['ir.config_parameter'].sudo().get_param(
            'account.use_invoice_terms') and self.env.company.invoice_terms or ''


    def write(self, vals):
        res = super(SalesQuotation, self).write(vals)
        sale_order = self.env['sale.order'].search([('state','=','draft'),('quotation_id','=',self.id)])
        if len(sale_order)>0:
            for so in sale_order:
                if 'client_po_id' in vals.keys():
                    so.client_po_id = vals.get('client_po_id')
                if 'payment_term_id' in vals.keys():
                    so.payment_term_id = vals.get('payment_term_id')
                if 'transaction_type_id' in vals.keys():
                    so.transaction_type_id = vals.get('transaction_type_id')
                if 'pricelist_id' in vals.keys():
                    so.pricelist_id = vals.get('pricelist_id')
                if 'user_id' in vals.keys():
                    so.user_id = vals.get('user_id')
                if 'partner_id' in vals.keys():
                    so.partner_id = vals.get('partner_id')
                if 'currency_id' in vals.keys():
                    so.currency_id = vals.get('currency_id')
                if 'currency_rate' in vals.keys():
                    so.currency_rate = vals.get('currency_rate')
                if 'discount_type' in vals.keys():
                    so.discount_type = vals.get('discount_type')
                if 'discount_rate' in vals.keys():
                    so.discount_rate = vals.get('discount_rate')
                if 'prepared_by_id' in vals.keys():
                    so.prepared_by_id = vals.get('prepared_by_id')
                if 'sales_coordinator' in vals.keys():
                    so.sales_coordinator = vals.get('sales_coordinator')
                if 'local_po' in vals.keys():
                    so.local_po = vals.get('local_po')
        return res

    def get_order_count(self):
        for quotation in self:
            order_ids = self.env['sale.order'].search([('quotation_id', '=', quotation.id)])
            # quotation.order_ids = order_ids.ids or False
            quotation.order_count = len(order_ids)

    name = fields.Char(string='Order Reference', required=True, copy=False, readonly=True,
                        index=True, default=lambda self: _('New'))
    origin = fields.Char(string='Source Document',
                         help="Reference of the document that generated this sales order request.")
    client_order_ref = fields.Char(string='Customer Reference', copy=False)
    reference = fields.Char(string='Payment Ref.', copy=False,
                            help='The payment communication of this sale order.')

    date_order = fields.Datetime(string='Order Date', required=True, readonly=True, index=True,
                                  copy=False,
                                 default=fields.Datetime.now,
                                 help="Creation date of draft/sent orders,\nConfirmation date of confirmed orders.")


    create_date = fields.Datetime(string='Creation Date', readonly=True, index=True,
                                  help="Date on which sales order is created.")

    user_id = fields.Many2one(
        'res.users', string='Salesperson', index=True, tracking=2)
    prepared_by_id = fields.Many2one('res.users',default=lambda self: self.env.user, string='Prepared By')
    sales_coordinator = fields.Many2one('res.users', 'Sales Coordinator')


    partner_id = fields.Many2one(
        'res.partner', string='Customer',

        required=True, change_default=True, index=True, tracking=1,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]", )
    partner_invoice_id = fields.Many2one(
        'res.partner', string='Invoice Address',
        readonly=True,

        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]", )
    partner_shipping_id = fields.Many2one(
        'res.partner', string='Delivery Address', readonly=True,

        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]", )

    pricelist_id = fields.Many2one(
        'product.pricelist', string='Pricelist', check_company=True,  # Unrequired company
         readonly=False,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="If you change the pricelist, only newly added lines will be affected.")

    transaction_type_id = fields.Many2one('transaction.type', 'Transaction Type')

    @api.onchange('pricelist_id')
    def onchange_pricelist(self):
        if self.pricelist_id:
            self.currency_id = self.pricelist_id.currency_id.id
    currency_id = fields.Many2one("res.currency", string="Currency",
                                  required=True)
    analytic_account_id = fields.Many2one(
        'account.analytic.account', 'Analytic Account',
        readonly=True, copy=False, check_company=True,  # Unrequired company

        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="The analytic account related to a sales order.")




    note = fields.Text('Terms and conditions', default=_default_note)

    discount_type = fields.Selection([('percent', 'Percentage'), ('amount', 'Amount')], string='Discount type',


                                     default='percent')
    discount_rate = fields.Float('Discount Rate', digits=dp.get_precision('Account'),
                                 )

    amount_untaxed = fields.Monetary(string='Untaxed Amount', store=True, readonly=True, compute='_amount_all',
                                     tracking=5)
    amount_by_group = fields.Binary(string="Tax amount by group", compute='_amount_by_group',
                                    help="type: [(name, amount, base, formated amount, formated base)]")
    amount_tax = fields.Monetary(string='Taxes', store=True, readonly=True, compute='_amount_all')
    amount_total = fields.Monetary(string='Total', store=True, readonly=True, compute='_amount_all', tracking=4)

    amount_discount = fields.Monetary(string='Discount', store=True, readonly=True, compute='_amount_all',
                                      digits=dp.get_precision('Account'), track_visibility='always')

    client_po_id = fields.Many2one('client.purchase.order','Client Purchase Order',copy=False)
    reservation_id = fields.Many2one('stock.reservation','Stock Reservation',copy=False)

    order_count = fields.Integer(string='Order Count', compute='get_order_count',readonly=True)
    order_ids = fields.One2many("sale.order", 'quotation_id',string='Sale Orders',  readonly=True,
                                     copy=False)


    payment_term_id = fields.Many2one(
        'account.payment.term', string='Payment Terms', check_company=True,  # Unrequired company
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]", )
    fiscal_position_id = fields.Many2one(
        'account.fiscal.position', string='Fiscal Position',
        domain="[('company_id', '=', company_id)]", check_company=True,
        help="Fiscal positions are used to adapt taxes and accounts for particular customers or sales orders/invoices."
             "The default value comes from the customer.")
    company_id = fields.Many2one('res.company', 'Company', required=True, index=True,
                                 default=lambda self: self.env.company)

    other_charge_ids = fields.One2many('sale.other.charges','quotation_id',copy=True)
    amount_other_charges = fields.Monetary('Other Charges',compute='compute_other_charges')
    quotation_line = fields.One2many('sale.quotation.line', 'quotation_id',
                                string='Items', tracking=True,copy=True)

    currency_rate = fields.Float("Currency Rate",default=1.00)
    validity_date = fields.Date('Validity Date')
    state = fields.Selection([('draft','Draft'),('done','Done'),('cancel','Cancel')],default='draft')
    def button_dummy(self):

        self.supply_rate()
        return True

    @api.onchange('discount_type', 'discount_rate', 'quotation_line')
    def supply_rate(self):

        for order in self:
            if order.discount_type == 'percent':
                for line in order.quotation_line:
                    line.discount = order.discount_rate
            else:
                total = discount = 0.0
                for line in order.quotation_line:
                    total += round((line.product_uom_qty * line.price_unit))
                if order.discount_rate != 0:
                    discount = 0
                    if total != 0:
                        discount = (order.discount_rate / total) * 100
                else:
                    discount = order.discount_rate
                for line in order.quotation_line:
                    line.discount = discount

    # @api.onchange('currency_id')
    # def onchange_currency_id(self):
    #     for order in self:
    #         if order.currency_id:
    #             order.currency_rate = self.env['res.currency']._get_conversion_rate(order.company_id.currency_id,
    #                                                                                 order.currency_id, order.company_id,
    #                                                                                 order.date_order)

    @api.onchange('reservation_id')
    def _onchange_reservation_id(self):
        # if not self.reservation_id:
        #     self.quotation_line = False

        if len(self.reservation_id) != 0:
            self.partner_id = self.reservation_id.partner_id.id
            self.currency_id = self.reservation_id.currency_id
            order_lines = []
            self.quotation_line =  False
            for line in self.reservation_id.reservation_line:
                if line.product_id:
                    quotation_line_values = {
                        'product_id': line.product_id.id,
                        'product_uom_qty': line.product_uom_qty,
                        'product_uom':line.product_uom.id,
                        'name':line.name,
                    }
                    order_lines.append((0, 0, quotation_line_values))

            self.quotation_line = order_lines


    @api.onchange('client_po_id')
    def _onchange_client_po_id(self):
        # if not self.client_po_id:
        #     self.quotation_line = False

        if len(self.client_po_id) != 0:
            self.partner_id = self.client_po_id.partner_id.id
            self.pricelist_id = self.client_po_id.pricelist_id.id
            self.currency_id = self.client_po_id.currency_id
            order_lines = []
            other_charges = []
            self.quotation_line = False
            for line in self.client_po_id.purchase_line:
                if line.product_id:
                    quotation_line_values = {
                        'product_id': line.product_id.id,
                        'cpo_sequence': line.sequence,
                        'product_uom_qty': line.product_uom_qty,
                        'price_unit': line.price_unit,
                        'product_uom':line.product_uom.id,
                        'name':line.name,
                        'tax_id':line.tax_id,
                    }
                    order_lines.append((0, 0, quotation_line_values))
            self.other_charge_ids = False

            for line in self.client_po_id.other_charge_ids:
                other_charge_line_values = {
                    'other_charge_id': line.other_charge_id.id,
                    'account_id': line.account_id,
                    'based_on': line.based_on,
                    'amt_rate': line.amt_rate,

                }
                other_charges.append((0, 0, other_charge_line_values))

            self.other_charge_ids = other_charges
            self.quotation_line = order_lines


    def create_cpo(self):
        order_lines = []
        other_charges = []

        for line in self.quotation_line:
            if line.product_id:
                purchase_line_values = {
                    'product_id': line.product_id.id,
                    'sequence': line.sequence,
                    'product_uom_qty': line.product_uom_qty,
                    'name': line.name,
                    'price_unit': line.price_unit,
                    'product_uom':line.product_uom.id,
                    'name':line.name,
                    'tax_id':line.tax_id.ids,

                }
                order_lines.append((0, 0, purchase_line_values))

        for line in self.other_charge_ids:
            other_charge_line_values = {
                'other_charge_id': line.other_charge_id.id,
                'account_id': line.account_id,
                'based_on': line.based_on,
                'amt_rate': line.amt_rate,
            }
            other_charges.append((0, 0, other_charge_line_values))
        action = self.env.ref("arrow_sales.action_client_purchase_order_tree").sudo().read()[0]
        data ={
            'partner_id': self.partner_id.id,
            'quotation_id': self.id,
            'currency_id': self.currency_id.id,
            'company_id': self.company_id.id,
            'currency_rate': self.currency_rate,
            'payment_term_id': self.payment_term_id.id,
            'pricelist_id': self.pricelist_id.id,
            'discount_type': self.discount_type,
            'discount_rate': self.discount_rate,
            'prepared_by_id': self.prepared_by_id.id,
            'user_id': self.user_id.id,
            'sales_coordinator': self.sales_coordinator.id,
            'transaction_type_id':self.transaction_type_id.id,
        }
        cpo = self.env['client.purchase.order'].create(data)
        cpo.purchase_line = order_lines
        cpo.other_charge_ids = other_charges
        cpo.button_dummy()
        action['domain'] = [('id','=',cpo.id)]
        return action


    def create_order(self):
        if self.client_po_id:
            self.client_po_id.quotation_id = self.id

        # for other_charge in self.other_charge_ids:
        #     other_charge.sale_id = order.id
        #
        # order.supply_rate()

        action = self.env["ir.actions.actions"]._for_xml_id("sale.action_orders")
        form_view = [(self.env.ref('sale.view_order_form').id, 'form')]
        if 'views' in action:
            action['views'] = form_view + [(state, view) for state, view in action['views'] if view != 'form']
        else:
            action['views'] = form_view

        ctx = dict()
        # item_list = [(5, 0, 0)]
        # for line in self.quotation_line:
        #     line = (0, 0, {
        #         'quotation_id': self.id,
        #         'property_stock_inventory': line.property_stock_inventory.id,
        #         'property_stock_production': line.property_stock_production.id,
        #         'product_id': line.product_id.id,
        #         'cpo_sequence': line.cpo_sequence,
        #         'product_uom_qty': line.product_uom_qty,
        #         'price_unit': line.price_unit,
        #         'product_uom': line.product_uom.id,
        #         'name': line.name,
        #         'tax_id': line.tax_id.ids,
        #     })
        #     item_list.append(line)

        ctx.update({
            'default_user_id': self.user_id.id,
            'default_quotation_id': self.id,
            'default_client_po_id': self.client_po_id.id,
            'default_partner_id': self.partner_id.id,
            'default_currency_id': self.currency_id.id,
            'default_company_id': self.company_id.id,
            'default_currency_rate': self.currency_rate,
            'default_payment_term_id': self.payment_term_id.id,
            'default_pricelist_id': self.pricelist_id.id,
            'default_local_po': self.client_po_id.local_po,
            'default_narration': self.client_po_id.narration,
            'default_validity_date': self.validity_date,
            'default_discount_type': self.discount_type,
            'default_discount_rate': self.discount_rate,
            'default_prepared_by_id': self.prepared_by_id.id,
            'default_transaction_type_id': self.transaction_type_id.id,
            'default_sales_coordinator': self.sales_coordinator.id,
            'default_salespersons_ids':[(6, 0, [self.user_id.id])]
            # 'default_order_line': item_list,

        })
        action['context'] = ctx

        return action


    def action_view_order(self):

        return {
            "type": "ir.actions.act_window",
            "res_model": "sale.order",
            "domain": [("quotation_id", "=", self.id)],
            'view_type': 'form',
            'view_mode': 'tree,form',
            "name": "Sales Order "
        }

    # @api.depends('quotation_line.price_total','amount_other_charges','currency_rate')
    # def _amount_all(self):
    #     """
    #     Compute the total amounts of the SO.
    #     """
    #     for quotation in self:
    #         amount_untaxed = amount_tax = 0.0
    #         for line in quotation.quotation_line:
    #             amount_untaxed += line.price_subtotal
    #             amount_tax += line.price_tax
    #         am_tax = amount_tax * quotation.currency_rate
    #         am_other = quotation.amount_other_charges
    #         am_total = amount_untaxed + am_tax + am_other
    #         quotation.update({
    #             'amount_untaxed': amount_untaxed,
    #             'amount_tax': am_tax,
    #             'amount_total': am_total,
    #         })

    @api.depends('quotation_line.price_total', 'currency_rate', 'amount_other_charges')
    def _amount_all(self):
        """
        Compute the total amounts of the SO.
        """
        for quotation in self:
            amount_untaxed = amount_tax = amount_discount = 0.0
            for line in quotation.quotation_line:
                amount_untaxed += line.price_subtotal + ((line.product_uom_qty * line.price_unit * line.discount) / 100)
                amount_tax += line.price_tax
                amount_discount += (line.product_uom_qty * line.price_unit * line.discount) / 100
            am_tax = amount_tax * quotation.currency_rate
            am_discount = amount_discount * quotation.currency_rate
            am_other = quotation.amount_other_charges
            am_total = amount_untaxed + am_tax + am_other - am_discount
            quotation.update({
                'amount_untaxed': amount_untaxed,
                'amount_tax': am_tax,
                'amount_discount': am_discount,
                'amount_total': am_total,
            })


    @api.onchange('partner_id')
    def onchange_partner_id(self):
        """
        Update the following fields when the partner is changed:
        - Pricelist
        - Payment terms
        - Invoice address
        - Delivery address
        """
        if not self.partner_id:
            if len(self.client_po_id) == 0:
                self.update({
                    'partner_invoice_id': False,
                    'partner_shipping_id': False,
                    'payment_term_id': False,
                    'fiscal_position_id': False,
                })
                return

        addr = self.partner_id.address_get(['delivery', 'invoice'])
        partner_user = self.partner_id.user_id or self.partner_id.commercial_partner_id.user_id
        if len(self.client_po_id) == 0:
            values = {
                'pricelist_id': self.partner_id.property_product_pricelist and self.partner_id.property_product_pricelist.id or False,
                'payment_term_id': self.partner_id.property_payment_term_id and self.partner_id.property_payment_term_id.id or  False,
                'partner_invoice_id': addr['invoice'],
                'partner_shipping_id': addr['delivery'],
                'user_id': partner_user.id or self.env.uid
            }
            if self.env['ir.config_parameter'].sudo().get_param(
                    'account.use_invoice_terms') and self.env.company.invoice_terms:
                values['note'] = self.with_context(lang=self.partner_id.lang).env.company.invoice_terms

            # Use team of salesman if any otherwise leave as-is

            self.update(values)
    @api.model
    def create(self, vals):
        vals['name'] = self.env['ir.sequence'].next_by_code('sale.quotation')
        return super(SalesQuotation, self).create(vals)

class SalesQuotationLine(models.Model):
    _name = 'sale.quotation.line'


    quotation_id = fields.Many2one('sale.quotation', string='Sale Quotation')
    cpo_sequence = fields.Char(string='Client PO Sequence')



    name = fields.Text(string='Description', required=True)
    sequence = fields.Integer(string='Sequence', default=10)

    price_unit = fields.Float('Unit Price', required=True, digits='Product Price', default=0.0)

    price_subtotal = fields.Monetary(compute='_compute_amount', string='Subtotal', readonly=True, store=True)
    price_tax = fields.Float(compute='_compute_amount', string='Total Tax', readonly=True, store=True)
    price_total = fields.Monetary(compute='_compute_amount', string='Total', readonly=True, store=True)

    price_reduce = fields.Float(compute='_get_price_reduce', string='Price Reduce', digits='Product Price',
                                readonly=True, store=True)
    tax_id = fields.Many2many('account.tax', string='Taxes',
                              domain=['|', ('active', '=', False), ('active', '=', True)])
    price_reduce_taxinc = fields.Monetary(compute='_get_price_reduce_tax', string='Price Reduce Tax inc', readonly=True,
                                          store=True)
    price_reduce_taxexcl = fields.Monetary(compute='_get_price_reduce_notax', string='Price Reduce Tax excl',
                                           readonly=True, store=True)
    remarks = fields.Char('Remarks')
    discount = fields.Float(string='Discount (%)', digits='Discount', default=0.0)
    brand_id = fields.Many2one('product.brand', related="product_id.brand_id", string='Brand')
    origin_id = fields.Many2one('res.country', related="product_id.origin_id", string='Origin')
    product_id = fields.Many2one(
        'product.product', string='Product',
        domain="[('sale_ok', '=', True)]",
        change_default=True, ondelete='restrict', check_company=True)  # Unrequired company
    product_template_id = fields.Many2one(
        'product.template', string='Product Template',
        related="product_id.product_tmpl_id", domain=[('sale_ok', '=', True)])

    product_uom_qty = fields.Float(string='Quantity', digits='Product Unit of Measure', required=True, default=1.0)
    product_uom_category_id = fields.Many2one(related='product_id.uom_id.category_id', readonly=True)
    product_uom = fields.Many2one('uom.uom', string='Unit of Measure',
                                 )

    product_custom_attribute_value_ids = fields.One2many('product.attribute.custom.value', 'sale_order_line_id',
                                                         string="Custom Values")

    # M2M holding the values of product.attribute with create_variant field set to 'no_variant'
    # It allows keeping track of the extra_price associated to those attribute values and add them to the SO line description
    product_no_variant_attribute_value_ids = fields.Many2many('product.template.attribute.value', string="Extra Values",
                                                              ondelete='restrict')


    qty_delivered = fields.Float('Delivered Quantity', copy=False,
                                  compute_sudo=True, store=True,
                                 digits='Product Unit of Measure', default=0.0)
    qty_delivered_manual = fields.Float('Delivered Manually', copy=False, digits='Product Unit of Measure', default=0.0)
    qty_to_invoice = fields.Float(
        compute='_get_to_invoice_qty', string='To Invoice Quantity', store=True, readonly=True,
        digits='Product Unit of Measure')
    qty_invoiced = fields.Float(
        string='Invoiced Quantity', store=True, readonly=True,
        digits='Product Unit of Measure')



    salesman_id = fields.Many2one(related='quotation_id.user_id', store=True, string='Salesperson', readonly=True)
    currency_id = fields.Many2one(related='quotation_id.currency_id', depends=['quotation_id'], store=True, string='Currency',
                                 )
    company_id = fields.Many2one(related='quotation_id.company_id', string='Company', store=True, readonly=True, index=True)
    quotation_partner_id = fields.Many2one(related='quotation_id.partner_id', store=True, string='Customer', readonly=False)
    analytic_tag_ids = fields.Many2many(
        'account.analytic.tag', string='Analytic Tags',
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]")
    analytic_line_ids = fields.One2many('account.analytic.line', 'so_line', string="Analytic lines")

    display_type = fields.Selection([
        ('line_section', "Section"),
        ('line_note', "Note")], default=False, help="Technical field for UX purpose.")

    property_stock_production = fields.Many2one('stock.location', "Production Location", related='')
    property_stock_inventory = fields.Many2one('stock.location', "Inventory Location")


    price_subtotal_wo_disc = fields.Monetary(string='Subtotal(W/O Discount)', compute='_get_price_subtotal_wo_disc')

    def _get_price_subtotal_wo_disc(self):
        for each in self:
            each.price_subtotal_wo_disc = each.price_subtotal + (each.product_uom_qty * each.price_unit * (each.discount / 100.0))

    #
    # @api.onchange('product_id')
    # def onchange_product_template_id(self):
    #     for line in self:
    #         if len(line.property_stock_production) == 0:
    #             line.property_stock_production = line.product_id.product_tmpl_id.property_stock_production.id
    #         if len(line.property_stock_inventory) == 0:
    #             line.property_stock_inventory = line.product_id.product_tmpl_id.property_stock_inventory.id

    @api.constrains('product_id', 'cpo_sequence')
    def _check_cpo_is_same(self):
        for rec in self:
            if rec.quotation_id and rec.product_id:
                cpo_sequence_list = list(set(self.search(
                    [('quotation_id', '=', rec.quotation_id.id), ('product_id', '=', rec.product_id.id)]).mapped('cpo_sequence')))
                if len(cpo_sequence_list) > 1:
                    raise ValidationError(_("CPO Sequence should be same for identical products"))


    @api.onchange('partner_id')
    def onchange_partner_id(self):

        if not self.partner_id:
            self.update({
                'partner_invoice_id': False,
                'partner_shipping_id': False,
                'payment_term_id': False,
                'fiscal_position_id': False,
            })
            return

        addr = self.partner_id.address_get(['delivery', 'invoice'])
        partner_user = self.partner_id.user_id or self.partner_id.commercial_partner_id.user_id
        values = {
            'pricelist_id': self.partner_id.property_product_pricelist and self.partner_id.property_product_pricelist.id or False,
            'payment_term_id': self.partner_id.property_payment_term_id and self.partner_id.property_payment_term_id.id or False,
            'partner_invoice_id': addr['invoice'],
            'partner_shipping_id': addr['delivery'],
            'user_id': partner_user.id or self.env.uid
        }
        if self.env['ir.config_parameter'].sudo().get_param(
                'account.use_invoice_terms') and self.env.company.invoice_terms:
            values['note'] = self.with_context(lang=self.partner_id.lang).env.company.invoice_terms

        # Use team of salesman if any otherwise leave as-is
        values['team_id'] = partner_user.team_id.id if partner_user and partner_user.team_id else self.team_id
        self.update(values)
    @api.depends('product_uom_qty', 'discount', 'price_unit', 'tax_id','quotation_id.currency_rate')
    def _compute_amount(self):
        """
        Compute the amounts of the SO line.
        """
        for line in self:
            price = line.price_unit * (1 - (line.discount or 0.0) / 100.0)
            taxes = line.tax_id.compute_all(price, line.quotation_id.currency_id, line.product_uom_qty,
                                            product=line.product_id, partner=line.quotation_id.partner_shipping_id)
            vat1 = taxes['total_included']
            vat2 = taxes['total_excluded']
            vat3 = line.quotation_id.currency_rate
            line.update({
                'price_tax': sum(t.get('amount', 0.0) for t in taxes.get('taxes', [])),
                'price_total': vat1*vat3,
                'price_subtotal': vat2*vat3,
            })
    def _compute_tax_id(self):
        for line in self:
            fpos = line.quotation_id.fiscal_position_id or line.quotation_id.partner_id.property_account_position_id
            # If company_id is set, always filter taxes by the company
            taxes = line.product_id.taxes_id.filtered(lambda r: not line.company_id or r.company_id == line.company_id)
            line.tax_id = fpos.map_tax(taxes, line.product_id, line.quotation_id.partner_shipping_id) if fpos else taxes

    @api.onchange('product_id')
    def product_id_change(self):
        if not self.product_id:
            return
        valid_values = self.product_id.product_tmpl_id.valid_product_template_attribute_line_ids.product_template_value_ids
        # remove the is_custom values that don't belong to this template
        for pacv in self.product_custom_attribute_value_ids:
            if pacv.custom_product_template_attribute_value_id not in valid_values:
                self.product_custom_attribute_value_ids -= pacv

        # remove the no_variant attributes that don't belong to this template
        for ptav in self.product_no_variant_attribute_value_ids:
            if ptav._origin not in valid_values:
                self.product_no_variant_attribute_value_ids -= ptav

        vals = {}
        if not self.product_uom or (self.product_id.uom_id.id != self.product_uom.id):
            vals['product_uom'] = self.product_id.uom_id
            vals['product_uom_qty'] = self.product_uom_qty or 1.0

        product = self.product_id.with_context(
            lang=self.quotation_id.partner_id.lang,
            partner=self.quotation_id.partner_id,
            quantity=vals.get('product_uom_qty') or self.product_uom_qty,
            date=self.quotation_id.date_order,
            pricelist=self.quotation_id.pricelist_id.id,
            uom=self.product_uom.id
        )


        vals['name'] = self.product_id.name
        vals['property_stock_production'] = self.product_id.property_stock_production.id
        vals['property_stock_inventory'] = self.product_id.property_stock_inventory.id

        self._compute_tax_id()

        # if self.quotation_id.pricelist_id and self.quotation_id.partner_id:
        #     vals['price_unit'] = self.env['account.tax']._fix_tax_included_price_company(
        #         self._get_display_price(product), product.taxes_id, self.tax_id, self.company_id)
        self.update(vals)

        title = False
        message = False
        result = {}
        warning = {}
        if product.sale_line_warn != 'no-message':
            title = _("Warning for %s") % product.name
            message = product.sale_line_warn_msg
            warning['title'] = title
            warning['message'] = message
            result = {'warning': warning}
            if product.sale_line_warn == 'block':
                self.product_id = False

        return result

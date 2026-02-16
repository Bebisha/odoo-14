from odoo import api, fields, models, _
from odoo.exceptions import UserError,ValidationError
import odoo.addons.decimal_precision as dp

# from odoo13.odoo.odoo.exceptions import UserError


class ClinetPurchaseOrder(models.Model):
    _name = 'client.purchase.order'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    @api.depends('other_charge_ids.amount','currency_rate')
    def compute_other_charges(self):
        for order in self:
            if order.other_charge_ids:
                order.amount_other_charges = (sum(line.amount for line in order.other_charge_ids))
            else:
                order.amount_other_charges = 0

    def write(self, vals):
        res = super(ClinetPurchaseOrder, self).write(vals)
        sale_order = self.env['sale.order'].search([('state','=','draft'),('client_po_id','=',self.id)])
        if len(sale_order)>0:
            for so in sale_order:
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


    def get_quotation_count(self):
        for po in self:
            quotation_ids = self.env['sale.quotation'].search([('client_po_id', '=', po.id)])
            po.quotation_ids = quotation_ids.ids or False
            po.quotation_count = len(quotation_ids)
    name = fields.Char(string='Order Reference', required=True, copy=False, readonly=True,
                        index=True, default=lambda self: _('New'))
    origin = fields.Char(string='Source Document',
                         help="Reference of the document that generated this  order request.")

    date_order = fields.Datetime(string='Order Date', required=True, readonly=True, index=True,
                                  copy=False,
                                 default=fields.Datetime.now,
                                 )
    date_issue = fields.Date(string='Issue Date')
    rev = fields.Char('Rev')
    issue = fields.Char('Issue')
    apporved_by = fields.Many2one('res.users', string='Approved By', index=True)
    local_po = fields.Char('LPO')

    create_date = fields.Datetime(string='Creation Date', readonly=True, index=True,
                                  help="Date on which sales order is created.")

    partner_id = fields.Many2one(
        'res.partner', string='Customer',

        required=True, change_default=True, index=True, tracking=1,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id),('approved','=',True)]", )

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
                                  related='pricelist_id.currency_id')
    analytic_account_id = fields.Many2one(
        'account.analytic.account', 'Analytic Account',
        readonly=True, copy=False, check_company=True,  # Unrequired company

        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="The analytic account related to a sales order.")

    narration = fields.Char('Narr')




    note = fields.Text('Notes')

    discount_type = fields.Selection([('percent', 'Percentage'), ('amount', 'Amount')], string='Discount type',default='percent')
    discount_rate = fields.Float('Discount Rate', digits=dp.get_precision('Account'),
                                 )

    amount_untaxed = fields.Monetary(string='Untaxed Amount', store=True, readonly=True, compute='_amount_all',
                                     tracking=5)

    amount_tax = fields.Monetary(string='Taxes', store=True, readonly=True, compute='_amount_all')
    amount_total = fields.Monetary(string='Total', store=True, readonly=True, compute='_amount_all', tracking=4)
    amount_discount = fields.Monetary(string='Discount', store=True, readonly=True, compute='_amount_all',
                                      digits=dp.get_precision('Account'), track_visibility='always')
    purchase_id = fields.Many2one('sale.quotation','Sales Quotation')
    order_id = fields.Many2one('sale.order','Sales Order')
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

    sales_coordinator = fields.Many2one('res.users', 'Sales Coordinator')
    user_id = fields.Many2one(
        'res.users', string='Salesperson', index=True, tracking=2)
    prepared_by_id = fields.Many2one('res.users',default=lambda self: self.env.user, string='Prepared By')


    purchase_line = fields.One2many('client.purchase.line', 'purchase_id',
                                string='Items', tracking=True,copy=True)

    quotation_count = fields.Integer(string='Quotation Count', compute='get_quotation_count', readonly=True)
    quotation_ids = fields.Many2many("sale.quotation", string='Sale Quotations', compute="get_quotation_count", readonly=True,
                                     copy=False)
    currency_rate = fields.Float("Currency Rate",default=1.00)


    state = fields.Selection([('draft','Draft'),('confirm','Confirmed'),('cancel','Cancelled')],default='draft')
    other_charge_ids = fields.One2many('sale.other.charges','cpo_id',copy=True)

    quotation_id = fields.Many2one('sale.quotation', 'Quotation',copy=False)
    reservation_id = fields.Many2one('stock.reservation','Stock Reservation',copy=False)

    amount_other_charges = fields.Monetary('Other Charges',compute='compute_other_charges')

    @api.onchange('reservation_id')
    def _onchange_reservation_id(self):
        if not self.reservation_id:
            self.purchase_line = False
            return
        self.partner_id = self.reservation_id.partner_id.id
        self.currency_id = self.reservation_id.currency_id
        order_lines = []
        self.purchase_line =  False
        for line in self.reservation_id.reservation_line:
            if line.product_id:
                purchase_line_values = {
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.product_uom_qty,
                    'product_uom':line.product_uom.id,
                    'name':line.name,
                }
                order_lines.append((0, 0, purchase_line_values))

        self.purchase_line = order_lines


    @api.onchange('quotation_id')
    def _onchange_quotation_id(self):
        if not self.quotation_id:
            self.purchase_line = False
            return
        self.partner_id = self.quotation_id.partner_id.id
        self.pricelist_id = self.quotation_id.pricelist_id.id
        self.currency_id = self.quotation_id.currency_id
        order_lines = []
        other_charges = []
        self.purchase_line =  False
        for line in self.quotation_id.quotation_line:
            if line.product_id:
                purchase_line_values = {
                    'product_id': line.product_id.id,
                    'sequence': line.sequence,
                    'product_uom_qty': line.product_uom_qty,
                    'price_unit': line.price_unit,
                    'product_uom':line.product_uom.id,
                    'name':line.name,
                    'tax_id':line.tax_id,

                }
                order_lines.append((0, 0, purchase_line_values))
        self.other_charge_ids = False

        for line in self.quotation_id.other_charge_ids:
            other_charge_line_values = {
                'other_charge_id': line.other_charge_id.id,
                'account_id': line.account_id,
                'based_on': line.based_on,
                'amt_rate': line.amt_rate,

            }
            other_charges.append((0, 0, other_charge_line_values))

        self.other_charge_ids = other_charges
        self.purchase_line = order_lines

    def action_confirm(self):
        if not self.date_issue:
            self.date_issue = fields.Date.today()

        self.state = 'confirm'
        self.apporved_by = self.env.user.id

    def action_reset(self):
        self.date_issue = False

        self.state = 'draft'


    def action_cancel(self):
        self.state = 'cancel'

    def button_dummy(self):
        for other_charge in self.other_charge_ids:
            other_charge.comp_amt()
        self.supply_rate()
        return True

    @api.onchange('discount_type', 'discount_rate', 'purchase_line')
    def supply_rate(self):

        for order in self:
            if order.discount_type == 'percent':
                for line in order.purchase_line:
                    line.discount = order.discount_rate
            else:
                total = discount = 0.0
                for line in order.purchase_line:
                    total += round((line.product_uom_qty * line.price_unit))
                if order.discount_rate != 0:
                    if total > 0:
                        discount = (order.discount_rate / total) * 100
                else:
                    discount = order.discount_rate
                for line in order.purchase_line:
                    line.discount = discount

    # @api.onchange('currency_id')
    # def onchange_currency_id(self):
    #     for order in self:
    #         if order.currency_id:
    #               order.currency_rate = self.env['res.currency']._get_conversion_rate(order.company_id.currency_id,
    #                                                                             order.currency_id, order.company_id,
    #                                                                             order.date_order)

    def create_sale_order(self):
        order_lines = []
        other_charges = []

        for line in self.purchase_line:
            if line.product_id:
                quotation_line_values = {
                    'product_id': line.product_id.id,
                    'cpo_sequence': line.sequence,
                    'product_uom_qty': line.product_uom_qty,
                    'price_unit': line.price_unit,
                    'product_uom': line.product_uom.id,
                    'name': line.name,
                    'tax_id': line.tax_id.ids,
                }
                order_lines.append((0, 0, quotation_line_values))

        for line in self.other_charge_ids:
            other_charge_line_values = {
                'other_charge_id': line.other_charge_id.id,
                'account_id': line.account_id.id,
                'based_on': line.based_on,
                'amt_rate': line.amt_rate,

            }
            other_charges.append((0, 0, other_charge_line_values))

        action = self.env.ref("arrow_sales.action_create_so").sudo().read()[0]
        action['context'] = {
            'default_partner_id': self.partner_id.id,
            'default_client_po_id': self.id,
            'default_currency_id': self.currency_id.id,
            'default_company_id': self.company_id.id,
            'default_currency_rate': self.currency_rate,
            'default_payment_term_id': self.payment_term_id.id,
            'default_pricelist_id': self.pricelist_id.id,
            'default_discount_type': self.discount_type,
            'default_discount_rate': self.discount_rate,
            'default_prepared_by_id': self.prepared_by_id.id,
            'default_user_id': self.user_id.id,
            'default_sales_coordinator': self.sales_coordinator.id,
            'default_transaction_type_id': self.transaction_type_id.id,
            'default_local_po':self.local_po,
            'default_order_line': order_lines,
            'default_other_charge_ids': other_charges,

        }
        return action

    def create_quotation(self):
        # order_lines = []
        # for line in self.purchase_line:
        #         quotation_line_values = {
        #             'product_id': line.product_id.id,
        #             'product_uom_qty':line.product_uom_qty,
        #             'price_unit':line.price_unit
        #
        #         }
        #         order_lines.append((0, 0, quotation_line_values))

        if self.quotation_id:
            if self.quotation_id.order_count > 0:
                raise UserError(_('Sale Order Already created with this quotation !'))
            else:
                self.quotation_id.client_po_id = self.id
                self.quotation_id.create_order()
        else:
            action = self.env.ref("arrow_sales.action_create_estimate").sudo().read()[0]
            action['context'] = {
                'default_client_po_id': self.id,
                'default_partner_id': self.partner_id.id,
                'default_currency_id': self.currency_id.id,
                'default_company_id': self.company_id.id,
                'default_currency_rate':self.currency_rate,
                'default_payment_term_id': self.payment_term_id.id,
                'default_pricelist_id':self.pricelist_id.id,
                'default_discount_type':self.discount_type,
                'default_discount_rate':self.discount_rate,
                'default_prepared_by_id':self.prepared_by_id.id,
                'default_user_id':self.user_id.id,
                'default_sales_coordinator':self.sales_coordinator.id,

                # 'default_quotation_line': order_lines,

            }
            return action

    def action_view_quotation(self):

        return {
            "type": "ir.actions.act_window",
            "res_model": "sale.quotation",
            "domain": [("id", "in", self.quotation_ids.ids)],
            'view_type': 'form',
            'view_mode': 'tree,form',
            "name": "Sales Quotation "
        }
    @api.model
    def create(self,vals):
        vals['name'] =self.env['ir.sequence'].next_by_code('client.purchase.order')
        res = super(ClinetPurchaseOrder, self).create(vals)
        if res:
            res.button_dummy()
        return res

    @api.onchange('partner_id')
    def onchange_partner_id(self):

        if not self.partner_id:
            self.update({


                'payment_term_id': False,

            })
            return


        partner_user = self.partner_id.user_id or self.partner_id.commercial_partner_id.user_id
        values = {
            'pricelist_id': self.partner_id.property_product_pricelist and self.partner_id.property_product_pricelist.id or False,
            'payment_term_id': self.partner_id.property_payment_term_id and self.partner_id.property_payment_term_id.id or False,

            'user_id': partner_user.id or self.env.uid
        }

        self.update(values)

    @api.depends('purchase_line.price_total', 'currency_rate', 'amount_other_charges')
    def _amount_all(self):
        """
        Compute the total amounts of the CPO.
        """
        for order in self:
            amount_untaxed = amount_tax = amount_discount = 0.0
            for line in order.purchase_line:
                amount_untaxed += line.price_subtotal + ((line.product_uom_qty * line.price_unit * line.discount) / 100)
                amount_tax += line.price_tax
                amount_discount += (line.product_uom_qty * line.price_unit * line.discount) / 100
            am_tax = amount_tax * order.currency_rate
            am_discount = amount_discount * order.currency_rate
            am_other = order.amount_other_charges

            am_total = amount_untaxed + am_tax  + am_other - am_discount
            order.update({
                'amount_untaxed': amount_untaxed,
                'amount_tax': am_tax,
                'amount_discount': am_discount,
                'amount_total': am_total,
            })


    # @api.depends('purchase_line.price_total','currency_rate')
    # def _amount_all(self):
    #
    #     for order in self:
    #         amount_untaxed = amount_tax = 0.0
    #         for line in order.purchase_line:
    #             amount_untaxed += line.price_subtotal
    #             amount_tax += line.price_tax
    #         if order.currency_id:
    #             am_tax = order.currency_id.round(amount_tax) * order.currency_rate
    #             order.update({
    #                 'amount_untaxed': amount_untaxed,
    #                 'amount_tax': am_tax,
    #                 'amount_total': amount_untaxed + am_tax,
    #             })


    @api.onchange('partner_id')
    def onchange_partner_id(self):

        if not self.partner_id:
            self.update({

                'payment_term_id': False,
                'fiscal_position_id': False,
            })
            return

        addr = self.partner_id.address_get(['delivery', 'invoice'])
        partner_user = self.partner_id.user_id or self.partner_id.commercial_partner_id.user_id
        values = {
            'pricelist_id': self.partner_id.property_product_pricelist and self.partner_id.property_product_pricelist.id or False,
            'payment_term_id': self.partner_id.property_payment_term_id and self.partner_id.property_payment_term_id.id or False,

            'user_id': partner_user.id or self.env.uid
        }
        if self.env['ir.config_parameter'].sudo().get_param(
                'account.use_invoice_terms') and self.env.company.invoice_terms:
            values['note'] = self.with_context(lang=self.partner_id.lang).env.company.invoice_terms

        # Use team of salesman if any otherwise leave as-is

        self.update(values)


class ClientPurchaseLine(models.Model):
    _name = 'client.purchase.line'

    @api.depends('product_id', 'price_unit')
    def compute_rate(self):
        for line in self:
            aed_currency_rate = self.env['res.currency'].search([('name', '=', 'AED')]).rate
            usd_currency_rate = self.env['res.currency'].search([('name', '=', 'USD')]).rate
            if line.product_id and line.product_id.weight > 0:
                line.rate_in_ton = (line.price_unit * aed_currency_rate * 1000 / line.product_id.weight) / 3.6745
            else:
                line.rate_in_ton = 0.0

    purchase_id = fields.Many2one('client.purchase.order', string='Client Purchase Order')

    name = fields.Text(string='Description', required=True)
    sequence = fields.Char(string='Sequence')

    price_unit = fields.Float('Unit Price', required=True, digits='Product Price', default=0.0)

    price_subtotal = fields.Monetary(compute='_compute_amount', string='Subtotal', readonly=True, store=True)

    price_tax = fields.Float(compute='_compute_amount', string='Total Tax', readonly=True, store=True)
    price_total = fields.Monetary(compute='_compute_amount', string='Total', readonly=True, store=True)

    
    tax_id = fields.Many2many('account.tax', string='Taxes',
                              domain=['|', ('active', '=', False), ('active', '=', True)])

    rate_in_ton = fields.Monetary('Rate in Ton', compute='compute_rate')
    coo = fields.Many2one('res.country','Origin',related='product_template_id.origin_id')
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
    qty_delivered = fields.Float('Delivered', copy=False,
                               compute_sudo=True,
                                 digits='Product Unit of Measure', default=0.0,compute='comp_qty_sale_order')
    qty_delivered_manual = fields.Float('Delivered Manually', copy=False, digits='Product Unit of Measure', default=0.0)

    qty_invoiced = fields.Float(
        string='Invoiced', readonly=True,
        digits='Product Unit of Measure',compute='comp_qty_sale_order')
    state = state = fields.Selection([('draft','Draft'),('confirm','Confirmed'),('cancel','Cancelled')],related='purchase_id.state')

    @api.depends('purchase_id')
    def comp_qty_sale_order(self):
        for rec in self:
            qty_inv = 0
            qty_del = 0
            if rec.purchase_id:
                sale_order = self.env['sale.order'].search([('client_po_id','=',rec.purchase_id.id)])
                if sale_order:
                    product_id = rec.product_id
                    cpo_sequence = rec.sequence
                    for line in sale_order.order_line:
                        if line.product_id == product_id and line.cpo_sequence == cpo_sequence:
                            qty_inv += line.qty_invoiced
                            qty_del += line.qty_delivered
            rec.qty_delivered = qty_del
            rec.qty_invoiced = qty_inv





    salesman_id = fields.Many2one(related='purchase_id.user_id', store=True, string='Salesperson', readonly=True)
    currency_id = fields.Many2one(related='purchase_id.currency_id', depends=['purchase_id'], store=True, string='Currency')
    currency_rate = fields.Float("Currency Rate")
    company_id = fields.Many2one(related='purchase_id.company_id', string='Company', store=True, readonly=True, index=True)
    quotation_partner_id = fields.Many2one(related='purchase_id.partner_id', store=True, string='Customer', readonly=False)
    analytic_tag_ids = fields.Many2many(
        'account.analytic.tag', string='Analytic Tags',
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]")

    discount = fields.Float(string='Discount (%)', digits='Discount', default=0.0)


    price_subtotal_wo_disc = fields.Monetary(string='Subtotal(W/O Discount)', compute='_get_price_subtotal_wo_disc')

    def _get_price_subtotal_wo_disc(self):
        for each in self:
            each.price_subtotal_wo_disc = each.price_subtotal + (each.product_uom_qty * each.price_unit * (each.discount / 100.0))

    @api.depends('product_uom_qty', 'discount', 'price_unit', 'tax_id', 'purchase_id.currency_rate')
    def _compute_amount(self):
        """
        Compute the amounts of the SO line.
        """
        for line in self:
            price = line.price_unit * (1 - (line.discount or 0.0) / 100.0)
            taxes = line.with_context(override_currency_rate=line.purchase_id.currency_rate).tax_id.compute_all(price, line.purchase_id.currency_id, line.product_uom_qty,
                                            product=line.product_id, partner=line.purchase_id.partner_shipping_id)
            vat = taxes['total_excluded']
            vat1 = line.purchase_id.currency_rate
            line.update({
                'price_tax': sum(t.get('amount', 0.0) for t in taxes.get('taxes', [])),
                'price_total': taxes['total_included'],
                'price_subtotal': vat * vat1,
            })



    # @api.depends('product_uom_qty', 'price_unit', 'tax_id','purchase_id.currency_rate')
    # def _compute_amount(self):
    #     """
    #     Compute the amounts of the SO line.
    #     """
    #     for line in self:
    #         price = line.price_unit
    #         taxes = line.tax_id.compute_all(price, line.purchase_id.currency_id, line.product_uom_qty,
    #                                         product=line.product_id, partner=line.purchase_id.partner_shipping_id)
    #         price1 = taxes['total_included'] * line.purchase_id.currency_rate
    #         price2 = taxes['total_excluded'] * line.purchase_id.currency_rate
    #         line.update({
    #             'price_tax': sum(t.get('amount', 0.0) for t in taxes.get('taxes', [])),
    #             'price_total': price1,
    #             'price_subtotal': price2,
    #         })
    def _compute_tax_id(self):
        for line in self:
            fpos = line.purchase_id.fiscal_position_id or line.purchase_id.partner_id.property_account_position_id
            # If company_id is set, always filter taxes by the company
            taxes = line.product_id.taxes_id.filtered(lambda r: not line.company_id or r.company_id == line.company_id)
            line.tax_id = fpos.map_tax(taxes, line.product_id, line.purchase_id.partner_shipping_id) if fpos else taxes

    @api.onchange('product_id')
    def product_id_change(self):
        if not self.product_id:
            return

        vals = {}
        if not self.product_uom or (self.product_id.uom_id.id != self.product_uom.id):
            vals['product_uom'] = self.product_id.uom_id
            vals['product_uom_qty'] = self.product_uom_qty or 1.0

        product = self.product_id.with_context(
            lang=self.purchase_id.partner_id.lang,
            partner=self.purchase_id.partner_id,
            quantity=vals.get('product_uom_qty') or self.product_uom_qty,
            date=self.purchase_id.date_order,
            pricelist=self.purchase_id.pricelist_id.id,
            uom=self.product_uom.id
        )


        vals['name'] = self.product_id.name
        self._compute_tax_id()

        # if self.purchase_id.pricelist_id and self.purchase_id.partner_id:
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

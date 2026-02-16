from odoo import api, fields, models, _
from odoo.addons.base.models.decimal_precision import dp
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero
from datetime import datetime, date, timedelta
from dateutil.relativedelta import relativedelta, TH
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_round, float_is_zero
from odoo.tools.float_utils import float_compare, float_is_zero, float_repr, float_round
from itertools import groupby
from operator import itemgetter
import logging
_logger = logging.getLogger(__name__)

class Driver(models.Model):
    _name = 'kg.driver'
    _description = 'Driver'

    name = fields.Char('Driver Name', required=True)


class Vehicle(models.Model):
    _name = 'kg.vehicle'
    _description = 'Vehicle'

    name = fields.Char('Name', required=True)


class StockPicking(models.Model):
    _inherit = 'stock.picking'
    _sql_constraints = [
        ('name_uniq', 'CHECK(1=1)', 'Reference must be unique per company!'),
    ]

    def _needs_automatic_assign(self):
        self.ensure_one()
        if self.sale_id:
            return True
        return super()._needs_automatic_assign()



    state = fields.Selection([
        ('draft', 'Draft'),
        ('waiting', 'Waiting Another Operation'),
        ('confirmed', 'Waiting'),
        ('assigned', 'In-Transit'),
        ('done', 'Done'),
        ('cancel', 'Cancelled'),
    ], string='Status', compute='_compute_state',
        copy=False, index=True, readonly=True, store=True, tracking=True,
        help=" * Draft: The transfer is not confirmed yet. Reservation doesn't apply.\n"
             " * Waiting another operation: This transfer is waiting for another operation before being ready.\n"
             " * Waiting: The transfer is waiting for the availability of some products.\n(a) The shipping policy is \"As soon as possible\": no product could be reserved.\n(b) The shipping policy is \"When all products are ready\": not all the products could be reserved.\n"
             " * Ready: The transfer is ready to be processed.\n(a) The shipping policy is \"As soon as possible\": at least one product has been reserved.\n(b) The shipping policy is \"When all products are ready\": all product have been reserved.\n"
             " * Done: The transfer has been processed.\n"
             " * Cancelled: The transfer has been cancelled.")
    return_picking = fields.Boolean('Returned', default=False)
    client_po_id = fields.Many2one('client.purchase.order', 'Client PO', compute='_get_client_po_id')
    warehouse_id = fields.Many2one('stock.warehouse', string='Warehouse', domain="[('company_id', '=', company_id)]")
    name = fields.Char('Reference', default='New',copy=False, index=True, readonly=True)

    transaction_type_id = fields.Many2one('transaction.type', 'Transaction Type',tracking=True)
    journal_id = fields.Many2one('account.journal', 'Journal')
    shipping_terms_id = fields.Many2one('shipping.terms', 'Shipping Terms',tracking=True)
    transaction_number = fields.Char('Transaction Number', related='sale_id.transaction_number')
    local_po = fields.Char('LPO', related='sale_id.local_po')

    # hidden_charges = fields.Float('Hidden Charges',related='sale_id.hidden_charges')
    transport_charges = fields.Float('Transport Charges', related='sale_id.transport_charges')
    galv_test_charges = fields.Float('Galv & Test Charges', related='sale_id.galv_test_charges')

    @api.onchange('transaction_type_id')
    def onchange_transaction_type(self):
        res ={}
        if self.transaction_type_id:
            self.journal_id = self.transaction_type_id.journal_id
            if self._origin.transaction_type_id.export_check and self.state=='done':
                if self.transaction_type_id.export_check == False:
                    raise ValidationError(_("Can not change export transaction to other type"))
            if self._origin.transaction_type_id.local_check and self.state=='done':
                if self.transaction_type_id.local_check == False:
                    raise ValidationError(_("Can not change local transaction to other type"))
            if self.picking_type_code == 'outgoing':
                if self.transaction_type_id.type == 'purchase':
                    raise ValidationError(_("Can not select transaction type of purchase"))
                sale_tr = self.env['transaction.type'].search([('type','=','sale')]).ids
                res['domain'] = {'transaction_type_id': [('id', 'in', sale_tr)]}
                return res
            if self.picking_type_code == 'incoming':
                if self.transaction_type_id.type == 'sale':
                    raise ValidationError(_("Can not select transaction type of Sale"))
                pur_tr = self.env['transaction.type'].search([('type','=','purchase')]).ids
                res['domain'] = {'transaction_type_id': [('id', 'in', pur_tr)]}
                return res
        else:
            self.journal_id = False
            if self.picking_type_code == 'outgoing':
                sale_tr = self.env['transaction.type'].search([('type','=','sale')]).ids
                res['domain'] = {'transaction_type_id': [('id', 'in', sale_tr)]}
                return res
            if self.picking_type_code == 'incoming':
                pur_tr = self.env['transaction.type'].search([('type','=','purchase')]).ids
                res['domain'] = {'transaction_type_id': [('id', 'in', pur_tr)]}
                return res

    def _create_backorder(self):
        """ This method is called when the user chose to create a backorder. It will create a new
        picking, the backorder, and move the stock.moves that are not `done` or `cancel` into it.
        """
        backorders = self.env['stock.picking']
        for picking in self:
            moves_to_backorder = picking.move_lines.filtered(lambda x: x.state not in ('done', 'cancel'))
            if moves_to_backorder:
                backorder_picking = picking.copy({
                    'name': '/',
                    'move_lines': [],
                    'move_line_ids': [],
                    'backorder_id': picking.id
                })
                picking.message_post(
                    body=_('The backorder <a href=# data-oe-model=stock.picking data-oe-id=%d>%s</a> has been created.') % (
                        backorder_picking.id, backorder_picking.name))
                moves_to_backorder.write({'picking_id': backorder_picking.id})
                moves_to_backorder.move_line_ids.package_level_id.write({'picking_id':backorder_picking.id})
                moves_to_backorder.mapped('move_line_ids').write({'picking_id': backorder_picking.id})
                backorders |= backorder_picking
        backorders_to_assign = backorders.filtered(lambda picking: picking._needs_automatic_assign())
        if backorders_to_assign:
            backorders_to_assign.action_assign()
            backorders_to_assign.update({'scheduled_date':date.today()})
        return backorders


    def _needs_automatic_assign(self):
        self.ensure_one()
        return True

    def picking_move_entry(self):
        for rec in self:
            pickings = self.env['stock.picking'].search([('state', '=', 'done')])
            for i in pickings:
                for j in i.move_lines:
                    val = self.env['stock.valuation.layer'].search([('stock_move_id', '=', j.id)])
                    for k in val.account_move_id.line_ids:
                        k.write({'picking_id':i.id})



    def _log_activity(self, render_method, documents):
        """ Log a note for each documents, responsible pair in
        documents passed as argument. The render_method is then
        call in order to use a template and render it with a
        rendering_context.

        :param documents dict: A tuple (document, responsible) as key.
        An activity will be log by key. A rendering_context as value.
        If used with _log_activity_get_documents. In 'DOWN' stream
        cases the rendering_context will be a dict with format:
        {'stream_object': ('orig_object', new_qty, old_qty)}
        'UP' stream will add all the documents browsed in order to
        get the final/upstream document present in the key.
        :param render_method method: a static function that will generate
        the html note to log on the activity. The render_method should
        use the args:
            - rendering_context dict: value of the documents argument
        the render_method should return a string with an html format
        :param stream string:
        """
        for (parent, responsible), rendering_context in documents.items():
            note = render_method(rendering_context)
            # parent.activity_schedule(
            #     'mail.mail_activity_data_warning',
            #     date.today(),
            #     note=note,
            #     user_id=responsible.id or SUPERUSER_ID
            # )

        if self.partner_id:
            for picking in self.filtered(
                    lambda p: p.location_id.usage == 'supplier' or p.location_dest_id.usage == 'customer'):
                picking.message_subscribe([self.partner_id])

        return True

    def _get_client_po_id(self):
        for each in self:
            order_id = self.env['sale.order'].search([('name', '=', each.origin)])
            each.client_po_id = order_id.client_po_id.id

    @api.depends('move_lines.price_total', 'currency_rate', 'accrual_rate', 'accrual_type')
    def _amount_all(self):
        """
        Compute the total amounts of the RO.
        """
        for picking in self:
            amount_untaxed = amount_tax = converted_tax = converted_untax = orginal_untaxed = 0.0
            for line in picking.move_ids_without_package:
                amount_untaxed += line.price_total
                amount_tax += line.price_tax
                converted_untax += line.quantity_done * line.price_unit_aed
                orginal_untaxed += line.quantity_done * line.price_unit_store_aed
            am_tax = amount_tax

            if picking.currency_rate > 1:
                converted_tax = am_tax * picking.currency_rate
                # converted_untax = amount_untaxed * picking.currency_rate
            else:
                if picking.currency_rate != 0:
                    converted_tax = am_tax / picking.currency_rate

                # converted_untax = amount_untaxed / picking.currency_rate
            picking.amount_untaxed = amount_untaxed
            picking.amount_tax = am_tax
            picking.amount_total = amount_untaxed + amount_tax
            picking.converted_amount_untaxed = converted_untax
            picking.converted_amount_tax = converted_tax
            picking.converted_amount_total = (converted_untax + converted_tax)
            picking.orginal_amount_untaxed = orginal_untaxed


    pricelist_id = fields.Many2one(
        'product.pricelist', string='Pricelist', check_company=True,  # Unrequired company
        readonly=True,domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]",
        help="If you change the pricelist, only newly added lines will be affected.")

    payment_term_id = fields.Many2one(
        'account.payment.term', string='Payment Terms', check_company=True,  # Unrequired company
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]", )

    amount_untaxed = fields.Monetary(string='Untaxed Amount', store=True, readonly=True, compute='_amount_all',tracking=5)
    amount_by_group = fields.Binary(string="Tax amount by group", compute='_amount_by_group',
                                    help="type: [(name, amount, base, formated amount, formated base)]")
    amount_tax = fields.Monetary(string='Taxes', store=True, readonly=True, compute='_amount_all')
    amount_total = fields.Monetary(string='Total', store=True, readonly=True, compute='_amount_all', tracking=4)
    converted_amount_untaxed = fields.Float(string='Untaxed Amount', store=True, readonly=True,compute='_amount_all', tracking=True)
    converted_amount_tax = fields.Float(string='Taxes', store=True, readonly=True, compute='_amount_all')
    converted_amount_total = fields.Float(string='Total', store=True, readonly=True, compute='_amount_all')
    company_currency = fields.Many2one('res.currency', related='company_id.currency_id')
    currency_id = fields.Many2one('res.currency', 'Currency', default=lambda self: self.env.company.currency_id.id)
    boe_id = fields.Many2one('bill.of.entry', 'BOE')
    heat_number_id = fields.Many2many('heat.number', string='Heat Number')
    heat_number_remarks = fields.Char(string='Remarks')
    kg_invoice_id = fields.Many2one('account.move', 'Invoice', copy=False)
    accrual_invoice_id = fields.Many2one('account.move', 'Accrual Invoice', copy=False)
    currency_rate = fields.Float("Currency Rate", default=1.00, copy=True, digits=(16, 3))
    reservation_id = fields.Many2one('stock.reservation', 'Reservation')
    vehicle_id = fields.Many2one('kg.vehicle', 'Vehicle')
    driver_id = fields.Many2one('kg.driver', 'Driver')
    order_name = fields.Char('PO Reference', copy=True)
    remarks = fields.Text('Remarks')
    technical_notes = fields.One2many('notes.remarks', 'stock_id', 'Notes and Remarks')
    accrual_type = fields.Selection([('percent', 'Percentage'), ('amount', 'Amount')], string='Accrual type',
                                   default='percent', copy=True)
    accrual_rate = fields.Float('Accrual Rate', digits=dp.get_precision('Account'),copy=True)
    po_accrual_rate = fields.Float('Original Accrual Rate', copy=True, compute='_get_po_accrual_rate')
    cheque_number = fields.Char('Cheque Number')
    cheque_date = fields.Date('Cheque Date', )
    journal_partner_bank_id = fields.Many2one('res.partner.bank', string='Bank Account',
                                              domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]")

    other_charge_ids = fields.One2many('sale.other.charges', compute='compute_other_charges')

    issue = fields.Char('Issue', related='sale_id.issue')
    narration = fields.Char('Narration', related='sale_id.narration')

    vendor_do_no = fields.Char('Vendor DO#')
    vendor_do_date = fields.Date('Vendor DO Date')
    vendor_invoice_no = fields.Char('Vendor Invoice#')

    orginal_amount_untaxed = fields.Float('Original Amount Untaxed', compute='_amount_all')

    def compute_other_charges(self):
        for rec in self:
            if rec.sale_id:
                other_charges = self.env['sale.other.charges'].search([('sale_id', '=', rec.sale_id.id)])
            elif rec.purchase_id:
                other_charges = self.env['sale.other.charges'].search([('purchase_id', '=', rec.purchase_id.id)])
            else:
                other_charges = []
            rec.other_charge_ids = other_charges

    def _get_po_accrual_rate(self):
        for picking in self:
            order_id = self.env['purchase.order'].search([('name', '=', picking.origin),('partner_id', '=', picking.partner_id.id)],limit=1)
            picking.po_accrual_rate = order_id.accrual_rate

    @api.onchange('boe_id', 'partner_id')
    def onchange_boe_id(self):
        if self.boe_id:
            boe = self.env['stock.picking'].search([('boe_id', '=', self.boe_id.id)])
            if boe and (boe.partner_id.id != self.partner_id.id):
                raise ValidationError(_("You cannot use the same BOE which was allocated for a different supplier !"))
            self.warehouse_id = self.boe_id.warehouse_id.id
            for move in self.move_ids_without_package:
                move.boe_id = self.boe_id.id

    def create_invoice_from_delivery(self):
        pass


    def create_single_vendor_bill(self):
        stock_orders = self.env['stock.picking'].browse(self._context.get('active_ids'))
        partners = [order.partner_id.id for order in stock_orders]
        not_confirmed_order = []
        for order in stock_orders:
            if order.kg_invoice_id and order.kg_invoice_id.state != 'cancel':
                raise UserError(_('Invoice already created for one or many orders'))
            if order.state != 'assigned':
                not_confirmed_order.append(order.name)
            else:
                pass
        if (len(stock_orders)) < 2:
            raise UserError(_('Please select atleast two Delivery Order to create Single Invoice'))
        else:
            if (len(set(partners)) != 1):
                raise UserError(_('Please select Delivery Order whose "Contacts" are same to create Single Invoice.'))
            else:
                customer_invoice_id = self.prepare_vendor_bill()
                return customer_invoice_id

    def prepare_vendor_bill(self):
        stock_orders = self.env['stock.picking'].browse(self._context.get('active_ids'))
        invoice_lines = []
        line = []
        purchase = True
        other_charges_aray = []
        numerator = 0
        denominator = 0
        for order in stock_orders:
            for data in order.move_ids_without_package:
                invoice_lines.append(((0, 0, {
                    'product_id': data.product_id.id,
                    'name': data.product_id.name,
                    'account_id': data.product_id.categ_id.property_stock_account_input_categ_id and data.product_id.categ_id.property_stock_account_input_categ_id.id,
                    'tax_ids': data.tax_id.ids,
                    'product_uom_id': data.product_uom.id,
                    'quantity': data.quantity_done,
                    'price_unit': data.price_unit_store if data.edit_price_unit ==0 else data.edit_price_unit,
                    'discount': data.discount if data.picking_code == 'outgoing' else 0,
                })))
            po_order = self.env['purchase.order'].search([('name', '=', order.order_name)], limit=1)
            if po_order:
                journal = self.env['account.journal'].search([('name', '=', 'Vendor Bills'), ('type', '=', 'purchase'),('company_id', '=', order.company_id.id)])
                if len(journal) == 0:
                    journal_values = {
                        'name': 'Vendor Bills',
                        'type': 'purchase',
                        'code': 'VB',
                        'company_id': order.company_id.id,
                    }
                    journal = self.env['account.journal'].create(journal_values)
                invoice_bank_id = order.partner_id.bank_ids[:1]
                amt_untaxed = order.orginal_amount_untaxed
                numerator += order.orginal_amount_untaxed
                denominator = po_order.converted_amount_untaxed
                accrual_amt = po_order.converted_amount_untaxed
                if accrual_amt > 0:
                    other_charge_disc_percent = amt_untaxed / accrual_amt
                for other_charge in po_order.other_charge_ids:
                    if other_charge.based_on == 'amount':
                        other_amt_rate = other_charge.amt_rate * other_charge_disc_percent
                        other_amount = other_charge.amount * other_charge_disc_percent
                    else:
                        other_amt_rate = other_charge.amt_rate * other_charge_disc_percent
                        other_amount = other_charge.amount * other_charge_disc_percent

                    other_charges = {
                        'other_charge_id': other_charge.other_charge_id.id,
                        'account_id': other_charge.account_id.id,
                        'based_on': other_charge.based_on,
                        'amt_rate': other_amt_rate,
                        'amount': other_amount
                    }
                    move_other_charge_id = self.env['sale.other.charges'].create(other_charges)
                    other_charges_aray.append(move_other_charge_id)
                    other_charges = {
                        'sequence': False,
                        'exclude_from_invoice_tab': False,
                        'name': other_charge.other_charge_id.name,
                        'product_id': other_charge.other_charge_id.product_id.id,
                        'product_uom_id': other_charge.other_charge_id.uom.id,
                        'account_id': other_charge.account_id and other_charge.account_id.id,
                        'quantity': 1,
                        'discount': 0,
                        'price_unit': other_amount,
                        'tax_ids': [(6, 0, [])],
                        'analytic_tag_ids': [(6, 0, [])],
                        'sale_line_ids': False,
                        'is_other_charge': True,
                        'other_charge_line_id': move_other_charge_id.id
                    }
                    invoice_lines.append((0, 0, other_charges))
            elif order.sale_id:
                purchase = False
                numerator += order.amount_untaxed
                denominator = order.sale_id.amount_untaxed
                amt_untaxed = order.amount_untaxed
                amt_untaxed_so = order.sale_id.amount_untaxed
                if amt_untaxed_so > 0:
                    other_charge_disc_percent = amt_untaxed / amt_untaxed_so
                for other_charge in order.sale_id.other_charge_ids:
                    # if not other_charge.move_line_id:
                    if other_charge.based_on == 'amount':
                        other_amt_rate = other_charge.amt_rate * other_charge_disc_percent
                        other_amount = other_charge.amount * other_charge_disc_percent
                    else:
                        other_amt_rate = other_charge.amt_rate * other_charge_disc_percent
                        other_amount = other_charge.amount * other_charge_disc_percent

                    other_charges = {
                        'other_charge_id': other_charge.other_charge_id.id,
                        'account_id': other_charge.account_id.id,
                        'based_on': other_charge.based_on,
                        'amt_rate': other_amt_rate,
                        'amount': other_amount
                    }
                    move_other_charge_id = self.env['sale.other.charges'].create(other_charges)
                    other_charges_aray.append(move_other_charge_id)
                    other_charges = {
                        'sequence': False,
                        'exclude_from_invoice_tab':False,
                        'name': other_charge.other_charge_id.name,
                        'product_id': other_charge.other_charge_id.product_id.id,
                        'product_uom_id': other_charge.other_charge_id.uom.id,
                        'account_id': other_charge.account_id and other_charge.account_id.id,
                        'quantity': 1,
                        'discount': 0,
                        'price_unit': other_amount,
                        'tax_ids': [(6, 0, [])],
                        'analytic_tag_ids': [(6, 0, [])],
                        'sale_line_ids': False,
                        'is_other_charge': True,
                        'other_charge_line_id': move_other_charge_id.id
                    }
                    invoice_lines.append((0, 0, other_charges))
                journal = self.env['account.journal'].search([('name', '=', 'Customer Invoices'), ('type', '=', 'sale'),('company_id', '=', order.company_id.id)])
                if len(journal) == 0:
                    journal_values = {
                        'name': 'Customer Invoices',
                        'type': 'sale',
                        'code': 'CI',
                        'company_id': order.company_id.id,
                    }
                    journal = self.env['account.journal'].create(journal_values)
                invoice_bank_id = order.company_id.partner_id.bank_ids[:1]

        if purchase:
            if po_order.discount_type == 'amount' and denominator > 0:
                discount_rate = po_order.discount_rate * (numerator / denominator)
            else:
                discount_rate = po_order.discount_rate
            values = {
                'move_type': 'in_invoice',
                'partner_id': order.partner_id.id,
                'currency_id': order.company_id.currency_id.id,
                'invoice_date': date.today(),
                'manual_currency_rate_active': True,
                'manual_currency_rate': order.currency_rate,
                'date': date.today(),
                'journal_id': journal.id,
                'po_id': po_order.id,
                'invoice_payment_term_id': order.payment_term_id.id,
                'invoice_origin': order.name,
                'partner_bank_id': invoice_bank_id,
                'invoice_line_ids': invoice_lines,
                'amount_by_group': po_order.amount_tax
            }

        else:
            if order.sale_id.discount_type == 'amount' and denominator > 0:
                discount_rate = order.sale_id.discount_rate * (numerator / denominator)
            else:
                discount_rate = order.sale_id.discount_rate
            values = {
                'move_type': 'out_invoice',
                'partner_id': order.partner_id.id,
                'currency_id': order.company_id.currency_id.id,
                'invoice_date': date.today(),
                'manual_currency_rate_active': True,
                'manual_currency_rate': order.currency_rate,
                'discount_rate': discount_rate,
                'discount_type': order.sale_id.discount_type,
                'date': date.today(),
                'journal_id': journal.id,
                'sale_id': order.sale_id.id,
                'invoice_origin': order.name,
                'invoice_payment_term_id': order.payment_term_id.id,
                'partner_bank_id': invoice_bank_id,
                'invoice_line_ids': invoice_lines,
            }

        invoice_id = self.env['account.move'].create(values)
        invoice_id.action_post()

        for other_charge in other_charges_aray:
            other_charge.invoice_id = invoice_id.id

        for order1 in stock_orders:
            order1.kg_invoice_id = invoice_id.id
            if order.sale_id:
                invoice_status = True
                picking = self.env['stock.picking'].search([('sale_id', '=', order.sale_id.id)])
                for pick in picking:
                    if pick.kg_invoice_id.id == False:
                        invoice_status = False
                        break
                if invoice_status == True:
                    order.sale_id.invoice_status = 'invoiced'
            if order.purchase_id:
                invoice_status = True
                picking = self.env['stock.picking'].search([('purchase_id', '=', order.purchase_id.id)])
                for pick in picking:
                    if pick.kg_invoice_id.id == False:
                        invoice_status = False
                        break
                if invoice_status == True:
                    order.purchase_id.invoice_status = 'invoiced'
        return invoice_id

    def create_invoice_delivery(self):
        for order in self:
            if order.state == 'done':
                date = self._context.get('date') or fields.Date.today()
                company = self.env['res.company'].browse(self._context.get('company_id')) or self.env.company
                if order.kg_invoice_id and order.kg_invoice_id.id and order.kg_invoice_id.state != 'cancel':
                    raise UserError(_('Invoice Already created.Please cancel invoice to create new one'))
                inv_obj = self.env['account.move']
                values = {}
                account = self.env['account.account'].search([('name', '=', 'Cost of Goods Sold in Trading')])
                lines = []
                journal_lines = []
                line = []
                crd_line = {}
                dbt_line = {}
                po_order = self.env['purchase.order'].search([('name', '=', order.order_name)], limit=1)
                other_charges_aray = []
                if po_order:
                    amt_untaxed = order.orginal_amount_untaxed
                    accrual_amt = po_order.converted_amount_untaxed
                    for other_charge in po_order.other_charge_ids:
                        other_amt_rate = other_charge.amt_rate

                        if other_charge.customs_duty == False:
                            discounted_rate = sum(order.price_subtotal for order in po_order.order_line)
                            amt = discounted_rate * (other_charge.amt_rate / 100)

                        elif other_charge.customs_duty == True:
                            if po_order.transaction_type_id.export_check == False:
                                discounted_rate = sum(order.price_subtotal for order in po_order.order_line)
                                amt = discounted_rate * (other_charge.amt_rate / 100)
                                # other_charge.amount = amt

                            if po_order.transaction_type_id.export_check == True:
                                other_charges_sum = sum(each.amount for each in self.env['sale.other.charges'].search(
                                    [('purchase_id', '=', po_order.id), ('customs_duty', '=', False)]))
                                discounted_sum = sum(order.price_subtotal for order in po_order.order_line)
                                discounted_rate = discounted_sum + other_charges_sum
                                amount = discounted_rate * (other_charge.amt_rate / 100)
                        other_charges = {
                            'other_charge_id': other_charge.other_charge_id.id,
                            'account_id': other_charge.account_id.id,
                            'based_on': other_charge.based_on,
                            'amt_rate': other_charge.amt_rate,
                            'amount': other_charge.amount
                        }
                        move_other_charge_id = self.env['sale.other.charges'].create(other_charges)
                        other_charges_aray.append(move_other_charge_id)
                        other_charges = {
                            'sequence': False,
                            'name': other_charge.other_charge_id.name,
                            'product_id': other_charge.other_charge_id.product_id.id,
                            'product_uom_id': other_charge.other_charge_id.uom.id,
                            'account_id': other_charge.account_id and other_charge.account_id.id,
                            'quantity': 1,
                            'discount': 0,
                            'price_unit': other_charge.amount,
                            'tax_ids': [(6, 0, [])],
                            'analytic_tag_ids': [(6, 0, [])],
                            'sale_line_ids': False,
                            'is_other_charge': True,
                            'other_charge_line_id': move_other_charge_id.id
                        }
                        lines.append((0, 0, other_charges))
                    journal = self.transaction_type_id.journal_id if not self.journal_id else self.journal_id
                    if len(journal) == 0:
                        raise UserError('Journal missing in transaction type')
                    total_accrual = 0
                    for data in order.move_ids_without_package.filtered(lambda l: l.quantity_done > 0):
                        qty_done = data.quantity_done if data.quantity_done > 0 else data.product_uom_qty
                        ac_amount = data.accrual_amount if data.edit_price_unit == 0 else data.picking_id.accrual_rate
                        # accrual_tot_amount = ac_amount * qty_done
                        accrual_tot_amount = data.accrual_amount * qty_done
                        accrual_rate_amount = data.accrual_rate * qty_done
                        if accrual_tot_amount != 0:
                            crd_line = {
                                'account_id': order.company_id.accrual_liability_account.id,
                                'partner_id': order.partner_id.id,
                                'name': 'Accrual Entry'+"-"+order.name,
                                'amount_currency':-accrual_rate_amount if order.location_dest_id.usage == 'internal' else accrual_rate_amount,
                                'currency_id':order.currency_id.id,
                                'debit':0 if order.location_dest_id.usage == 'internal' else accrual_tot_amount,
                                'exclude_from_invoice_tab':True,
                                'credit':accrual_tot_amount if order.location_dest_id.usage == 'internal' else 0,
                            }
                            dbt_line = {
                                'account_id': journal.default_account_id.id,
                                'partner_id': order.partner_id.id,
                                'name': 'Accrual Entry'+"-"+order.name,
                                'currency_id': order.currency_id.id,
                                'amount_currency': accrual_rate_amount if order.location_dest_id.usage == 'internal' else -accrual_rate_amount,
                                'debit': accrual_tot_amount if order.location_dest_id.usage == 'internal' else 0,
                                'exclude_from_invoice_tab': True,
                                'credit': 0 if order.location_dest_id.usage == 'internal' else accrual_tot_amount,
                            }
                        total_accrual += accrual_tot_amount
                        vals = {
                            'product_id': data.product_id.id,
                            'name': data.product_id.name,
                            'account_id':journal.default_account_id.id,
                            # 'account_id': data.product_id.categ_id.property_stock_account_input_categ_id and data.product_id.categ_id.property_stock_account_input_categ_id.id,
                            'tax_ids': data.tax_id.ids,
                            'product_uom_id': data.product_uom,
                            'quantity': data.quantity_done,
                            'price_unit': data.price_unit_store if data.edit_price_unit ==0 else data.edit_price_unit,
                            'discount': data.discount if data.picking_code == 'outgoing' else 0,
                            'sale_line_ids': data.sale_line_id and [(6, 0, [data.sale_line_id.id])] or False,
                        }

                        lines.append((0, 0, vals))
                        journal_lines.append((0, 0, crd_line))
                        journal_lines.append((0, 0, dbt_line))
                    invoice_bank_id = order.partner_id.bank_ids[:1]
                    discount_rate = po_order.discount_rate
                    values = {
                        'move_type': 'in_invoice' if order.location_dest_id.usage == 'internal' else 'in_refund' ,
                        'partner_id': order.partner_id.id,
                        'currency_id': order.currency_id.id,
                        'invoice_date': date.today(),
                        'manual_currency_rate_active': True,
                        'manual_currency_rate': order.currency_rate,
                        'date': date.today(),
                        'journal_id': journal.id,
                        'po_id': po_order.id,
                        'invoice_payment_term_id': order.payment_term_id.id,
                        'invoice_origin': order.name,
                        'partner_bank_id': invoice_bank_id,
                        'invoice_line_ids': lines,
                        'transaction_type_id': po_order.transaction_type_id.id,
                    }
                elif order.sale_id:
                    amt_untaxed = order.amount_untaxed
                    amt_untaxed_so = order.sale_id.amount_untaxed
                    journal = self.transaction_type_id.journal_id if not self.journal_id else self.journal_id
                    if len(journal) == 0:
                        raise UserError('Journal missing in transaction type')
                    for other_charge in order.sale_id.other_charge_ids:
                        other_amt_rate = other_charge.amt_rate
                        other_charges = {
                            'other_charge_id': other_charge.other_charge_id.id,
                            'account_id': other_charge.account_id.id,
                            'based_on': other_charge.based_on,
                            'amt_rate': other_amt_rate,
                        }
                        move_other_charge_id = self.env['sale.other.charges'].create(other_charges)
                        other_charges_aray.append(move_other_charge_id)
                        other_charges = {
                            'sequence': False,
                            'name': other_charge.other_charge_id.name,
                            'product_id': other_charge.other_charge_id.product_id.id,
                            'product_uom_id': other_charge.other_charge_id.uom.id,
                            'account_id':journal.default_account_id.id if other_charge.customs_duty == True else other_charge.account_id.id,
                            'quantity': 1,
                            'discount': 0,
                            'price_unit': other_charge.amount,
                            'tax_ids': [(6, 0, [])],
                            'analytic_tag_ids': [(6, 0, [])],
                            'sale_line_ids': False,
                            'exclude_from_invoice_tab': True,
                            'is_other_charge': True,
                            'other_charge_line_id': move_other_charge_id.id
                        }
                        lines.append((0, 0, other_charges))
                    for data in order.move_ids_without_package:
                        vals = {
                            'product_id': data.product_id.id,
                            'name': data.product_id.name,
                            'account_id':journal.default_account_id.id,
                            'tax_ids': data.tax_id.ids,
                            'product_uom_id': data.product_uom,
                            'quantity': data.quantity_done,
                            'price_unit': data.price_unit_store if data.edit_price_unit ==0 else data.edit_price_unit,
                            'discount': data.discount if data.picking_code == 'outgoing' else 0,
                            'sale_line_ids': data.sale_line_id and [(6, 0, [data.sale_line_id.id])] or False,
                        }
                        lines.append((0, 0, vals))
                    invoice_bank_id = order.company_id.partner_id.bank_ids[:1]
                    discount_rate = order.sale_id.discount_rate
                    values = {
                        'move_type': 'out_invoice' if order.location_id.usage == 'internal' else 'out_refund',
                        'partner_id': order.partner_id.id,
                        'currency_id': order.currency_id.id,
                        'invoice_date': date.today(),
                        'manual_currency_rate_active': True,
                        'manual_currency_rate': order.currency_rate,
                        'discount_rate': discount_rate,
                        'discount_type': order.sale_id.discount_type,
                        'date': date.today(),
                        'journal_id': journal.id,
                        'sale_id': order.sale_id.id,
                        'invoice_origin': order.name,
                        'invoice_payment_term_id': order.payment_term_id.id,
                        'partner_bank_id': invoice_bank_id,
                        'transaction_type_id':order.sale_id.transaction_type_id.id,
                        'shipping_terms_id':order.sale_id.shipping_terms_id.id,
                        'invoice_line_ids': lines,

                    }
                result = self.env['account.move'].create(values)
                if order.sale_id.transaction_type_id.local_check:
                    sequence_code = 'local.sale.order'
                elif order.sale_id.transaction_type_id.export_check:
                    sequence_code = 'export.sale.order'
                else:
                    sequence_code = 'other.sale.order'
                for other_charge in other_charges_aray:
                    other_charge.invoice_id = result.id
                order.kg_invoice_id = result.id
                result.supply_rate()
                if order.sale_id:
                    invoice_status = True
                    picking = self.env['stock.picking'].search([('sale_id', '=', order.sale_id.id)])
                    for pick in picking:
                        if pick.kg_invoice_id.id == False:
                            invoice_status = False
                            break
                    if invoice_status == True:
                        order.sale_id.invoice_status = 'invoiced'
                if order.purchase_id:
                    if total_accrual != 0:
                        result.update({'line_ids':journal_lines})

                    invoice_status = True
                    picking = self.env['stock.picking'].search([('purchase_id', '=', order.purchase_id.id)])
                    for pick in picking:
                        if pick.kg_invoice_id.id == False:
                            invoice_status = False
                            break
                    if invoice_status == True:
                        order.purchase_id.invoice_status = 'invoiced'
                if not order.sale_id and  not order.purchase_id:
                    values = {}
                    journal_lines = []
                    for order in self:
                        date = self._context.get('date') or fields.Date.today()
                        company = self.env['res.company'].browse(self._context.get('company_id')) or self.env.company
                        inv_obj = self.env['account.move']
                        values = {}
                        lines = []
                        line = []

                        for data in order.move_ids_without_package:
                            vals = {}
                            if not data.product_id.categ_id.property_stock_account_input_categ_id:
                                raise UserError('Add Account in Product Category!')

                            vals = {
                                'product_id': data.product_id.id,
                                'name': data.product_id.name,
                                'account_id': order.transaction_type_id.journal_id.default_account_id.id,
                                'tax_ids': data.tax_id.ids,
                                'product_uom_id': data.product_uom,
                                'quantity': data.quantity_done,
                                'price_unit': data.price_unit_store if data.edit_price_unit == 0 else data.edit_price_unit,
                            }
                            lines.append((0, 0, vals))
                        values = {
                            'move_type': 'out_refund',
                            'partner_id': order.partner_id.id,
                            'currency_id': order.company_id.currency_id.id,
                            'invoice_date': date.today(),
                            'manual_currency_rate_active': True,
                            'manual_currency_rate': order.currency_rate,
                            'transaction_type_id':order.transaction_type_id.id,
                            'date': date.today(),
                            'invoice_line_ids': lines,
                        }

                        result = self.env['account.move'].create(values)
                        order.kg_invoice_id = result.id
        return result

    def update_accrual_value(self):
        for order in self:
            if order.accrual_rate != 0:
                line = []
                for data in order.move_ids_without_package.filtered(lambda l: l.quantity_done > 0):
                    qty_done = data.quantity_done if data.quantity_done > 0 else data.product_uom_qty
                    ac_amount = data.accrual_amount if data.edit_price_unit == 0 else data.picking_id.accrual_rate
                    # accrual_tot_amount = ac_amount * qty_done * order.currency_rate
                    accrual_tot_amount = data.accrual_amount * qty_done
                    accrual_rate_amount = data.accrual_rate * qty_done
                    if accrual_tot_amount != 0:
                        old_acc_val = data.valuation_layer_id.value
                        data.valuation_layer_id.value = accrual_tot_amount
                        l1 = {
                            'account_id': order.company_id.accrual_liability_account.id,
                            'partner_id': order.partner_id.id,
                            'name': 'Accrual Entry'+"-"+order.name,
                            'amount_currency':-accrual_rate_amount,
                            'currency_id':order.currency_id.id,
                            'debit': 0,
                            'credit': accrual_tot_amount
                        }
                        l2 = {
                            'account_id': order.product_id.categ_id.property_stock_valuation_account_id.id,
                            'partner_id': order.partner_id.id,
                            'name': 'Accrual Entry'+"-"+order.name,
                            'amount_currency':accrual_rate_amount,
                            'currency_id':order.currency_id.id,
                            'debit': accrual_tot_amount,
                            'credit': 0,
                        }
                        line.append((0, 0, l1))
                        line.append((0, 0, l2))
                    valuation_ids = self.env['stock.valuation.layer'].search([('product_id', '=', data.product_id.id)])
                    curr_qty = sum(valuation_ids.mapped('quantity'))
                    curr_value = sum(valuation_ids.mapped('value'))
                    if curr_qty > 0 and curr_value > 0:
                        price_unit = curr_value / curr_qty
                        data.product_id.with_company(data.company_id.id).sudo().write({'standard_price': price_unit})
                        self.env['stock.valuation.layer'].search([('product_id', '=', data.product_id.id)], limit=1,
                                                                 order='create_date desc').sudo().unlink()
                if order.accrual_invoice_id:
                    if order.accrual_invoice_id.state == 'posted':
                        order.accrual_invoice_id.button_draft()
                    self.env['account.move.line'].search([('move_id', '=', order.accrual_invoice_id.id)]).unlink()
                    order.accrual_invoice_id.line_ids = line
                    order.accrual_invoice_id.action_post()

    def create_accrual_entry_return(self):
        for order in self:
            if order.accrual_rate != 0:
                po_order = self.env['purchase.order'].search([('name', '=', order.order_name)], limit=1)

                line = []
                l1 = l2 = v = {}
                svl_vals_list = []
                for data in order.move_ids_without_package.filtered(lambda l: l.quantity_done > 0):
                    usd = self.env['res.currency'].search([('name', '=', 'USD')])
                    aed = self.env['res.currency'].search([('name', '=', 'AED')])
                    company_decimal = order.company_id.currency_id.decimal_places
                    qty_done = data.quantity_done if data.quantity_done > 0 else data.product_uom_qty
                    ac_amount = data.accrual_amount if data.edit_price_unit == 0 else data.picking_id.accrual_rate
                    # accrual_tot_amount = ac_amount * qty_done * order.currency_rate
                    accrual_tot_amount = data.accrual_amount * qty_done
                    accrual_rate_amount = data.accrual_rate * qty_done
                    if accrual_tot_amount != 0:
                        svl_vals = data.product_id._prepare_in_svl_vals(0, 0)
                        svl_vals.update(data._prepare_common_svl_vals())
                        svl_vals['value'] = accrual_tot_amount
                        svl_vals['description'] = 'Accrual of %s' % data.picking_id.name or data.name
                        svl_vals_list.append(svl_vals)
                        l1 = {
                            'account_id': order.product_id.categ_id.property_stock_account_input_categ_id.id,
                            'partner_id': order.partner_id.id,
                            'name': 'Accrual Entry'+"-"+order.name,
                            'amount_currency':accrual_rate_amount,
                            'currency_id':order.currency_id.id,
                            'debit': accrual_tot_amount,
                            'credit': 0
                        }
                        l2 = {
                            'account_id': order.product_id.categ_id.property_stock_valuation_account_id.id,
                            'partner_id': order.partner_id.id,
                            'name': 'Accrual Entry'+"-"+order.name,
                            'amount_currency':-accrual_rate_amount,
                            'currency_id':order.currency_id.id,
                            'debit': 0,
                            'credit': accrual_tot_amount,
                        }
                        line.append((0, 0, l1))
                        line.append((0, 0, l2))
                valuation_layer = self.env['stock.valuation.layer'].sudo().create(svl_vals_list)
                for rec in valuation_layer:
                    rec.stock_move_id.sudo().write({'valuation_layer_id' : rec.id})
                acc_journal = self.env['account.journal'].search(
                    [('name', '=', 'Miscellaneous Operations'), ('type', '=', 'general'),('company_id', '=', self.env.company.id)])
                v = {
                    'move_type': 'entry',
                    'invoice_origin': order.name,
                    'accrual_journal': True,
                    'partner_id': order.partner_id.id,
                    'currency_id': order.company_currency.id,
                    'date': date.today(),
                    'journal_id': acc_journal.id,
                    'po_id': po_order.id,
                    'sale_id': order.sale_id.id,
                    'line_ids': line,

                }
                res = self.env['account.move'].create(v)
                res.action_post()
                valuation_layer.account_move_id = res.id
                order.accrual_invoice_id = res.id

    def create_accrual_entry(self):
        for order in self:
            if order.accrual_rate != 0:
                po_order = self.env['purchase.order'].search([('name', '=', order.order_name)], limit=1)
                line = []
                l1 = l2 = v = {}
                svl_vals_list = []
                sum = 0
                for data in order.move_ids_without_package.filtered(lambda l: l.quantity_done > 0):
                    usd = self.env['res.currency'].search([('name', '=', 'USD')])
                    aed = self.env['res.currency'].search([('name', '=', 'AED')])
                    company_decimal = order.company_id.currency_id.decimal_places
                    qty_done = data.quantity_done if data.quantity_done > 0 else data.product_uom_qty
                    ac_amount = data.accrual_amount if data.edit_price_unit == 0 else data.picking_id.accrual_rate
                    # accrual_tot_amount = ac_amount * qty_done * order.currency_rate
                    accrual_tot_amount = data.accrual_amount * qty_done
                    accrual_rate_amount = data.accrual_rate * qty_done
                    sum+=accrual_tot_amount
                    if accrual_tot_amount != 0:
                        svl_vals = data.product_id._prepare_in_svl_vals(0, 0)
                        svl_vals.update(data._prepare_common_svl_vals())
                        svl_vals['value'] = accrual_tot_amount
                        svl_vals['description'] = 'Accrual of %s' % data.picking_id.name or data.name
                        svl_vals_list.append(svl_vals)
                        l1 = {
                            'account_id': order.product_id.categ_id.property_stock_account_input_categ_id.id,
                            'partner_id': order.partner_id.id,
                            'name': 'Accrual Entry'+"-"+order.name,
                            'amount_currency':-accrual_rate_amount,
                            'currency_id':order.currency_id.id,
                            'debit': 0,
                            'credit': accrual_tot_amount
                        }
                        l2 = {
                            'account_id': order.product_id.categ_id.property_stock_valuation_account_id.id,
                            'partner_id': order.partner_id.id,
                            'name': 'Accrual Entry'+"-"+order.name,
                            'amount_currency':accrual_rate_amount,
                            'currency_id': order.currency_id.id,
                            'debit': accrual_tot_amount,
                            'credit': 0,
                        }
                        line.append((0, 0, l1))
                        line.append((0, 0, l2))
                valuation_layer = self.env['stock.valuation.layer'].sudo().create(svl_vals_list)
                for rec in valuation_layer:
                    rec.stock_move_id.sudo().write({'valuation_layer_id' : rec.id})
                acc_journal = self.env['account.journal'].search(
                    [('name', '=', 'Miscellaneous Operations'), ('type', '=', 'general'),('company_id', '=', self.env.company.id)])
                v = {
                    'move_type': 'entry',
                    'invoice_origin': order.name,
                    'accrual_journal': True,
                    'partner_id': order.partner_id.id,
                    'currency_id': order.company_currency.id,
                    'date': date.today(),
                    'journal_id': acc_journal.id,
                    'po_id': po_order.id,
                    'sale_id': order.sale_id.id,
                    'line_ids': line,

                }
                res = self.env['account.move'].create(v)
                valuation_layer.account_move_id = res.id
                res.action_post()
                order.accrual_invoice_id = res.id

    @api.onchange('heat_number_id')
    def onchange_heat_number_id(self):
        if self.heat_number_id:
            for move in self.move_ids_without_package:
                move.heat_number_id = self.boe_id.id
        return

    def unreserve_stock_reservation(self):
        reserved_pickings_from_stock_reservation = self.search(
            [('reservation_id', '!=', False), ('state', '=', 'assigned')])
        if reserved_pickings_from_stock_reservation:
            for rec in reserved_pickings_from_stock_reservation:
                validity_date = rec.reservation_id.validity_date
                current_date = date.today()
                if current_date > validity_date:
                    rec.do_unreserve()

    def button_validate(self):
        if self.reservation_id:
            raise UserError('Only For reservation.Not Allowed to validate!')
        res = super(StockPicking, self).button_validate()

        for move_line in self.move_lines:
            if move_line.picking_id.picking_type_id.code == 'incoming':
                if move_line.boe_id:
                    sboe = self.env['stock.bill.of.entry'].search([('product_id','=',move_line.product_id.id),
                                                                   ('partner_id','=',move_line.picking_id.partner_id.id),
                                                                   ('warehouse_id','=',self.warehouse_id.id),
                                                                   ('boe_id','=',move_line.boe_id.id)])

                    if sboe:
                        add_qty = sum(li.qty_done for li in sboe.all_stock if
                                      li.location_dest_id.usage == 'internal' and li.state == 'done')

                        sboe.write(
                            {'quantity': (add_qty + move_line.quantity_done)})
                        sboe.compute_qty()
                        move_line.write({'stock_boe_id': sboe.id})
                    else:
                        stock_boe = self.env['stock.bill.of.entry'].create(
                            {'product_id': move_line.product_id.id, 'warehouse_id': self.warehouse_id.id,
                             'boe_id': move_line.boe_id.id, 'quantity': move_line.quantity_done,
                             'cost': move_line.price_total,'partner_id':move_line.picking_id.partner_id.id})

                        if stock_boe:
                            stock_boe.compute_qty()
                            move_line.write({'stock_boe_id': stock_boe.id})
            if move_line.picking_id.picking_type_id.code == 'outgoing':
                if move_line.stock_boe_id:
                    qty = move_line.stock_boe_id.quantity - move_line.product_uom_qty
                    move_line.stock_boe_id.write({'quantity': qty})

        defaults = self.default_get(['name', 'picking_type_id'])
        picking_type = self.env['stock.picking.type'].browse(self.picking_type_id.id or defaults.get('picking_type_id'))
        if self.name == 'New' and defaults.get('name', 'New') == 'New' and self.picking_type_id or defaults.get('picking_type_id'):
            if picking_type.sequence_id:
                self.name = picking_type.sequence_id.next_by_id()
        if self.picking_type_id.code == 'outgoing' and self.return_picking:
            self.create_accrual_entry_return()
        if not self.accrual_invoice_id:
            self.create_accrual_entry()
        return res

class DocAttachmentCl(models.Model):
    _inherit = 'ir.attachment'

    mtc_attach_rel = fields.Many2many('sale.orde', 'mtc_attach_id', 'attach_id99', 'doc_id88',string="MTC Attachment", invisible=1)


class TechnicianNotes(models.Model):
    _name = 'notes.remarks'

    note = fields.Char('Notes and Remarks')
    stock_id = fields.Many2one('stock.picking')


class HeatNumber(models.Model):
    _name = 'heat.number'
    name = fields.Char('Heat Number')


class StockImmediateTransfer(models.TransientModel):
    _inherit = 'stock.immediate.transfer'
    _description = 'Immediate Transfer'

    def process(self):
        pick_to_backorder = self.env['stock.picking']
        pick_to_do = self.env['stock.picking']
        for picking in self.pick_ids:
            if picking.state == 'draft':
                picking.action_confirm()
                if picking.state != 'assigned':
                    picking.action_assign()
                    if picking.state != 'assigned':
                        raise UserError(
                            _("Could not reserve all requested products. Please use the \'Mark as Todo\' button to handle the reservation manually."))
            for move in picking.move_lines.filtered(lambda m: m.state not in ['done', 'cancel']):
                for move_line in move.move_line_ids:
                    move_line.qty_done = move_line.product_uom_qty
                    if move_line.picking_id.picking_type_id.code == 'incoming':
                        move_line.move_id.stock_boe_id.write({'quantity': move_line.product_uom_qty})

            if picking._check_backorder():
                pick_to_backorder |= picking
                continue
            pick_to_do |= picking
        # Process every picking that do not require a backorder, then return a single backorder wizard for every other ones.
        if pick_to_do:
            pick_to_do._action_done()
        if pick_to_backorder:
            return pick_to_backorder._action_generate_backorder_wizard()
        return False


class StockLocation(models.Model):
    _inherit = 'stock.location'

    reserved_location = fields.Boolean('Is a Reserved Location?')


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _get_price_unit(self):
        """ Returns the unit price for the move"""
        self.ensure_one()
        if self.purchase_line_id and self.product_id.id == self.purchase_line_id.product_id.id:
            line = self.purchase_line_id
            price_unit = self.price_unit
            if line.taxes_id:
                price_unit = line.taxes_id.with_context(round=False).compute_all(price_unit, currency=line.order_id.currency_id,
                                                                        quantity=1.0)['total_void']
            if line.product_uom.id != line.product_id.uom_id.id:
                price_unit *= line.product_uom.factor / line.product_id.uom_id.factor
            return price_unit
        return super(StockMove, self)._get_price_unit()

    # @api.depends('price_unit', 'picking_id.accrual_rate', 'picking_id.accrual_type', 'price_unit_store','quantity_done')
    # def _accrual_amount(self):
    #     for line in self:
    #         total_done_qty = sum(move.quantity_done for move in line.picking_id.move_ids_without_package.filtered(lambda l: l.quantity_done > 0))
    #         total_demand = sum(line.picking_id.move_ids_without_package.mapped('product_uom_qty'))
    #         accrual_rate = line.picking_id.accrual_rate /100 if line.picking_id.accrual_type == 'percent' else line.picking_id.accrual_rate
    #         if total_done_qty > 0:
    #             accrual_rate = accrual_rate/total_done_qty
    #         elif total_demand > 0 and total_done_qty == 0:
    #             accrual_rate = accrual_rate / total_demand
    #
    #         line.accrual_rate = accrual_rate
    #
    #         line.accrual_amount = line.accrual_rate * line.picking_id.currency_rate


    # Raju told Varsha to change the accrual rate calculation - 11/10/2024
    @api.depends('price_unit', 'picking_id.accrual_rate', 'picking_id.accrual_type', 'price_unit_store',
                 'quantity_done')
    def _accrual_amount(self):
        for line in self:
            # total_done_qty = sum(move.quantity_done for move in
            #                      line.picking_id.move_ids_without_package.filtered(lambda l: l.quantity_done > 0))
            # total_demand = sum(line.picking_id.move_ids_without_package.mapped('product_uom_qty'))
            accrual_rate = line.picking_id.accrual_rate / 100 if line.picking_id.accrual_type == 'percent' else line.picking_id.accrual_rate
            # if total_done_qty > 0:
            #     accrual_rate = accrual_rate / total_done_qty
            # elif total_demand > 0 and total_done_qty == 0:
            #     accrual_rate = accrual_rate / total_demand
            line.accrual_rate = accrual_rate
            if line.picking_id.amount_total:
                line.accrual_rate = (accrual_rate/line.picking_id.amount_total) * 100
            line.accrual_amount = line.accrual_rate * line.picking_id.currency_rate

    valuation_layer_id = fields.Many2one('stock.valuation.layer', 'Valuation Layer')
    mtc_attach_id = fields.Many2many('ir.attachment', 'mtc_attach_rel', 'doc_id88', 'attach_id99', string="Attachment",required=True,copy=False)
    mtc = fields.Char(copy=False)
    discount = fields.Float(string='Discount (%)', digits='Discount', default=0.0)
    price_unit_aed = fields.Float('Unit Price(Company Currency)', compute='_supply_rate',store=True)
    price_unit_store_aed = fields.Float('Unit Price Store(Company Currency)', compute='_supply_rate',store=True)

    price_subtotal_comp = fields.Float('Price Subtotal(Company Currency)', compute='_compute_addt_fields')
    edit_price_unit = fields.Monetary('Edit Unit Price', default=0.0)
    price_unit = fields.Float('Unit Price', compute='_supply_rate', digits='Discount', required=True, default=0.0)
    price_unit_dummy = fields.Monetary('Unit Price', compute='comp_price_unit_dummy', digits='Product Price',default=0.0)
    price_unit_store = fields.Monetary('Orginal Unit Price', digits='Product Price', default=0.0)
    price_subtotal_orginal = fields.Monetary('Subtotal (orginal)', digits='Product Price', default=0.0,compute='_compute_addt_fields')
    po_accrual_unit_amount_store = fields.Monetary('Orginal Accrual Unit Price', digits='Product Price', default=0.0)
    accrual_amount = fields.Float('Accrual Price', compute='_accrual_amount', digits='Discount', store=True)
    price_subtotal = fields.Monetary(compute='_compute_amount', string='Subtotal', readonly=True, store=True)
    price_tax = fields.Monetary(compute='_compute_amount', string='Total Tax', readonly=True, store=True)
    price_total = fields.Monetary(compute='_compute_amount', string='Total', readonly=True, store=True)
    tax_id = fields.Many2many('account.tax', string='Taxes',domain=['|', ('active', '=', False), ('active', '=', True)])
    currency_id = fields.Many2one('res.currency', related='picking_id.currency_id')
    stock_boe_id = fields.Many2one('stock.bill.of.entry', 'BOE Stock')
    boe_id = fields.Many2one('bill.of.entry', 'BOE')
    heat_number_id = fields.Many2many('heat.number', string='Heat Number')
    heat_number_remarks = fields.Char(string='Remarks')
    cpo_sequence = fields.Char(string='Client PO Sequence')
    sequence_ref = fields.Integer('Sequence No.', compute="_sequence_ref", default=10)
    loc_id = fields.Many2one('stock.location', 'Location', )
    remarks = fields.Char('Remarks')
    attachments_count = fields.Integer('Attachments Count', compute='_compute_attachments_count')
    original_product_uom_qty = fields.Float('Original Demand', compute='_get_qties_inherit')
    remaining_product_uom_qty = fields.Float('Remaining Qty')
    accrual_rate = fields.Float('Accrual Rate',compute='_accrual_amount', copy=True)

    # @api.depends('picking_id.accrual_rate', 'price_unit_store','quantity_done','picking_id.accrual_type','product_uom_qty')
    # def _supply_rate(self):
    #     if self.picking_id.purchase_id:
    #         total_purchase_qty = sum(self.picking_id.purchase_id.order_line.mapped('product_qty'))
    #         total_done_qty = sum(move.quantity_done for move in
    #                                                self.picking_id.move_ids_without_package.filtered(
    #                                                    lambda l: l.quantity_done > 0))
    #         total_demand = sum(self.picking_id.move_ids_without_package.mapped('original_product_uom_qty'))
    #     for order in self.with_context(prefetch_fields=False):
    #         if order.edit_price_unit == 0:
    #             if order.picking_id.accrual_type == 'percent':
    #                 if order.quantity_done > 0:
    #                     price_unit = order.price_unit_store + (
    #                             (order.picking_id.accrual_rate * order.price_unit_store) / 100)
    #                 else:
    #                     price_unit = order.price_unit_store
    #                 order.update({
    #                     'price_unit': price_unit,
    #                 })
    #             else:
    #                 accrual_rate_per_line = order.picking_id.accrual_rate
    #
    #                 if order.picking_id.accrual_rate > 0:
    #                     price_unit_store_ttl = sum(move.price_unit_store * move.product_uom_qty for move in
    #                                                order.picking_id.move_ids_without_package.filtered(
    #                                                    lambda l: l.quantity_done > 0))
    #                 else:
    #                     price_unit_store_ttl = sum(move.price_unit_store * move.product_uom_qty for move in
    #                                            order.picking_id.move_ids_without_package)
    #                 if price_unit_store_ttl > 0:
    #                     accrual_rate_per_line = order.picking_id.accrual_rate * (
    #                             (order.price_unit_store * order.product_uom_qty) / price_unit_store_ttl)
    #                 price_unit = 0
    #                 if order.quantity_done > 0:
    #                     if order.picking_id.picking_type_id.code == 'outgoing' and order.picking_id.return_picking and order.picking_id.accrual_rate:
    #                         price_unit = order.price_unit_store + (order.picking_id.accrual_rate / total_demand)
    #                     else:
    #                         if order.picking_id.currency_rate != order.picking_id.po_accrual_rate:
    #                             price_unit = order.price_unit_store + (order.picking_id.accrual_rate / total_done_qty)
    #                         else:
    #                            price_unit = order.price_unit_store + (order.picking_id.accrual_rate / total_purchase_qty)
    #                 else:
    #                     price_unit = order.price_unit_store
    #                 if order:
    #                     order.update({
    #                         'price_unit': price_unit,
    #                     })
    #             order.price_unit_aed = order.price_unit * order.picking_id.currency_rate
    #             order.price_unit_store_aed = order.price_unit_store * order.picking_id.currency_rate
    #         elif order.edit_price_unit != 0:
    #             order.price_unit = order.edit_price_unit
    #             order.price_unit_aed = order.price_unit * order.picking_id.currency_rate
    #             order.price_unit_store_aed = order.price_unit_store * order.picking_id.currency_rate

    @api.depends('picking_id.accrual_rate', 'picking_id.currency_rate', 'price_unit_store','quantity_done','picking_id.accrual_type','product_uom_qty')
    def _supply_rate(self):
        if self.picking_id.purchase_id:
            # total_purchase_qty = sum(self.picking_id.purchase_id.order_line.mapped('product_qty'))
            # total_done_qty = sum(move.quantity_done for move in self.picking_id.move_ids_without_package.filtered(lambda l: l.quantity_done > 0))
            total_demand = sum(self.picking_id.move_ids_without_package.mapped('original_product_uom_qty'))
        for order in self:
            if order.picking_id.picking_type_id.code == 'outgoing' and order.picking_id.return_picking:
                # price_unit = order.price_unit_store + (order.picking_id.accrual_rate / total_demand)
                price_unit = order.edit_price_unit + (order.picking_id.accrual_rate / total_demand)
                order.update({'price_unit': price_unit})
            else:
                # price_unit_aed_with_accrual = (order.price_unit_store * order.picking_id.currency_rate) + (order.accrual_rate * order.picking_id.currency_rate)
                price_unit_aed_with_accrual = (order.edit_price_unit * order.picking_id.currency_rate) + (order.accrual_rate * order.picking_id.currency_rate)
                # price_unit_aed_wo_accrual = order.price_unit_store * order.picking_id.currency_rate
                price_unit_aed_wo_accrual = order.edit_price_unit * order.picking_id.currency_rate
                # price_unit = order.price_unit_store + order.accrual_rate
                price_unit = order.edit_price_unit + order.accrual_rate
                accrual_amount = order.accrual_rate * order.picking_id.currency_rate
                order.update({'price_unit': price_unit,'price_unit_aed':price_unit_aed_with_accrual,
                              'price_unit_store_aed':price_unit_aed_wo_accrual,'accrual_amount':accrual_amount})


    @api.depends('product_uom_qty', 'price_unit', 'picking_id.accrual_rate', 'tax_id', 'picking_id.currency_rate')
    def _compute_amount(self):
        for line in self:
            price = line.edit_price_unit
            taxes = line.tax_id.compute_all(price, line.picking_id.currency_id, line.quantity_done,
                                            product=line.product_id, partner=line.picking_id.partner_id)
            price_subtotal = taxes['total_excluded']
            price_total = taxes['total_included']
            if line.picking_id.currency_rate:
                price_subtotal = line.quantity_done * line.edit_price_unit
                price_total = line.quantity_done * line.edit_price_unit
            line.update({
                'price_tax': sum(t.get('amount', 0.0) for t in taxes.get('taxes', [])),
                'price_total': price_total,
                'price_subtotal': price_subtotal,
            })

    @api.depends('price_unit_store', 'price_unit_aed', 'product_uom_qty')
    def _compute_addt_fields(self):
        for rec in self:
            rec.price_subtotal_orginal = rec.price_unit_store * rec.product_uom_qty
            rec.price_subtotal_comp = rec.price_unit_aed * rec.product_uom_qty

    @api.depends('price_unit')
    def comp_price_unit_dummy(self):
        for rec in self:
            rec.price_unit_dummy = rec.price_unit

    @api.onchange('edit_price_unit')
    def onchange_edit_price_unit(self):
        self.price_unit_store = self.edit_price_unit if self.edit_price_unit != 0 else self.price_unit_store

    @api.depends('product_id')
    def _compute_attachments_count(self):
        for line in self:
            nbr_attach = self.env['documents.document'].search_count([
                '|',
                '&', ('res_model', '=', 'product.product'), ('res_id', '=', line.product_id.id),
                '&', ('res_model', '=', 'product.template'), ('res_id', '=', line.product_id.product_tmpl_id.id)])
            line.attachments_count = nbr_attach

    def action_see_attachments(self):
        domain = ['|',
                  '&', ('res_model', '=', 'product.product'), ('res_id', '=', self.product_id.id),
                  '&', ('res_model', '=', 'product.template'), ('res_id', '=', self.product_id.product_tmpl_id.id)]
        attachment_view = self.env.ref('documents.document_view_kanban')
        return {
            'name': _('Attachments'),
            # 'domain': domain,
            'res_model': 'documents.document',
            'type': 'ir.actions.act_window',
            'view_id': attachment_view.id,
            'views': [(attachment_view.id, 'kanban'), (False, 'form')],
            'view_mode': 'kanban,tree,form',
            'help': _('''<p class="o_view_nocontent_smiling_face">
                        Upload files
                    </p><p>
                        Use this feature to store any files, like drawings or specifications.
                    </p>'''),
            'limit': 80,
            'context': "{'default_res_model': 'product.product','default_res_id': %d, 'default_company_id': %d}" % (
                self.product_id.id, self.company_id.id)
        }

    @api.depends('picking_id.move_ids_without_package')
    def _sequence_ref(self):
        for line in self:
            try:
                line.sequence_ref = 10
                no = 0
                for l in line.picking_id.move_ids_without_package:
                    no += 1
                    l.sequence_ref = no
            except:
                pass


    def _get_qties_inherit(self):
        for each in self:
            each.original_product_uom_qty = 0.0
            if each.sale_line_id:
                move_count = self.env['stock.move'].search_count([('sale_line_id', '=', each.sale_line_id.id)])
                move_id = self.env['stock.move'].search([('sale_line_id', '=', each.sale_line_id.id)], order="id desc",limit=(move_count))
                move_id_qty_done = sum(each.quantity_done for each in move_id)
                each.original_product_uom_qty = each.sale_line_id.product_uom_qty
                if move_id_qty_done == 0:
                    move_id_qty_done = each.quantity_done
                each.remaining_product_uom_qty = abs(each.sale_line_id.product_uom_qty - move_id_qty_done)
            if each.purchase_line_id:
                move_count = self.env['stock.move'].search_count([('purchase_line_id', '=', each.purchase_line_id.id)])
                move_id = self.env['stock.move'].search([('purchase_line_id', '=', each.purchase_line_id.id)],order="id desc", limit=(move_count))
                move_id_qty_done = sum(each.quantity_done for each in move_id)
                each.original_product_uom_qty = each.purchase_line_id.product_qty
                if move_id_qty_done == 0:
                    move_id_qty_done = each.quantity_done
                each.remaining_product_uom_qty = abs(each.purchase_line_id.product_qty - move_id_qty_done)

    @api.depends('state', 'picking_id', 'product_id')
    def _compute_is_quantity_done_editable(self):
        for move in self:
            if not move.picking_id.immediate_transfer and move.picking_id.state == 'draft':
                move.is_quantity_done_editable = False
            elif move.picking_id.is_locked and move.state in ('done', 'cancel'):
                move.is_quantity_done_editable = False
            else:
                move.is_quantity_done_editable = True



    # def _prepare_move_line_vals(self, quantity=None, reserved_quant=None):
    #     self.ensure_one()
    #     if self.sale_line_id:
    #         self.write({'stock_boe_id': self.sale_line_id.stock_boe_id.id, 'boe_id': self.sale_line_id.stock_boe_id.boe_id.id})
    #     location_dest_id = self.location_dest_id._get_putaway_strategy(self.product_id).id or self.location_dest_id.id
    #     vals = {
    #         'move_id': self.id,
    #         'product_id': self.product_id.id,
    #         'product_uom_id': self.product_uom.id,
    #         'location_id': self.location_id.id,
    #         'location_dest_id': location_dest_id,
    #         'picking_id': self.picking_id.id,
    #         'stock_boe_id': self.stock_boe_id.id if self.stock_boe_id.id else self.sale_line_id.stock_boe_id.id if self.sale_line_id else False,
    #         'boe_id': self.stock_boe_id.boe_id.id if self.stock_boe_id.boe_id.id else self.sale_line_id.stock_boe_id.boe_id.id if self.sale_line_id else False
    #     }
    #     if quantity:
    #         uom_quantity = self.product_id.uom_id._compute_quantity(quantity, self.product_uom,rounding_method='HALF-UP')
    #         uom_quantity_back_to_product_uom = self.product_uom._compute_quantity(uom_quantity, self.product_id.uom_id,rounding_method='HALF-UP')
    #         rounding = self.env['decimal.precision'].precision_get('Product Unit of Measure')
    #         if float_compare(quantity, uom_quantity_back_to_product_uom, precision_digits=rounding) == 0:
    #             vals = dict(vals, product_uom_qty=uom_quantity)
    #         else:
    #             vals = dict(vals, product_uom_qty=quantity, product_uom_id=self.product_id.uom_id.id)
    #     if reserved_quant:
    #         vals = dict(
    #             vals,
    #             location_id=reserved_quant.location_id.id,
    #             lot_id=reserved_quant.lot_id.id or False,
    #             package_id=reserved_quant.package_id.id or False,
    #             owner_id=reserved_quant.owner_id.id or False,
    #         )
    #     return vals

    def _create_in_svl(self, forced_quantity=None):
        """Create a `stock.valuation.layer` from `self`.

        :param forced_quantity: under some circunstances, the quantity to value is different than
            the initial demand of the move (Default value = None)
        """
        svl_vals_list = []
        for move in self:
            move = move.with_context(force_company=move.company_id.id)
            valued_move_lines = move._get_in_move_lines()
            valued_quantity = 0
            for valued_move_line in valued_move_lines:
                valued_quantity += valued_move_line.product_uom_id._compute_quantity(valued_move_line.qty_done,
                                                                                     move.product_id.uom_id)
            unit_cost = abs(move._get_price_unit())  # May be negative (i.e. decrease an out move).

            if move.product_id.cost_method == 'standard':
                unit_cost = move.product_id.standard_price
            unit_cost = move.price_unit_store_aed
            svl_vals = move.product_id._prepare_in_svl_vals(forced_quantity or valued_quantity, unit_cost)
            svl_vals.update(move._prepare_common_svl_vals())
            if forced_quantity:
                svl_vals[
                    'description'] = 'Correction of %s (modification of past move)' % move.picking_id.name or move.name
            svl_vals_list.append(svl_vals)
        return self.env['stock.valuation.layer'].sudo().create(svl_vals_list)


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    stock_boe_id = fields.Many2one('stock.bill.of.entry', 'BOE Stock',related='move_id.stock_boe_id')
    boe_id = fields.Many2one('bill.of.entry', 'BOE',related='move_id.boe_id')


class StockReturnPicking(models.TransientModel):
    _inherit = 'stock.return.picking'

    def _prepare_move_default_values(self, return_line, new_picking):
        vals = {
            'product_id': return_line.product_id.id,
            'product_uom_qty': return_line.quantity,
            'product_uom': return_line.product_id.uom_id.id,
            'picking_id': new_picking.id,
            'state': 'draft',
            'date': fields.Datetime.now(),
            'location_id': return_line.move_id.location_dest_id.id,
            'location_dest_id': self.location_id.id or return_line.move_id.location_id.id,
            'picking_type_id': new_picking.picking_type_id.id,
            'warehouse_id': self.picking_id.picking_type_id.warehouse_id.id,
            'origin_returned_move_id': return_line.move_id.id,
            'procure_method': 'make_to_stock',
            'boe_id':return_line.move_id.boe_id.id,
            'price_unit_store':return_line.move_id.price_unit_store,
            'price_unit_store_aed':return_line.move_id.price_unit_store_aed,
            'price_unit_aed':return_line.move_id.price_unit_aed,
            'accrual_rate':return_line.move_id.accrual_rate,
            'discount':return_line.move_id.discount,
            'tax_id':return_line.move_id.tax_id.ids,
            'accrual_amount':return_line.move_id.accrual_amount,
            'cpo_sequence':return_line.move_id.cpo_sequence,
            'sequence_ref':return_line.move_id.sequence_ref,
        }
        return vals


    def _create_returns(self):
        # TODO sle: the unreserve of the next moves could be less brutal
        for return_move in self.product_return_moves.mapped('move_id'):
            return_move.move_dest_ids.filtered(lambda m: m.state not in ('done', 'cancel'))._do_unreserve()

        # create new picking for returned products
        picking_type_id = self.picking_id.picking_type_id.return_picking_type_id.id or self.picking_id.picking_type_id.id
        new_picking = self.picking_id.copy({
            'move_lines': [],
            'picking_type_id': picking_type_id,
            'state': 'draft',
            'origin': _("Return of %s", self.picking_id.name),
            'location_id': self.picking_id.location_dest_id.id,
            'location_dest_id': self.location_id.id,
            'boe_id': self.picking_id.boe_id.id,
            'currency_rate': self.picking_id.currency_rate,
            'client_po_id': self.picking_id.client_po_id.id,
            'narration': self.picking_id.narration,
            'journal_id': self.picking_id.journal_id.id,
            'transaction_number': self.picking_id.transaction_number,
            'shipping_terms_id': self.picking_id.shipping_terms_id.id,
            'local_po': self.picking_id.local_po,
            'payment_term_id': self.picking_id.payment_term_id.id,
            'transport_charges': self.picking_id.transport_charges,
            'galv_test_charges': self.picking_id.galv_test_charges,
            'purchase_id': self.picking_id.purchase_id.id,
            'sale_id': self.picking_id.sale_id.id,
        })
        new_picking.message_post_with_view('mail.message_origin_link',
            values={'self': new_picking, 'origin': self.picking_id},
            subtype_id=self.env.ref('mail.mt_note').id)
        returned_lines = 0
        for return_line in self.product_return_moves:
            if not return_line.move_id:
                raise UserError(_("You have manually created product lines, please delete them to proceed."))
            # TODO sle: float_is_zero?
            if return_line.quantity:
                returned_lines += 1
                vals = self._prepare_move_default_values(return_line, new_picking)
                r = return_line.move_id.copy(vals)
                vals = {}

                # +--------------------------------------------------------------------------------------------------------+
                # |       picking_pick     <--Move Orig--    picking_pack     --Move Dest-->   picking_ship
                # |              | returned_move_ids              ↑                                  | returned_move_ids
                # |              ↓                                | return_line.move_id              ↓
                # |       return pick(Add as dest)          return toLink                    return ship(Add as orig)
                # +--------------------------------------------------------------------------------------------------------+
                move_orig_to_link = return_line.move_id.move_dest_ids.mapped('returned_move_ids')
                # link to original move
                move_orig_to_link |= return_line.move_id
                # link to siblings of original move, if any
                move_orig_to_link |= return_line.move_id\
                    .mapped('move_dest_ids').filtered(lambda m: m.state not in ('cancel'))\
                    .mapped('move_orig_ids').filtered(lambda m: m.state not in ('cancel'))
                move_dest_to_link = return_line.move_id.move_orig_ids.mapped('returned_move_ids')
                # link to children of originally returned moves, if any. Note that the use of
                # 'return_line.move_id.move_orig_ids.returned_move_ids.move_orig_ids.move_dest_ids'
                # instead of 'return_line.move_id.move_orig_ids.move_dest_ids' prevents linking a
                # return directly to the destination moves of its parents. However, the return of
                # the return will be linked to the destination moves.
                move_dest_to_link |= return_line.move_id.move_orig_ids.mapped('returned_move_ids')\
                    .mapped('move_orig_ids').filtered(lambda m: m.state not in ('cancel'))\
                    .mapped('move_dest_ids').filtered(lambda m: m.state not in ('cancel'))
                vals['move_orig_ids'] = [(4, m.id) for m in move_orig_to_link]
                vals['move_dest_ids'] = [(4, m.id) for m in move_dest_to_link]
                r.write(vals)
        if not returned_lines:
            raise UserError(_("Please specify at least one non-zero quantity."))

        new_picking.action_confirm()
        new_picking.action_assign()
        return new_picking.id, picking_type_id

    def create_returns(self):
        new_picking = super(StockReturnPicking, self).create_returns()
        new_return = new_picking.get('res_id')
        new_return_obj = self.env['stock.picking'].browse([new_return])
        if not new_return_obj.accrual_invoice_id:
            new_return_obj.accrual_type = self.picking_id.accrual_type
            new_return_obj.accrual_rate = self.picking_id.accrual_rate
        new_return_obj.return_picking = True
        ctx = dict(self.env.context)
        return {
            'name': _('Returned Picking'),
            'view_mode': 'form,tree,calendar',
            'res_model': 'stock.picking',
            'res_id': new_return_obj.id,
            'type': 'ir.actions.act_window',
            'context': ctx,
        }



class StockQuant(models.Model):
    _inherit = 'stock.quant'

    stock_boe_id = fields.Many2one('stock.bill.of.entry', 'BOE Stock')
    boe_id = fields.Many2one('bill.of.entry', 'BOE')

    @api.model
    def _get_inventory_fields_create(self):
        """ Returns a list of fields user can edit when he want to create a quant in `inventory_mode`.
        """
        return ['product_id', 'location_id', 'lot_id', 'package_id', 'owner_id', 'inventory_quantity', 'boe_id','stock_boe_id']

    @api.model
    def _get_inventory_fields_write(self):
        """ Returns a list of fields user can edit when he want to edit a quant in `inventory_mode`.        """
        return ['inventory_quantity', 'value']

    @api.model
    def create(self, vals):
        res = super(StockQuant, self).create(vals)
        if vals.get('boe_id') and res.inventory_quantity != 0:
            stock_boe = self.env['stock.bill.of.entry'].create(
                {'product_id': res.product_id.id,'boe_id': res.boe_id.id, 'quantity': res.inventory_quantity, 'cost': res.value})
            if stock_boe:
                stock_boe.compute_qty()
                res.write({'stock_boe_id': stock_boe.id})
        return res

    def write(self, vals):
        res = super(StockQuant, self).write(vals)
        if vals.get('boe_id') and res.inventory_quantity != 0:
            if len(res.stock_boe_id) == 0:
                stock_boe = self.env['stock.bill.of.entry'].create(
                    {'product_id': res.product_id.id,'boe_id': res.boe_id.id, 'quantity': res.inventory_quantity, 'cost': res.value})
                if stock_boe:
                    stock_boe.compute_qty()
                    res.write({'stock_boe_id': stock_boe.id})
            else:
                res.stock_boe_id.write({'quantity': res.inventory_quantity})
        return res


class StockBackorderConfirmation(models.TransientModel):
    _inherit = 'stock.backorder.confirmation'

    def process_cancel_backorder(self):
        new_picking = super(StockBackorderConfirmation, self).process_cancel_backorder()
        pickings_to_validate = self.env.context.get('button_validate_picking_ids')
        if pickings_to_validate:
            picking_id = self.env['stock.picking'].search([('id', '=', pickings_to_validate[0])])
            for each in picking_id.sale_id.order_line:
                move_ids = self.env['stock.move.line'].search(
                    [('picking_id', '=', picking_id.id), ('product_id', '=', each.product_id.id)])
                each.cancelled_qty = sum(move.qty_done for move in move_ids)
            for each in picking_id.purchase_id.order_line:
                move_ids = self.env['stock.move.line'].search(
                    [('picking_id', '=', picking_id.id), ('product_id', '=', each.product_id.id)])
                each.cancelled_qty = each.product_qty - (each.qty_received)
        return new_picking

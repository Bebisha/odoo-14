from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError


class AccountInvoice(models.Model):
    _inherit='account.move'

    def up_line(self):
        invoice = self.env['account.move'].search([('move_type', '=', 'out_invoice')])
        for inv in invoice:
            for line in inv.invoice_line_ids:
                unique_variants = line.product_id.product_tmpl_id.filtered(
                    lambda template: len(template.product_variant_ids) == 1)
                for template in unique_variants:
                    template.standard_price = template.product_variant_ids.standard_price
                for template in (line.product_id.product_tmpl_id - unique_variants):
                    template.standard_price = 0.0
                line.cost_price_product = template.standard_price

    def _check_balanced(self):
        ''' Assert the move is fully balanced debit = credit.
        An error is raised if it's not the case.
        '''
        moves = self.filtered(lambda move: move.line_ids)
        if not moves:
            return

        if self.ids:
            # /!\ As this method is called in create / write, we can't make the assumption the computed stored fields
            # are already done. Then, this query MUST NOT depend of computed stored fields (e.g. balance).
            # It happens as the ORM makes the create with the 'no_recompute' statement.
            self.env['account.move.line'].flush(self.env['account.move.line']._fields)
            self.env['account.move'].flush(['journal_id'])
            self._cr.execute('''
                SELECT line.move_id, ROUND(SUM(line.debit - line.credit), currency.decimal_places)
                FROM account_move_line line
                JOIN account_move move ON move.id = line.move_id
                JOIN account_journal journal ON journal.id = move.journal_id
                JOIN res_company company ON company.id = journal.company_id
                JOIN res_currency currency ON currency.id = company.currency_id
                WHERE line.move_id IN %s
                GROUP BY line.move_id, currency.decimal_places
                HAVING ROUND(SUM(line.debit - line.credit), currency.decimal_places) != 0.0;
            ''', [tuple(self.ids)])

            query_res = self._cr.fetchall()
            # if query_res:
            #     ids = [res[0] for res in query_res]
            #     sums = [res[1] for res in query_res]
            #     raise UserError(_("Cannot create unbalanced journal entry. Ids: %s\nDifferences debit - credit: %s") % (ids, sums))

    def compute_other_charge_set(self):
        for move in self:
            if move.other_charge_ids:
                move.other_charge_set = True
            else:
                move.other_charge_set = False

    @api.depends('other_charge_ids.amount')
    def compute_other_charges(self):
        for move in self:
            if move.other_charge_ids:

                move.amount_other_charges = sum(line.amount for line in move.other_charge_ids.filtered(lambda l: not l.other_charge_id.discount))
            else:
                move.amount_other_charges = 0

    other_charge_ids = fields.One2many('sale.other.charges', 'invoice_id',copy=True)
    vat = fields.Char(string='TRN',related='partner_id.vat')
    amount_other_charges = fields.Monetary('Other Charges', compute='compute_other_charges')
    invoice_line_ids = fields.One2many('account.move.line', 'move_id', string='Invoice lines',
        copy=False, readonly=True,
        domain=[('exclude_from_invoice_tab', '=', False),('is_other_charge', '=', False)],
        states={'draft': [('readonly', False)]})
    currency_rate = fields.Float('Currency Rate')
    order_name = fields.Char('PO Number', related='purchase_id.name')
    due_date = fields.Date('Due Date',)
    # invoice_line_ids_ot = fields.One2many('account.move.line', 'move_id', string='Invoice lines',
    #     copy=False, readonly=True,related='move_id.invoice_line_ids',
    #     domain=[('exclude_from_invoice_tab', '=', False),('is_other_charge', '=', False)],
    #     states={'draft': [('readonly', False)]})

    other_charge_set = fields.Boolean(compute='compute_other_charge_set')
    usd_currency_rate = fields.Float('USD Currency Rate',default=lambda self: self.env.ref('base.USD').rate)
    usd_currency_id = fields.Many2one('res.currency','USD Currency',default=lambda self: self.env.ref('base.USD').id )
    accrual_journal = fields.Boolean(string='Accrual Journal')
    other_charge_type = fields.Text('Otger Cga Charge')

    sale_id = fields.Many2one('sale.order','Sale Order')
    po_id = fields.Many2one('purchase.order','Purchase Order')

    picking_auto_complete_id = fields.Many2one('stock.picking', store=False, readonly=True,
        states={'draft': [('readonly', False)]},
        string='Auto-complete',
        help="Auto-complete from a delivery order.")
    direct_billing = fields.Boolean(default=False)
    bill_reference = fields.Date()
    purchase_type = fields.Selection(related='po_id.purchase_type', string='Purchase Type',store=True)
    transaction_type_id = fields.Many2one('transaction.type', 'Transaction Type',store=True,tracking=True)
    shipping_terms_id = fields.Many2one('shipping.terms', 'Shipping Terms',tracking=True,store=True)
    transaction_number = fields.Char('Transaction Number',related='sale_id.transaction_number',store=True)
    local_po = fields.Char('LPO',related='sale_id.local_po',store=True)

    hidden_charges = fields.Float('Hidden Charges',related='sale_id.hidden_charges',store=True)
    transport_charges = fields.Float('Transport Charges',related='sale_id.transport_charges',store=True)
    galv_test_charges = fields.Float('Galv & Test Charges',related='sale_id.galv_test_charges',store=True)
    duty_on_charges = fields.Float('Duty On Charges')

    ship_to = fields.Char(string='Ship To')

    @api.onchange('transaction_type_id')
    def onchange_transaction_type(self):
        res = {}
        if self.transaction_type_id:
            if self._origin.transaction_type_id.export_check:
                if self.transaction_type_id.export_check == False:
                    raise ValidationError(_("Can not change export transaction to other type"))
            if self._origin.transaction_type_id.local_check:
                if self.transaction_type_id.local_check == False:
                    raise ValidationError(_("Can not change local transaction to other type"))
            if self.move_type in ['out_invoice','out_refund','out_receipt']:
                if self.transaction_type_id.type == 'purchase':
                    raise ValidationError(_("Can not select transaction type of purchase"))
                sale_tr = self.env['transaction.type'].search([('type','=','sale')]).ids
                res['domain'] = {'transaction_type_id': [('id', 'in', sale_tr)]}
                return res
            else :
                if self.transaction_type_id.type == 'sale':
                    raise ValidationError(_("Can not select transaction type of Sale"))
                pur_tr = self.env['transaction.type'].search([('type','=','purchase')]).ids
                res['domain'] = {'transaction_type_id': [('id', 'in', pur_tr)]}
                return res

    @api.onchange('other_charge_ids')
    def onchange_other_charge(self):
        self = self.with_context(override_currency_rate=self.manual_currency_rate)
        self.other_charge_type = 'aga'
        # other_charge = self.other_charge_ids
        # other_charges = {
        #     'sequence': False,
        #         'name': other_charge.other_charge_id.name,
        #     'product_id': other_charge.other_charge_id.product_id.id,
        #     'product_uom_id': other_charge.other_charge_id.uom.id,
        #     'quantity': 1,
        #     'discount': 0,
        #     'price_unit': other_charge.amount,
        #     'tax_ids': [(6, 0, [])],
        #     'analytic_account_id': self.analytic_account_id.id,
        #     'analytic_tag_ids': [(6, 0, [])],
        #     'sale_line_ids': False,
        #     'is_other_charge': True,
        #     'other_charge_line_id': other_charge.id
        # }
        # self.invoice_line_ids  = [(6,0,other_charges)]

        # invoice_vals['invoice_line_ids'].append((0, 0, other_charges))

    # @api.onchange('partner_id')
    # def _onchange_partner_id1(self):
    #     self.vat = self.partner_id.vat

    # @api.depends(
    #     'line_ids.debit',
    #     'line_ids.credit',
    #     'line_ids.currency_id',
    #     'line_ids.amount_currency',
    #     'line_ids.amount_residual',
    #     'line_ids.amount_residual_currency',
    #     'line_ids.payment_id.state')
    # def _compute_amount(self):
    #     invoice_ids = [move.id for move in self if move.id and move.is_invoice(include_receipts=True)]
    #     self.env['account.payment'].flush(['state'])
    #     if invoice_ids:
    #         self._cr.execute(
    #             '''
    #                 SELECT move.id
    #                 FROM account_move move
    #                 JOIN account_move_line line ON line.move_id = move.id
    #                 JOIN account_partial_reconcile part ON part.debit_move_id = line.id OR part.credit_move_id = line.id
    #                 JOIN account_move_line rec_line ON
    #                     (rec_line.id = part.credit_move_id AND line.id = part.debit_move_id)
    #                     OR
    #                     (rec_line.id = part.debit_move_id AND line.id = part.credit_move_id)
    #                 JOIN account_payment payment ON payment.id = rec_line.payment_id
    #                 JOIN account_journal journal ON journal.id = rec_line.journal_id
    #                 WHERE payment.state IN ('posted', 'sent')
    #                 AND journal.post_at = 'bank_rec'
    #                 AND move.id IN %s
    #             ''', [tuple(invoice_ids)]
    #         )
    #         in_payment_set = set(res[0] for res in self._cr.fetchall())
    #     else:
    #         in_payment_set = {}
    #
    #     for move in self:
    #         total_untaxed = 0.0
    #         total_untaxed_currency = 0.0
    #         total_tax = 0.0
    #         total_tax_currency = 0.0
    #         total_residual = 0.0
    #         total_residual_currency = 0.0
    #         total = 0.0
    #         total_currency = 0.0
    #         currencies = set()
    #
    #         for line in move.line_ids:
    #             if not line.is_other_charge:
    #                 if line.currency_id:
    #                     currencies.add(line.currency_id)
    #
    #                 if move.is_invoice(include_receipts=True):
    #                     # === Invoices ===
    #
    #                     if not line.exclude_from_invoice_tab:
    #                         # Untaxed amount.
    #                         total_untaxed += line.balance
    #                         total_untaxed_currency += line.amount_currency
    #                         total += line.balance
    #                         total_currency += line.amount_currency
    #                     elif line.tax_line_id:
    #                         # Tax amount.
    #                         total_tax += line.balance
    #                         total_tax_currency += line.amount_currency
    #                         total += line.balance
    #                         total_currency += line.amount_currency
    #                     elif line.account_id.user_type_id.type in ('receivable', 'payable'):
    #                         # Residual amount.
    #                         total_residual += line.amount_residual
    #                         total_residual_currency += line.amount_residual_currency
    #                 else:
    #                     # === Miscellaneous journal entry ===
    #                     if line.debit:
    #                         total += line.balance
    #                         total_currency += line.amount_currency
    #
    #         if move.type == 'entry' or move.is_outbound():
    #             sign = 1
    #         else:
    #             sign = -1
    #         move.amount_untaxed = sign * (total_untaxed_currency if len(currencies) == 1 else total_untaxed)
    #         move.amount_tax = sign * (total_tax_currency if len(currencies) == 1 else total_tax)
    #         amount_total = sign * (total_currency if len(currencies) == 1 else total)
    #         move.amount_residual = -sign * (total_residual_currency if len(currencies) == 1 else total_residual)
    #         move.amount_untaxed_signed = -total_untaxed
    #         move.amount_tax_signed = -total_tax
    #         amount_total_signed = abs(total) if move.type == 'entry' else -total
    #         move.amount_residual_signed = total_residual
    #         move.amount_total = amount_total if not move.other_charge_ids else amount_total + move.amount_other_charges
    #         move.amount_total_signed = amount_total_signed -  move.amount_other_charges
    #         currency = len(currencies) == 1 and currencies.pop() or move.company_id.currency_id
    #         is_paid = currency and currency.is_zero(move.amount_residual) or not move.amount_residual
    #
    #         # Compute 'invoice_payment_state'.
    #         if move.type == 'entry':
    #             move.invoice_payment_state = False
    #         elif move.state == 'posted' and is_paid:
    #             if move.id in in_payment_set:
    #                 move.invoice_payment_state = 'in_payment'
    #             else:
    #                 move.invoice_payment_state = 'paid'
    #         else:
    #             move.invoice_payment_state = 'not_paid'

    @api.onchange('purchase_vendor_bill_id', 'purchase_id')
    def _onchange_purchase_auto_complete(self):
        ''' Load from either an old purchase order, either an old vendor bill.

        When setting a 'purchase.bill.union' in 'purchase_vendor_bill_id':
        * If it's a vendor bill, 'invoice_vendor_bill_id' is set and the loading is done by '_onchange_invoice_vendor_bill'.
        * If it's a purchase order, 'purchase_id' is set and this method will load lines.

        /!\ All this not-stored fields must be empty at the end of this function.
        '''
        if self.purchase_vendor_bill_id.vendor_bill_id:
            self.invoice_vendor_bill_id = self.purchase_vendor_bill_id.vendor_bill_id
            self._onchange_invoice_vendor_bill()
        elif self.purchase_vendor_bill_id.purchase_order_id:
            self.purchase_id = self.purchase_vendor_bill_id.purchase_order_id
        self.purchase_vendor_bill_id = False

        if not self.purchase_id:
            return

        # Copy partner.
        self.partner_id = self.purchase_id.partner_id
        self.fiscal_position_id = self.purchase_id.fiscal_position_id
        self.invoice_payment_term_id = self.purchase_id.payment_term_id
        self.currency_id = self.purchase_id.currency_id
        self.currency_rate = self.purchase_id.currency_rate

        # Copy purchase lines.
        po_lines = self.purchase_id.order_line - self.line_ids.mapped('purchase_line_id')

        new_lines = self.env['account.move.line']
        for line in po_lines.filtered(lambda l: not l.display_type):
            new_line = new_lines.new(line._prepare_account_move_line(self))
            new_line.account_id = new_line._get_computed_account()
            new_line._onchange_price_subtotal()
            new_lines += new_line
        if self.purchase_id.other_charge_ids:
            other_charges = self.purchase_id.other_charge_ids
            for other_charge in other_charges:
                oc_new_line = new_lines.new(other_charge._prepare_account_move_line(self))
                oc_new_line.account_id = oc_new_line._get_computed_account()
                oc_new_line._onchange_price_subtotal()
                new_lines += oc_new_line
        new_lines._onchange_mark_recompute_taxes()

        # Compute invoice_origin.
        origins = set(self.line_ids.mapped('purchase_line_id.order_id.name'))
        self.invoice_origin = ','.join(list(origins))

        # Compute ref.
        refs = set(self.line_ids.mapped('purchase_line_id.order_id.partner_ref'))
        refs = [ref for ref in refs if ref]
        self.ref = ','.join(refs)

        # Compute _invoice_payment_ref.
        if len(refs) == 1:
            self._invoice_payment_ref = refs[0]

        self.purchase_id = False
        self._onchange_currency()

    def update_stock_journal_date(self):
        purchase_valuation_layer = self.env['stock.valuation.layer'].search([('stock_move_id.picking_id.purchase_id', '!=', False)])
        move_ids = []
        for layer in purchase_valuation_layer:
            if layer.account_move_id and layer.account_move_id.state == 'posted' and layer.account_move_id.journal_id.id == 17 and (layer.account_move_id.date != layer.stock_move_id.picking_id.purchase_id.date_approve.date()):
                if layer.account_move_id.id not in move_ids:
                    move_ids.append(layer.account_move_id.id)
        sale_valuation_layer = self.env['stock.valuation.layer'].search([('stock_move_id.picking_id.sale_id', '!=', False)])
        move_ids = []
        for layer in sale_valuation_layer:
            if layer.account_move_id and layer.account_move_id.state == 'posted' and layer.account_move_id.journal_id.id == 17 and (
                    layer.account_move_id.date != layer.stock_move_id.picking_id.sale_id.date_order.date()):
                if layer.account_move_id.id not in move_ids:
                    move_ids.append(layer.account_move_id.id)

class AccountMoveLine(models.Model):
    _inherit='account.move.line'

    is_other_charge = fields.Boolean('Is other charge')
    other_charge_line_id = fields.Many2one('sale.other.charges', ondelete="cascade")
    vat = fields.Char(related="partner_id.vat")

    state = fields.Selection(selection=[
            ('draft', 'Draft'),
            ('posted', 'Posted'),
            ('cancel', 'Cancelled')
        ], string='Status', related='move_id.state')

    cpo_sequence = fields.Char(string='Client PO Sequence')

    sequence_ref = fields.Integer('Sequence No.', default=10)

    sale_id = fields.Many2one('sale.order','Sale Order',related='move_id.sale_id')
    po_id = fields.Many2one('purchase.order','Purchase Order',related='move_id.po_id')
    kg_weight = fields.Float('KG Per Meter/PCS',related='product_id.product_tmpl_id.kg_weight',store=True)
    cost_price_product = fields.Float('Product Cost Price', compute='_get_product_price', store=True)
    # cost_price_product = fields.Float('Product Cost Price',related='product_id.standard_price',store=True)

    picking_id = fields.Many2one('stock.picking', "Stock Picking")

    @api.depends_context('company')
    @api.depends('product_id.product_tmpl_id.product_variant_ids',
                 'product_id.product_tmpl_id.product_variant_ids.standard_price')
    def _get_product_price(self):
        # Depends on force_company context because standard_price is company_dependent
        # on the product_product
        unique_variants = self.product_id.product_tmpl_id.filtered(
            lambda template: len(template.product_variant_ids) == 1)
        tmp = 0
        for template in unique_variants:
            template.standard_price = template.product_variant_ids.standard_price
            tmp = template.product_variant_ids.standard_price
        for template in (self.product_id.product_tmpl_id - unique_variants):
            template.standard_price = 0.0
            tmp = 0.0
        self.cost_price_product = tmp

    # @api.depends('move_id.invoice_line_ids')
    # def _sequence_ref(self):
    #     for line in self:
    #         line.sequence_ref = 10
    #         no = 0
    #
    #         for l in line.move_id.invoice_line_ids.sorted('sequence'):
    #             no += 1
    #             l.sequence_ref = no


    @api.constrains('product_id', 'cpo_sequence')
    def _check_cpo_is_same(self):
        for rec in self:
            if rec.move_id and rec.product_id:
                cpo_sequence_list = list(set(self.search(
                    [('move_id', '=', rec.move_id.id), ('product_id', '=', rec.product_id.id)]).mapped(
                    'cpo_sequence')))
                # cpo_product_list = self.search(
                #     [('move_id', '=', rec.move_id.id), ('cpo_sequence', '=', rec.cpo_sequence)])
                # product_list = self.search(
                #     [('move_id', '=', rec.move_id.id), ('product_id', '=', rec.product_id.id)])
                # if len(product_list) != len(cpo_product_list):
                #     raise ValidationError(_("CPO Sequence should be different for different products"))

                if len(cpo_sequence_list) > 1:
                    raise ValidationError(_("CPO Sequence should be same for identical products"))


class AccountPayment(models.Model):
    _inherit = 'account.payment'


    # extra_bank_charges = fields.Float('Bank Charges')
    #
    # bank_charge_acc_id = fields.Many2one('account.account','Bank Charge A/C')

    heading = fields.Char(string="Heading",compute="_get_heading")

    def _get_heading(self):
        for each in self:
            if each.journal_id.type == 'bank' and each.payment_method_id.code == 'manual' and each.payment_type == 'inbound':
                each.heading = 'Bank Receipt Voucher'
            elif each.journal_id.type == 'bank' and each.payment_method_id.code == 'manual' and each.payment_type == 'outbound':
                each.heading = 'Bank Payment Voucher'
            elif each.journal_id.type == 'bank' and each.payment_method_id.code == 'pdc' and each.payment_type == 'inbound':
                each.heading = 'PDC Receipt Voucher'
            elif each.journal_id.type == 'bank' and each.payment_method_id.code == 'pdc' and each.payment_type == 'outbound':
                each.heading = 'PDC Payment Voucher'
            elif each.journal_id.type == 'bank' and each.payment_method_id.code == 'check_printing' and each.payment_type == 'inbound':
                each.heading = 'Bank Receipt Voucher'
            elif each.journal_id.type == 'bank' and each.payment_method_id.code == 'check_printing' and each.payment_type == 'outbound':
                each.heading = 'Bank Payment Voucher'
            elif each.journal_id.type == 'cash' and each.payment_type == 'inbound':
                each.heading = 'Cash Receipt Voucher'
            elif each.journal_id.type == 'cash' and each.payment_type == 'outbound':
                each.heading = 'Cash Payment Voucher'
            else:
                each.heading = 'Payment Voucher'

    @api.depends('partner_id', 'destination_account_id', 'journal_id')
    def _compute_is_internal_transfer(self):
        for payment in self:
            is_partner_ok = payment.partner_id
            is_account_ok = payment.destination_account_id and payment.destination_account_id in self.env['account.account'].search([('user_type_id.type', 'not in', ('receivable', 'payable')),('company_id','=',self.company_id.id)])
            payment.is_internal_transfer = is_partner_ok and is_account_ok

    @api.onchange('is_internal_transfer')
    def onchange_is_internal_transfer(self):
        domain = [('company_id', '=', self.company_id.id)]
        if not self.is_internal_transfer:
            domain.append(('user_type_id.type', 'in', ('receivable', 'payable')),)
        if self.is_internal_transfer:
            domain.append(('user_type_id.type', 'not in', ('receivable', 'payable')),)
        return {'domain': {'destination_account_id': domain}}

    @api.onchange('journal_id')
    def _check_journal_id(self):
        if self.journal_id:
            self.journal_partner_bank_id = self.journal_id.bank_account_id.id
            self.bank_reference = self.journal_id.bank_account_id.bank_id.name



# class AccountMove(models.Model):
#     _inherit='account.move'
#
#     def _get_price_total_and_subtotal(self, price_unit=None, quantity=None, discount=None, currency=None, product=None, partner=None, taxes=None, move_type=None):
#         self.ensure_one()
#         return self._get_price_total_and_subtotal_model(
#             price_unit=price_unit or self.price_unit,
#             quantity=quantity or self.quantity,
#             discount=discount or self.discount,
#             currency=currency or self.currency_id,
#             product=product or self.product_id,
#             partner=partner or self.partner_id,
#             taxes=taxes or self.tax_ids,
#             move_type=move_type or self.move_id.type,
#         )
#
#     @api.model
#     def _get_price_total_and_subtotal_model(self, price_unit, quantity, discount, currency, product, partner, taxes, move_type):
#         ''' This method is used to compute 'price_total' & 'price_subtotal'.
#
#         :param price_unit:  The current price unit.
#         :param quantity:    The current quantity.
#         :param discount:    The current discount.
#         :param currency:    The line's currency.
#         :param product:     The line's product.
#         :param partner:     The line's partner.
#         :param taxes:       The applied taxes.
#         :param move_type:   The type of the move.
#         :return:            A dictionary containing 'price_subtotal' & 'price_total'.
#         '''
#         res = {}
#
#         # Compute 'price_subtotal'.
#         price_unit_wo_discount = price_unit * (1 - (discount / 100.0))
#         subtotal = quantity * price_unit_wo_discount
#
#         # Compute 'price_total'.
#         if taxes:
#             taxes_res = taxes._origin.compute_all(price_unit_wo_discount,
#                 quantity=quantity, currency=currency, product=product, partner=partner, is_refund=move_type in ('out_refund', 'in_refund'))
#             res['price_subtotal'] = taxes_res['total_excluded']
#             res['price_total'] = taxes_res['total_included']
#         else:
#             res['price_total'] = res['price_subtotal'] = subtotal
#         return res



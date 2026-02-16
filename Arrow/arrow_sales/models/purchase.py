from odoo import api, fields, models, _
from odoo.addons.base.models.decimal_precision import dp
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare
from odoo.tools.misc import get_lang
from odoo.tools.misc import DEFAULT_SERVER_DATETIME_FORMAT


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    @api.depends('other_charge_ids.amount', 'currency_rate')
    def _compute_other_charges(self):
        for order in self:
            if order.other_charge_ids:
                order.amount_other_charges = (sum(
                    line.amount for line in order.other_charge_ids.filtered(lambda l: not l.other_charge_id.discount)))
                # order.converted_amount_other_charges = (sum(line.amount for line in order.other_charge_ids))
                order.converted_amount_other_charges = order.amount_other_charges * order.currency_rate

            else:
                order.amount_other_charges = 0
                order.converted_amount_other_charges = 0

    accrual_type = fields.Selection([('percent', 'Percentage'), ('amount', 'Amount')], string='Accrual type',
                                    readonly=True,
                                    states={'draft': [('readonly', False)], 'sent': [('readonly', False)]},
                                    default='percent')
    accrual_rate = fields.Float('Accrual Rate', digits=dp.get_precision('Account'),
                                readonly=True, states={'draft': [('readonly', False)], 'sent': [('readonly', False)]})

    purchase_type = fields.Selection(
        [('local', 'Local Purchase Order'), ('import', 'Import Purchase Order'), ('back', 'B2B')],
        'Purchase Type')
    currency_rate = fields.Float("Currency Rate", default=1.00, copy=True, digits=(16, 3))
    company_currency = fields.Many2one('res.currency', related='company_id.currency_id')
    other_charge_ids = fields.One2many('sale.other.charges', 'purchase_id', copy=True)
    amount_other_charges = fields.Monetary('Other Charges', compute='_compute_other_charges')
    attn = fields.Many2one('res.partner', 'Attn')
    eta = fields.Date('ETA')
    vat = fields.Char(string='TRN')

    usd_currency_rate = fields.Monetary("USD Currency Rate", default=1.00, copy=True)

    converted_amount_untaxed = fields.Monetary(string='Untaxed Amount', store=True, readonly=True,
                                               compute='_amount_all_new')
    converted_amount_tax = fields.Monetary(string='Taxes', store=True, readonly=True, compute='_amount_all_new')
    converted_amount_discount = fields.Monetary('Discount', compute='_amount_all_new')
    converted_amount_other_charges = fields.Monetary('Other Charges', compute='_compute_other_charges')
    converted_amount_total = fields.Monetary(string='Total', store=True, readonly=True, compute='_amount_all_new')

    accrual_amount_untaxed = fields.Monetary(string='Untaxed Amount', store=True, readonly=True,
                                             compute='_amount_all_new', tracking=True)
    accrual_amount_tax = fields.Monetary(string='Taxes', store=True, readonly=True, compute='_amount_all_new')
    accrual_amount_total = fields.Monetary(string='Total', store=True, readonly=True, compute='_amount_all_new')
    accrual_amount_diff = fields.Monetary(string='Accrual Value', store=True, readonly=True, compute='_amount_all_new')
    amount_untaxed = fields.Monetary(string='Untaxed Amount', store=True, readonly=True, compute='_amount_all_new',
                                     tracking=True)
    amount_tax = fields.Monetary(string='Taxes', store=True, readonly=True, compute='_amount_all_new')
    amount_total = fields.Monetary(string='Total', store=True, readonly=True, compute='_amount_all_new')
    amount_discount = fields.Monetary(string='Discount', store=True, readonly=True, compute='_amount_all_new',
                                      digits=dp.get_precision('Account'), track_visibility='always')

    approved_by = fields.Many2one('res.users', string='Approved By', index=True)
    approved_1_by = fields.Many2one('res.users', string='Approved By', index=True)
    approved_2_by = fields.Many2one('res.users', string='Approved By', index=True)
    request_uid = fields.Many2one('res.users', string='Requested By', index=True)

    discount_type = fields.Selection([('percent', 'Percentage'), ('amount', 'Amount')], string='Discount type',
                                     readonly=True,
                                     states={'draft': [('readonly', False)], 'sent': [('readonly', False)]},
                                     default='percent')
    discount_rate = fields.Float('Discount Rate', digits=dp.get_precision('Account'),
                                 readonly=True, states={'draft': [('readonly', False)], 'sent': [('readonly', False)]})
    transaction_type_id = fields.Many2one('transaction.type', 'Transaction Type', store=True)

    state = fields.Selection([
        ('draft', 'RFQ'),
        ('sent', 'RFQ Sent'),
        ('first_level_approval', ' Level1 Approved'),
        ('second_level_approval', 'Level2 Approved'),
        ('third_level_approval', 'Level3 Approved'),
        ('purchase', 'Purchase Order'),
        ('done', 'Locked'),
        ('cancel', 'Cancelled')
    ], string='Status', readonly=True, index=True, copy=False, default='draft', tracking=True)
    po_date = fields.Date()
    store_total = fields.Char()

    @api.model
    def default_get(self, field_list):
        """Method to override transaction type as the trnsaction type is comming as a sales type """
        res = super(PurchaseOrder, self).default_get(field_list)
        res.update(
            {
                "transaction_type_id": '',
            }
        )
        return res

    @api.onchange('discount_type', 'discount_rate', 'order_line')
    def onchange_discount_type(self):
        for order in self:
            discount_other_charge = self.env['other.charges'].search([('discount', '=', True)])
            if not discount_other_charge:
                raise UserError(_('Please create other charge for discount !'))
            if order.discount_rate > 0:
                self.update({
                    'other_charge_ids': False})
                self.update({
                    'other_charge_ids': [(0, 0, {

                        'other_charge_id': discount_other_charge.id,
                        'account_id': discount_other_charge.account_id.id,
                        'based_on': order.discount_type,
                        'amt_rate': -(order.discount_rate),

                    })],
                })
            #
            #
            # if order.discount_type == 'percent':
            #     for line in order.order_line:
            #         line.discount = order.discount_rate
            # else:
            #     total = 0.0
            #     for line in order.order_line:
            #         total += round((line.product_qty * line.price_unit))
            #     if order.discount_rate != 0:
            #         discount = (order.discount_rate / total) * 100
            #     else:
            #         discount = order.discount_rate
            #     for line in order.order_line:
            #         line.discount = discount

    # def _prepare_invoice(self,):
    #     invoice_vals = super(SaleOrder, self)._prepare_invoice()
    #     invoice_vals.update({
    #         'discount_type': self.discount_type,
    #         'discount_rate': self.discount_rate,
    #     })
    #     return invoice_vals

    def button_confirm(self):
        for order in self:
            if order.state not in ['draft', 'sent', 'third_level_approval', 'second_level_approval']:
                continue
            if order.state == 'second_level_approval':
                if order.amount_total > order.env.company.purchase_limit:
                    raise UserError(_('Need Third level approval before confirmation'))
            activity_type = self.env.ref('arrow_sales.purchase_order_approval_second')
            res_id = self.id
            res_model = 'purchase.order'
            activitie = self.env['mail.activity'].search(
                [('activity_type_id', '=', activity_type.id), ('res_model', '=', res_model), ('res_id', '=', res_id),
                 ])
            for act in activitie:
                act.unlink()
            order._add_supplier_to_product()
            # Deal with double validation process
            order.button_approve()
            # if order._approval_allowed():
            #     order.button_approve()
            # else:
            #     order.write({'state': 'to approve'})
            if order.partner_id not in order.message_partner_ids:
                order.message_subscribe([order.partner_id.id])
            for line in order.order_line:
                line.original_qty = line.product_qty
            picking_id = order.env['stock.picking'].search([('origin', '=', order.name)])
            for each in picking_id.move_ids_without_package:
                each._compute_amount()
            order.approved_by = order.env.user.id
        return True

    # def button_confirm(self):
    #     # To Update Original Quantity in Purchase Order
    #     if self.state == 'second_level_approval':
    #         if self.amount_total>self.env.company.purchase_limit:
    #             raise UserError(_('Need Third level approval before confirmation'))
    #     res = super(PurchaseOrder, self).button_confirm()
    #     for line in self.order_line:
    #         line.original_qty = line.product_qty
    #     picking_id = self.env['stock.picking'].search([('origin', '=', self.name)])
    #     for each in picking_id.move_ids_without_package:
    #         each._compute_amount()
    #     self.approved_by = self.env.user.id
    #     return res

    def button_first_level_approve(self):
        for data in self:
            data.state = 'first_level_approval'
            activity_type = self.env.ref('arrow_sales.purchase_order_approval')
            res_id = self.id
            res_model = 'purchase.order'
            activitie = self.env['mail.activity'].search(
                [('activity_type_id', '=', activity_type.id), ('res_model', '=', res_model), ('res_id', '=', res_id),
                 ('user_id', '!=', self.env.user.id)])
            for act in activitie:
                act.unlink()
            activitie = self.env['mail.activity'].search(
                [('activity_type_id', '=', activity_type.id), ('res_model', '=', res_model), ('res_id', '=', res_id),
                 ('user_id', '=', self.env.user.id)])
            for act in activitie:
                act.action_feedback()
            note = _(
                'Please do second level approval for purchase order "%(mag)s"',
                mag=data.name)
            users = data.company_id.po_level2_approval_ids
            for user in users:
                if user.has_group('purchase.group_purchase_manager'):
                    data.activity_schedule('arrow_sales.purchase_order_approval_first', note=note, user_id=user.id)

    def button_second_level_approve(self):
        for data in self:
            data.state = 'second_level_approval'
            activity_type = self.env.ref('arrow_sales.purchase_order_approval_first')
            res_id = self.id
            res_model = 'purchase.order'
            activitie = self.env['mail.activity'].search(
                [('activity_type_id', '=', activity_type.id), ('res_model', '=', res_model), ('res_id', '=', res_id),
                 ('user_id', '!=', self.env.user.id)])
            for act in activitie:
                act.unlink()
            activitie = self.env['mail.activity'].search(
                [('activity_type_id', '=', activity_type.id), ('res_model', '=', res_model), ('res_id', '=', res_id),
                 ('user_id', '=', self.env.user.id)])
            for act in activitie:
                act.action_feedback()
            note = _(
                'Please do Third Level approval for the purchase order "%(mag)s"',
                mag=data.name)
            users = data.company_id.po_level3_approval_ids
            for user in users:
                if user.has_group('arrow_purchase_group.group_management_directors'):
                    data.activity_schedule('arrow_sales.purchase_order_approval_second', note=note, user_id=user.id)
            # note = _(
            #     'Second Level approval done for order "%(mag)s"',
            #     mag=data.name)
            # data.activity_schedule('arrow_sales.purchase_order_approval', note=note, user_id=self.user_id.id)

    def button_third_level_approve(self):
        self.state = 'third_level_approval'
        activity_type = self.env.ref('arrow_sales.purchase_order_approval_second')
        res_id = self.id
        res_model = 'purchase.order'
        activitie = self.env['mail.activity'].search(
            [('activity_type_id', '=', activity_type.id), ('res_model', '=', res_model), ('res_id', '=', res_id),
             ('user_id', '!=', self.env.user.id)])
        for act in activitie:
            act.unlink()
        activitie = self.env['mail.activity'].search(
            [('activity_type_id', '=', activity_type.id), ('res_model', '=', res_model), ('res_id', '=', res_id),
             ('user_id', '=', self.env.user.id)])
        for act in activitie:
            act.action_feedback()
        note = _(
            'Third Level approval done for order "%(mag)s"',
            mag=self.name)
        self.sudo().activity_schedule('arrow_sales.purchase_order_approval_third', note=note, user_id=self.user_id.id)



    @api.model
    def create(self, vals):
        company_id = vals.get('company_id', self.default_get(['company_id'])['company_id'])
        if vals.get('name', 'New') == 'New':
            seq_date = fields.Date.today()
            if vals.get('purchase_type') == 'local':
                sequence_code = 'local.purchase.order'
            if vals.get('purchase_type') == 'import':
                sequence_code = 'import.purchase.order'
            if vals.get('purchase_type') == 'back':
                sequence_code = 'back2back.purchase.order'
            vals['name'] = self.env['ir.sequence'].next_by_code(sequence_code, sequence_date=seq_date)
        res = super(PurchaseOrder, self.with_context(company_id=company_id)).create(vals)
        if res.purchase_type == 'local':
            note = _(
                'Please do First Level approval for the purchase order "%(mag)s"',
                mag=res.name)
            users = self.env['res.users'].search([])
            for user in users:
                if user.has_group('arrow_purchase_group.group_sales_coordinator'):
                    res.activity_schedule('arrow_sales.purchase_order_approval', note=note, user_id=user.id)
        if res.purchase_type == 'import':
            note = _(
                'Please do First Level approval for the purchase order "%(mag)s"',
                mag=res.name)
            users = res.company_id.po_level1_approval_ids
            for user in users:
                if user.has_group('arrow_purchase_group.group_quality_control'):
                    res.activity_schedule('arrow_sales.purchase_order_approval', note=note, user_id=user.id)
        return res

    @api.onchange('partner_id')
    def _onchange_partner_id_inh(self):
        for each in self:
            each.vat = each.partner_id.vat

    def create_invoice(self):
        bill = self.env['account.move'].browse()
        bill = bill.new({
            'date': fields.date.today(),
            'partner_id': self.partner_id.id,
            'ref': self.partner_ref,
            'company_id': self.env.company.id,
            'invoice_payment_term_id': self.payment_term_id.id,
            'currency_id': self.currency_id.id,
            'fiscal_position_id': self.fiscal_position_id,
            'type': 'in_invoice',
            'purchase_id': self.id,
        })
        bill._onchange_purchase_auto_complete()
        self.invoice_ids += bill

    @api.onchange('discount_type', 'discount_rate', 'accrual_type', 'accrual_rate', 'order_line.price_unit_aed','order_line')
    def supply_rate(self):
        for order in self:
            if order.accrual_type == 'percent' and order.accrual_rate != 0:
                for line in order.order_line:
                    line.accrual_unit_amount = (line.price_unit_aed) + ((order.accrual_rate * (line.price_unit_aed)) / 100)
                    line.update({'accrual_unit_amount': (line.price_unit_aed) + ((order.accrual_rate * (line.price_unit_aed)) / 100),})
            else:
                for line in order.order_line:
                    if order.amount_untaxed > 0:
                        accrual_rate_per_line = order.accrual_rate * ((line.price_unit_aed * line.product_qty) / order.amount_untaxed)
                    else:
                        accrual_rate_per_line = 0
                    if line.product_qty > 0:
                        line.accrual_unit_amount = line.price_unit_aed + accrual_rate_per_line / line.product_qty
                        line.update({'accrual_unit_amount': line.price_unit_aed + accrual_rate_per_line / line.product_qty,})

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

    @api.onchange('currency_id')
    def onchange_currency_id(self):
        for order in self:
            order.currency_rate = self.env['res.currency']._get_conversion_rate(order.currency_id,
                                                                                order.company_id.currency_id,
                                                                                order.company_id,
                                                                                order.date_order)
            if order.currency_id.name == 'USD':
                order.usd_currency_rate = 1
            else:
                usd_currency = self.env['res.currency'].search([('name', '=', 'USD')])
                if usd_currency:
                    order.usd_currency_rate = self.env['res.currency']._get_conversion_rate(usd_currency,
                                                                                            order.company_id.currency_id,
                                                                                            order.company_id,
                                                                                            order.date_order)
                else:
                    order.usd_currency_rate = 1

    @api.depends('date_order', 'currency_id', 'company_id', 'company_id.currency_id')
    def _compute_currency_rate(self):
        return

    @api.depends('amount_total', 'order_line.price_total', 'order_line.accrual_sub_amount', 'amount_other_charges',
                 'currency_rate', 'accrual_rate')
    def _amount_all_new(self):
        for order in self:
            amount_untaxed = amount_tax = accrual_untax = accrual_taxe = amount_discount = converted_amount_discount = 0.0
            for line in order.order_line:
                amount_untaxed += line.price_subtotal + ((line.product_uom_qty * line.price_unit * line.discount) / 100)
                amount_tax += line.price_tax * (1 - (line.discount or 0.0) / 100.0)
                accrual_untax += line.accrual_sub_amount
                accrual_taxe += line.accrual_tax
                # amount_discount += (line.product_uom_qty * line.price_unit * line.discount) / 100
            amount_discount = (
                abs(sum(line.amount for line in order.other_charge_ids.filtered(lambda l: l.other_charge_id.discount))))

            rounding_factor = order.currency_id.decimal_places
            amount_discount = round(amount_discount, rounding_factor)
            # if order.discount_type == 'amount':
            #     amount_discount = order.discount_rate
            converted_amount_discount = amount_discount * order.currency_rate
            converted_amount_untaxed = order.amount_untaxed * order.currency_rate
            converted_amount_tax = amount_tax * order.currency_rate

            order.amount_untaxed = order.currency_id and order.currency_id.round(amount_untaxed) or 0
            order.amount_tax = amount_tax
            order.amount_total = order.amount_untaxed + amount_tax + order.amount_other_charges - amount_discount
            amt = str(order.amount_total)
            order.store_total = amt.split(".")[0]
            order.amount_discount = amount_discount

            order.converted_amount_untaxed = converted_amount_untaxed
            order.converted_amount_discount = converted_amount_discount
            order.converted_amount_tax = converted_amount_tax
            order.converted_amount_total = order.converted_amount_untaxed + order.converted_amount_tax + order.converted_amount_other_charges - converted_amount_discount
            order.accrual_amount_untaxed = accrual_untax
            order.accrual_amount_tax = accrual_taxe
            order.accrual_amount_total = accrual_untax + accrual_taxe
            order.accrual_amount_diff = round(accrual_untax - converted_amount_untaxed)

    def write(self, vals):
        res = super(PurchaseOrder, self).write(vals)
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    @api.model
    def _prepare_picking(self):
        res = super(PurchaseOrder, self)._prepare_picking()
        res.update({'currency_id': self.currency_id.id,
                    'currency_rate': self.currency_rate,
                    'accrual_type': self.accrual_type,
                    'accrual_rate': self.accrual_rate,
                    'order_name': self.name,
                    'pricelist_id': self.partner_id.property_product_pricelist and self.partner_id.property_product_pricelist.id or False,
                    'payment_term_id': self.payment_term_id.id or False,
                    'transaction_type_id': self.transaction_type_id.id,
                    })
        # self.picking_ids.supply_rate()
        return res

    def _create_stock_moves(self, picking):
        values = []
        for line in self.filtered(lambda l: not l.display_type):
            for val in line._prepare_stock_moves(picking):
                values.append(val)
        values[val]['name':self.name]
        return self.env['stock.move'].create(values)


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'
    sequence_ref = fields.Integer('Sequence No.', compute="_sequence_ref", default=10)

    @api.depends('order_id.order_line')
    def _sequence_ref(self):
        for line in self:
            try:
                line.sequence_ref = 10
                no = 0
                for l in line.order_id.order_line:
                    no += 1
                    l.sequence_ref = no
            except:
                pass

    remaining_product_uom_qty = fields.Float('Remaining Qty', compute='_get_qties_inherit_purchases')
    po_specification_id = fields.Many2one(
        comodel_name='po.specification',
        string='PO Specification',
        required=False)
    original_qty = fields.Float(
        string='Original Qty',
        required=False, readonly=1)
    loc_id = fields.Many2one('stock.location', 'Location', )

    remarks = fields.Char('Remarks')

    price_subtotal_wo_disc = fields.Monetary(string='Subtotal(W/O Discount)', compute='_get_price_subtotal_wo_disc')

    cancelled_qty = fields.Float(help="Showing the Cancelled quantity in case of no Backorder")

    @api.depends('price_subtotal', 'price_unit', 'product_uom_qty', 'discount')
    def _get_price_subtotal_wo_disc(self):
        for each in self:
            each.price_subtotal_wo_disc = each.price_subtotal + (
                    each.product_uom_qty * each.price_unit * (each.discount / 100.0))

    @api.onchange('product_qty', 'product_uom')
    def _onchange_quantity(self):
        if not self.product_id:
            return
        params = {'order_id': self.order_id}
        seller = self.product_id._select_seller(
            partner_id=self.partner_id,
            quantity=self.product_qty,
            date=self.order_id.date_order and self.order_id.date_order.date(),
            uom_id=self.product_uom,
            params=params)

        if seller or not self.date_planned:
            self.date_planned = self._get_date_planned(seller).strftime(DEFAULT_SERVER_DATETIME_FORMAT)

        # If not seller, use the standard price. It needs a proper currency conversion.
        if not seller:
            price_unit = self.env['account.tax']._fix_tax_included_price_company(
                self.product_id.standard_price,
                self.product_id.supplier_taxes_id,
                self.taxes_id,
                self.company_id,
            )
            if price_unit and self.order_id.currency_id and self.order_id.company_id.currency_id != self.order_id.currency_id:
                price_unit = self.order_id.company_id.currency_id._convert(
                    price_unit,
                    self.order_id.currency_id,
                    self.order_id.company_id,
                    self.date_order or fields.Date.today(),
                )
            #   self.price_unit = price_unit
            return

        price_unit = self.env['account.tax']._fix_tax_included_price_company(seller.price,
                                                                             self.product_id.supplier_taxes_id,
                                                                             self.taxes_id,
                                                                             self.company_id) if seller else 0.0
        if price_unit and seller and self.order_id.currency_id and seller.currency_id != self.order_id.currency_id:
            price_unit = seller.currency_id._convert(
                price_unit, self.order_id.currency_id, self.order_id.company_id, self.date_order or fields.Date.today())

        if seller and self.product_uom and seller.product_uom != self.product_uom:
            price_unit = seller.product_uom._compute_price(price_unit, self.product_uom)

        # self.price_unit = price_unit

    def _get_qties_inherit_purchases(self):
        for each in self:
            each.remaining_product_uom_qty = each.product_uom_qty - each.qty_received

    @api.depends('discount', 'product_id', 'price_unit', 'order_id.currency_rate')
    def compute_rate(self):
        for line in self:
            aed_currency_rate = self.env['res.currency'].search([('name', '=', 'AED')]).rate
            usd_currency_rate = self.env['res.currency'].search([('name', '=', 'USD')]).rate
            if line.product_id and line.product_id.weight > 0:
                line.rate_in_ton = (
                                           line.price_unit_aed * 1000 / line.product_id.weight) / line.order_id.usd_currency_rate
            else:
                line.rate_in_ton = 0.0
            vals = line._prepare_compute_all_values()
            taxes = line.taxes_id.compute_all(
                vals['price_unit'],
                vals['currency_id'],
                vals['product_qty'],
                vals['product'],
                vals['partner'])
            # *line.order_id.currency_rate
            price1 = taxes['total_included']
            price2 = (taxes['total_excluded'] * (1 - (line.discount or 0.0) / 100.0))

            price_subtotal_comp_currency = line.product_qty * line.price_unit_aed
            price_total_comp_currency = price1 * line.order_id.currency_rate

            line.update({
                'price_tax': sum(t.get('amount', 0.0) for t in taxes.get('taxes', [])),
                'price_total': price1,
                'price_subtotal': price2,
                'price_subtotal_comp_currency': price_subtotal_comp_currency,
                'price_total_comp_currency': price_total_comp_currency,
                # 'tax_comp_currency':sum(t.get('amount', 0.0) for t in taxes.get('taxes', [])) * line.order_id.currency_rate,
            })

    def compute_amount_in_usd(self):
        for line in self:
            if line.currency_id.name == 'USD':
                line.amount_in_usd = line.price_total
            else:
                USD = self.env['res.currency'].search([('name', '=', 'USD')])
                line.amount_in_usd = line.currency_id.compute(line.price_total, USD)

    @api.depends('price_unit', 'order_id.currency_rate')
    def comp_price_unit_com(self):
        for rec in self:
            if rec.order_id.currency_rate > 1:
                rec.price_unit_aed = rec.price_unit * rec.order_id.currency_rate
                # rec.price_unit_aed =round(rec.price_unit * rec.order_id.currency_rate,2)
            else:
                if rec.order_id.currency_rate != 0:
                    rec.price_unit_aed = rec.price_unit / rec.order_id.currency_rate
                    # rec.price_unit_aed = round(rec.price_unit / rec.order_id.currency_rate,2)
                else:
                    rec.price_unit_aed = 0.0
            # rec.order_id.supply_rate()

    @api.depends('accrual_unit_amount', 'price_subtotal','product_qty','accrual_sub_amount','accrual_tax','taxes_id')
    def compute_amount_accrual(self):
        for line in self:
            line.accrual_sub_amount = line.product_qty * line.accrual_unit_amount

            # line.accrual_sub_amount = line.product_qty * round(line.accrual_unit_amount,2)
            if line.taxes_id:
                y = 0
                for rec in line.taxes_id:
                    y = y + ((line.accrual_sub_amount * rec.amount) / 100)
                line.accrual_tax = y
            if not line.taxes_id:
                line.accrual_tax = 0
            line.accrual_total_amount = line.accrual_sub_amount + line.accrual_tax

    @api.depends('price_subtotal_comp_currency')
    def compute_tax_comp(self):
        for line in self:
            if line.taxes_id:
                y = 0
                for rec in line.taxes_id:
                    y = y + ((line.price_subtotal_comp_currency * rec.amount) / 100)
                line.tax_comp_currency = y
            if not line.taxes_id:
                line.tax_comp_currency = 0

    price_unit_aed = fields.Float('Unit Price(AED)', compute='comp_price_unit_com')
    price_subtotal_comp_currency = fields.Float('Subtotal', compute='compute_rate')
    discount_currency = fields.Float('Discount', compute='compute_rate')
    price_total_comp_currency = fields.Float('Total', compute='compute_rate')
    tax_comp_currency = fields.Float('Tax', compute='compute_tax_comp')
    rate_in_ton = fields.Monetary('Rate in Ton', compute='compute_rate')
    amount_in_usd = fields.Monetary('Amount in USD', compute='compute_amount_in_usd')
    accrual_unit_amount = fields.Float('Accrual Unit Price', digits='Discount', readonly=True, store=1)
    accrual_sub_amount = fields.Monetary('Accrual Sub Total', compute='compute_amount_accrual')
    accrual_tax = fields.Monetary('Accrual Tax', compute='compute_amount_accrual')
    accrual_total_amount = fields.Monetary('Accrual Total', compute='compute_amount_accrual')
    discount = fields.Float(string='Discount (%)', digits='Discount', default=0.0)

    def _product_id_change(self):
        if not self.product_id:
            return

        self.product_uom = self.product_id.uom_po_id or self.product_id.uom_id
        product_lang = self.product_id.with_context(
            lang=get_lang(self.env, self.partner_id.lang).code,
            partner_id=self.partner_id.id,
            company_id=self.company_id.id,
        )
        self.name = self.product_id.name
        self._compute_tax_id()

    @api.depends('discount', 'product_qty', 'price_unit', 'taxes_id')
    def _compute_amount(self):
        for line in self:
            vals = line._prepare_compute_all_values()
            taxes = line.taxes_id.compute_all(
                vals['price_unit'],
                vals['currency_id'],
                vals['product_qty'],
                vals['product'],
                vals['partner'])
            price_subtotal = (taxes['total_excluded'] * (1 - (line.discount or 0.0) / 100.0))
            line.update({
                'price_tax': sum(t.get('amount', 0.0) for t in taxes.get('taxes', [])),
                'price_total': taxes['total_included'],
                'price_subtotal': price_subtotal,
            })

    def _get_stock_move_price_unit(self):
        self.ensure_one()
        line = self[0]
        order = line.order_id
        price_unit = line.price_unit
        if line.taxes_id:
            price_unit = line.taxes_id.with_context(round=False).compute_all(
                price_unit, currency=line.order_id.currency_id, quantity=1.0, product=line.product_id,
                partner=line.order_id.partner_id
            )['total_excluded']
        if line.product_uom.id != line.product_id.uom_id.id:
            price_unit *= line.product_uom.factor / line.product_id.uom_id.factor
        # if order.currency_id != order.company_id.currency_id:
        #     price_unit = order.currency_id._convert(
        #         price_unit, order.company_id.currency_id, self.company_id, self.date_order or fields.Date.today(),
        #         round=False)
        return price_unit

    def _prepare_stock_moves(self, picking):
        self.ensure_one()
        res = []
        if self.product_id.type not in ['product', 'consu']:
            return res
        qty = 0.0
        price_unit = self._get_stock_move_price_unit()
        for move in self.move_ids.filtered(
                lambda x: x.state != 'cancel' and not x.location_dest_id.usage == "supplier"):
            qty += move.product_uom._compute_quantity(move.product_uom_qty, self.product_uom, rounding_method='HALF-UP')
        template = {
            # truncate to 2000 to avoid triggering in  dex limit error
            # TODO: remove index in master?
            'name': (self.name or '')[:2000],
            'product_id': self.product_id.id,
            'product_uom': self.product_uom.id,
            'date': self.order_id.date_order,
            # 'date_expected': self.date_planned,
            'location_id': self.order_id.partner_id.property_stock_supplier.id,
            'location_dest_id': self.order_id._get_destination_location(),
            'picking_id': picking.id,
            'partner_id': self.order_id.dest_address_id.id,
            'move_dest_ids': [(4, x) for x in self.move_dest_ids.ids],
            'state': 'draft',
            'purchase_line_id': self.id,
            'company_id': self.order_id.company_id.id,
            'price_unit': price_unit,
            'edit_price_unit': price_unit,
            'price_unit_store': price_unit,
            'po_accrual_unit_amount_store': self.accrual_unit_amount,
            'picking_type_id': self.order_id.picking_type_id.id,
            'group_id': self.order_id.group_id.id,
            'origin': self.order_id.name,
            'tax_id': self.taxes_id.ids,
            'discount': self.discount,
            # 'propagate_date': self.propagate_date,
            # 'propagate_date_minimum_delta': self.propagate_date_minimum_delta,
            'description_picking': self.product_id._get_description(self.order_id.picking_type_id),
            'propagate_cancel': self.propagate_cancel,
            'route_ids': self.order_id.picking_type_id.warehouse_id and [
                (6, 0, [x.id for x in self.order_id.picking_type_id.warehouse_id.route_ids])] or [],
            'warehouse_id': self.order_id.picking_type_id.warehouse_id.id,
            'loc_id': self.loc_id.id,
            'remarks': self.remarks,
        }
        diff_quantity = self.product_qty - qty
        if float_compare(diff_quantity, 0.0, precision_rounding=self.product_uom.rounding) > 0:
            po_line_uom = self.product_uom
            quant_uom = self.product_id.uom_id
            product_uom_qty, product_uom = po_line_uom._adjust_uom_quantities(diff_quantity, quant_uom)
            template['product_uom_qty'] = product_uom_qty
            template['product_uom'] = product_uom.id
            res.append(template)
        return res


class POSpecification(models.Model):
    _name = 'po.specification'
    _inherit = ['mail.thread']
    _description = 'Purchase Order Specification'

    name = fields.Char(string='Name',
                       required=True)
    active = fields.Boolean(
        string='Active',
        required=False, default=True)

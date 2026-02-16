from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError
from itertools import groupby

from odoo.http import request
from odoo.tools import float_is_zero, float_compare
from datetime import date


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    vat = fields.Char(string='TRN')
    ship_to = fields.Many2one('res.country')

    def _log_decrease_ordered_quantity(self, documents, cancel=False):
        def _render_note_exception_quantity_so(rendering_context):
            order_exceptions, visited_moves = rendering_context
            visited_moves = list(visited_moves)
            visited_moves = self.env[visited_moves[0]._name].concat(*visited_moves)
            order_line_ids = self.env['sale.order.line'].browse(
                [order_line.id for order in order_exceptions.values() for order_line in order[0]])
            sale_order_ids = order_line_ids.mapped('order_id')
            impacted_pickings = visited_moves.filtered(lambda m: m.state not in ('done', 'cancel')).mapped('picking_id')
            stock_picking_ids = sale_order_ids.picking_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
            diff = False
            for exception in order_exceptions.values():
                for line in order_line_ids.filtered(
                        lambda m: m.product_id.id == exception[0].product_id.id and m.stock_boe_id.id == exception[
                            0].stock_boe_id.id):
                    for picking_id in stock_picking_ids.move_ids_without_package.filtered(
                            lambda m: m.product_id.id == exception[0].product_id.id):
                        picking_id.product_uom_qty = line.remaining_product_uom_qty
                stock_picking_ids.action_assign()

        self.env['stock.picking']._log_activity(_render_note_exception_quantity_so, documents)

    @api.onchange('partner_id')
    def onchange_partner_id(self):
        """
        overrided
        Update the following fields when the partner is changed:
        - Pricelist
        - Payment terms
        - Invoice address
        - Delivery address
        - Sales Team
        """
        if not self.partner_id:
            self.update({
                'partner_invoice_id': False,
                'partner_shipping_id': False,
                'fiscal_position_id': False,
            })
            return

        self = self.with_company(self.company_id)

        addr = self.partner_id.address_get(['delivery', 'invoice'])
        partner_user = self.partner_id.user_id or self.partner_id.commercial_partner_id.user_id
        ctx = self.env.context
        if 'default_payment_term_id' in ctx.keys():
            values = {
                'pricelist_id': self.partner_id.property_product_pricelist and self.partner_id.property_product_pricelist.id or False,
                'partner_invoice_id': addr['invoice'],
                'partner_shipping_id': addr['delivery'],
            }
        else:
            values = {
                'pricelist_id': self.partner_id.property_product_pricelist and self.partner_id.property_product_pricelist.id or False,
                'payment_term_id': self.partner_id.property_payment_term_id and self.partner_id.property_payment_term_id.id if len(
                    self.quotation_id) == 0 else self.payment_term_id.id or False,
                'partner_invoice_id': addr['invoice'],
                'partner_shipping_id': addr['delivery'],
            }
        user_id = partner_user.id
        if not self.env.context.get('not_self_saleperson'):
            user_id = user_id or self.env.context.get('default_user_id', self.env.uid)
        if user_id and self.user_id.id != user_id:
            values['user_id'] = user_id

        if self.env['ir.config_parameter'].sudo().get_param('account.use_invoice_terms'):
            if self.terms_type == 'html' and self.env.company.invoice_terms_html:
                baseurl = html_keep_url(self.get_base_url() + '/terms')
                values['note'] = _('Terms & Conditions: %s', baseurl)
            elif not is_html_empty(self.env.company.invoice_terms):
                values['note'] = self.with_context(lang=self.partner_id.lang).env.company.invoice_terms
        if not self.env.context.get('not_self_saleperson') or not self.team_id:
            values['team_id'] = self.env['crm.team'].with_context(
                default_team_id=self.partner_id.team_id.id
            )._get_default_team_id(domain=['|', ('company_id', '=', self.company_id.id), ('company_id', '=', False)],
                                   user_id=user_id)
        self.update(values)

    @api.onchange('partner_id')
    def _onchange_partner_id_inh_sale(self):
        for each in self:
            each.vat = each.partner_id.vat
            res = {}
            if each.partner_id:
                # each.quotation_id = False
                qtn = self.env['sale.quotation'].search([('partner_id', '=', each.partner_id.id)]).ids
                res['domain'] = {'quotation_id': [('id', 'in', qtn)]}
            else:
                qtn = self.env['sale.quotation'].search([]).ids
                res['domain'] = {'quotation_id': [('id', 'in', qtn)]}
            return res

    @api.depends('other_charge_ids.amount', 'currency_rate')
    def compute_other_charges(self):
        for order in self:
            if order.other_charge_ids:
                order.amount_other_charges = (sum(line.amount for line in order.other_charge_ids))
            else:
                order.amount_other_charges = 0

    # @api.depends('order_line.price_total', 'amount_other_charges')
    # def _amount_all(self):
    #     """
    #     Compute the total amounts of the SO.
    #     """
    #     for order in self:
    #         amount_untaxed = amount_tax = 0.0
    #         for line in order.order_line:
    #             amount_untaxed += line.price_subtotal
    #             amount_tax += line.price_tax
    #         order.update({
    #             'amount_untaxed': amount_untaxed,
    #             'amount_tax': amount_tax,
    #             'amount_total': amount_untaxed + amount_tax + order.amount_other_charges,
    #         })

    other_charge_ids = fields.One2many('sale.other.charges', 'sale_id', copy=True)
    amount_other_charges = fields.Monetary('Other Charges', compute='compute_other_charges')
    currency_rate = fields.Float("Currency Rate", store=True, digits=(12, 6), readonly=False,
                                 help='The rate of the currency to the currency of rate 1 applicable at the date of the order')

    # @api.depends('pricelist_id', 'date_order', 'company_id')
    # def _compute_currency_rate(self):
    #     for order in self:

    transaction_type_id = fields.Many2one('transaction.type', 'Transaction Type', tracking=True)
    shipping_terms_id = fields.Many2one('shipping.terms', 'Shipping Terms')
    transaction_number = fields.Char('Transaction Number')
    hidden_charges = fields.Float('Hidden Charges')
    transport_charges = fields.Float('Transport Charges')
    galv_test_charges = fields.Float('Galv & Test Charges')

    sales_coordinator = fields.Many2one('res.users', 'Sales Coordinator')
    prepared_by_id = fields.Many2one('res.users', default=lambda self: self.env.user, string='Prepared By')

    quotation_id = fields.Many2one('sale.quotation', 'Sales Quotation')
    client_po_id = fields.Many2one('client.purchase.order', 'Client PO')
    salespersons_ids = fields.Many2many('res.users', default=lambda self: self.env.user)

    # currency_rate = fields.Float("Currency Rate", default=1.00)
    currency_id = fields.Many2one("res.currency", string="Currency", required=True, copy=True)
    report_currency_id = fields.Many2one("res.currency", string="Currency In Report", required=True, readonly=False,
                                         default=lambda self: self.env.company.currency_id.id)
    partner_id = fields.Many2one(
        'res.partner', string='Customer', readonly=True,
        states={'draft': [('readonly', False)], 'sent': [('readonly', False)]},
        required=True, change_default=True, index=True, tracking=1,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id),('approved','=',True)]", )
    narration = fields.Char('Narr')
    local_po = fields.Char('LPO')
    date_issue = fields.Date(string='Issue Date')
    rev = fields.Char('Rev')
    issue = fields.Char('Issue')
    apporved_by = fields.Many2one('res.users', string='Approved By', index=True)
    approved_2_by = fields.Many2one('res.users', string='Approved By', index=True)
    approved_3_by = fields.Many2one('res.users', string='Approved By', index=True)

    property_stock_production = fields.Many2one('stock.location', "Production Location")
    property_stock_inventory = fields.Many2one('stock.location', "Inventory Location")

    delivery_status = fields.Selection([('new', 'New'), ('partial', 'Partial'), ('done', 'Done')],
                                       string='Delivery Status', compute='comp_del_status')
    store_tot = fields.Char()

    state = fields.Selection([
        ('draft', 'Quotation'),
        ('sent', 'Quotation Sent'),
        ('aprv_cordinator', 'Sale Coordinator Approved'),
        ('aprv_saleman', 'Salesman Approved'),
        ('sale', 'Sales Order'),
        ('done', 'Locked'),
        ('cancel', 'Cancelled'),
    ], string='Status', readonly=True, copy=False, index=True, tracking=3, default='draft')

    @api.onchange('user_id')
    def onchange_get_user_ids(self):
        for order in self:
            order.salespersons_ids = [order.user_id.id]

    def action_coordinator_approve(self):
        for line in self.order_line:
            if line.stock_boe_qty <= 0:
                raise UserError(
                    _('Not enough stock for product %s in BOE %s!') % (line.product_id.name, line.stock_boe_id.name))

        if self.env.user == self.sales_coordinator or self.env.user.has_group('sales_team.group_sale_manager'):
            self.state = "aprv_cordinator"
            activity_type = self.env.ref('arrow_sales.sale_order_approval')
            res_id = self.id
            res_model = 'sale.order'
            activitie = self.env['mail.activity'].search(
                [('activity_type_id', '=', activity_type.id), ('res_model', '=', res_model), ('res_id', '=', res_id),
                 ('user_id', '=', self.sales_coordinator.id)])
            for act in activitie:
                act.action_feedback()
            note = _(
                'Please approve the sale order "%(mag)s"',
                mag=self.name)
            for user in self.salespersons_ids:
                data = self.sudo().activity_schedule('arrow_sales.sale_order_approval_1', note=note, user_id=user.id)
        else:
            raise ValidationError(_('Only Sale Coordinator/Admin can Approve'))

    def action_salesman_approve(self):
        if self.state != 'aprv_cordinator':
            raise ValidationError(_('Need Sale Coordinator Approval'))
        else:
            if self.env.user.id in self.salespersons_ids.ids or self.env.user.has_group(
                    'sales_team.group_sale_manager'):
                activity_type = self.env.ref('arrow_sales.sale_order_approval_1')
                res_id = self.id
                res_model = 'sale.order'
                self.state = "aprv_saleman"
                activitie = self.env['mail.activity'].search(
                    [('activity_type_id', '=', activity_type.id), ('res_model', '=', res_model),
                     ('res_id', '=', res_id), ('user_id', '!=', self.env.user.id)])
                for act in activitie:
                    act.unlink()
                activitie = self.env['mail.activity'].search(
                    [('activity_type_id', '=', activity_type.id), ('res_model', '=', res_model),
                     ('res_id', '=', res_id), ('user_id', '=', self.env.user.id)])
                for act in activitie:
                    act.action_feedback()
            else:
                raise ValidationError(_('Only Sales approvers can Approval'))

    @api.model
    def create(self, vals):
        if vals.get('transaction_type_id'):
            transaction_type = self.env['transaction.type'].browse(
                vals.get('transaction_type_id'))
            if transaction_type.sequence_id:
                vals['transaction_number'] = transaction_type.sequence_id.next_by_id()
            # if vals.get('name', 'New') == 'New':
            #     if transaction_type.local_check:
            #         sequence_code = 'local.sale.orders'
            #         vals['name'] = self.env['ir.sequence'].next_by_code(sequence_code)
            #     if transaction_type.export_check:
            #         sequence_code = 'export.sale.orders'
            #         vals['name'] = self.env['ir.sequence'].next_by_code(sequence_code)
        res = super(SaleOrder, self).create(vals)
        if res.sales_coordinator:
            note = _(
                'Please approve the sale order "%(mag)s"',
                mag=vals.get('name'))
            res.sudo().activity_schedule('arrow_sales.sale_order_approval', note=note, user_id=res.sales_coordinator.id)
        return res

    def comp_del_status(self):
        for record in self:
            qty_sum = sum(line.product_uom_qty for line in record.order_line)
            del_sum = sum(line.qty_delivered for line in record.order_line)
            if del_sum == 0:
                record.delivery_status = "new"
            elif qty_sum > del_sum:
                record.delivery_status = "partial"
            else:
                record.delivery_status = "done"

    def _create_invoices(self, grouped=False, final=False):
        """
        Create the invoice associated to the SO.
        :param grouped: if True, invoices are grouped by SO id. If False, invoices are grouped by
                        (partner_invoice_id, currency)
        :param final: if True, refunds will be generated if necessary
        :returns: list of created invoices
        """
        precision = self.env['decimal.precision'].precision_get('Product Unit of Measure')
        self = self.with_context(override_currency_rate=self.currency_rate)

        # 1) Create invoices.
        invoice_vals_list = []
        for order in self:
            pending_section = None

            # Invoice values.
            invoice_vals = order._prepare_invoice()
            invoice_vals['currency_rate'] = order.currency_rate
            invoice_vals['manual_currency_rate_active'] = True
            invoice_vals['manual_currency_rate'] = order.currency_rate

            # Invoice line values (keep only necessary sections).
            for line in order.order_line:
                if line.display_type == 'line_section':
                    pending_section = line
                    continue
                if float_is_zero(line.qty_to_invoice, precision_digits=precision):
                    continue
                if line.qty_to_invoice > 0 or (line.qty_to_invoice < 0 and final):
                    if pending_section:
                        invoice_vals['invoice_line_ids'].append((0, 0, pending_section._prepare_invoice_line()))
                        pending_section = None
                    invoice_vals['invoice_line_ids'].append((0, 0, line._prepare_invoice_line()))
            if order.other_charge_ids:
                for other_charge in order.other_charge_ids:
                    if not other_charge.move_line_id:
                        other_charges = {

                            'other_charge_id': other_charge.other_charge_id.id,
                            'account_id': other_charge.account_id.id,
                            'based_on': other_charge.based_on,
                            'amt_rate': other_charge.amt_rate,
                            'amount': other_charge.amount

                        }
                        move_other_charge_id = self.env['sale.other.charges'].create(other_charges)
                        invoice_vals['other_charge_ids'] = [(6, 0, [move_other_charge_id.id])]
                        other_charges = {
                            'sequence': False,
                            'name': other_charge.other_charge_id.name,
                            'product_id': other_charge.other_charge_id.product_id.id,
                            'product_uom_id': other_charge.other_charge_id.uom.id,
                            'quantity': 1,
                            'discount': 0,
                            'price_unit': move_other_charge_id.amount,
                            'tax_ids': [(6, 0, [])],
                            'analytic_account_id': self.analytic_account_id.id,
                            'analytic_tag_ids': [(6, 0, [])],
                            'sale_line_ids': False,
                            'is_other_charge': True,
                            'other_charge_line_id': move_other_charge_id.id
                        }

                        invoice_vals['invoice_line_ids'].append((0, 0, other_charges))

            if not invoice_vals['invoice_line_ids']:
                raise UserError(
                    _(
                        'There is no invoiceable line. If a product has a Delivered quantities invoicing policy, please make sure that a quantity has been delivered.'))

            invoice_vals_list.append(invoice_vals)

        if not invoice_vals_list:
            raise UserError(_(
                'There is no invoiceable line. If a product has a Delivered quantities invoicing policy, please make sure that a quantity has been delivered.'))

        # 2) Manage 'grouped' parameter: group by (partner_id, currency_id).
        if not grouped:
            new_invoice_vals_list = []
            for grouping_keys, invoices in groupby(invoice_vals_list,
                                                   key=lambda x: (x.get('partner_id'), x.get('currency_id'))):
                origins = set()
                payment_refs = set()
                refs = set()
                ref_invoice_vals = None
                for invoice_vals in invoices:
                    if not ref_invoice_vals:
                        ref_invoice_vals = invoice_vals
                    else:
                        ref_invoice_vals['invoice_line_ids'] += invoice_vals['invoice_line_ids']
                    origins.add(invoice_vals['invoice_origin'])
                    payment_refs.add(invoice_vals['payment_reference'])
                    refs.add(invoice_vals['ref'])
                ref_invoice_vals.update({
                    'ref': ', '.join(refs),
                    'invoice_origin': ', '.join(origins),
                    'payment_reference': len(payment_refs) == 1 and payment_refs.pop() or False,
                })
                new_invoice_vals_list.append(ref_invoice_vals)
            invoice_vals_list = new_invoice_vals_list

        # 3) Manage 'final' parameter: transform out_invoice to out_refund if negative.
        out_invoice_vals_list = []
        refund_invoice_vals_list = []
        if final:
            for invoice_vals in invoice_vals_list:
                if sum(l[2]['quantity'] * l[2]['price_unit'] for l in invoice_vals['invoice_line_ids']) < 0:
                    for l in invoice_vals['invoice_line_ids']:
                        l[2]['quantity'] = -l[2]['quantity']
                    invoice_vals['type'] = 'out_refund'
                    refund_invoice_vals_list.append(invoice_vals)
                else:
                    out_invoice_vals_list.append(invoice_vals)
        else:
            out_invoice_vals_list = invoice_vals_list

        if invoice_vals['move_type'] in self.env['account.move'].get_outbound_types():
            invoice_bank_id = self.partner_id.bank_ids[:1]
        else:
            invoice_bank_id = self.company_id.partner_id.bank_ids[:1]

        invoice_vals['partner_bank_id'] = invoice_bank_id

        # Create invoices.
        moves = self.env['account.move'].with_context(default_type='out_invoice').create(out_invoice_vals_list)
        moves += self.env['account.move'].with_context(default_type='out_refund').create(refund_invoice_vals_list)
        for move in moves:
            move.message_post_with_view('mail.message_origin_link',
                                        values={'self': move, 'origin': move.line_ids.mapped('sale_line_ids.order_id')},
                                        subtype_id=self.env.ref('mail.mt_note').id
                                        )
        return moves

    def action_confirm(self):
        if self.state != 'aprv_saleman':
            raise ValidationError(_('Need Approval Before Confirmation'))
        for rec in self.order_line:
            if rec.stock_boe_qty <= 0:
                raise UserError(
                    _('Not enough stock for product %s in BOE %s!') % (rec.product_id.name, rec.stock_boe_id.name))
        for rec in self.order_line:
            print("rec.stock_boe_i", rec.stock_boe_id)
            for l in rec.stock_boe_id.all_stock:
                print("88888888888888",  l.qty_done)
            add_qty = sum(li.qty_done for li in rec.stock_boe_id.all_stock if
                          li.location_dest_id.usage == 'internal' and li.state != 'cancel')
            # diff_qty = sum(li.qty_done for li in rec.all_stock if
            # li.location_dest_id.usage in ('customer', 'supplier', 'inventory') and li.state == 'done')
            out_qty = 0
            for li in rec.stock_boe_id.all_stock:
                if li.location_dest_id.usage != 'internal' and li.state != 'cancel':
                    if li.qty_done == 0 and li.move_id.picking_id.state not in ['done', 'cancel']:
                        out_qty += li.product_uom_qty
                    else:
                        out_qty += li.qty_done
            avail = add_qty - out_qty
            if avail < rec.product_uom_qty:
                raise UserError(
                    _('Not enough stock for product %s in BOE %s!') % (rec.product_id.name, rec.stock_boe_id.name))
        activity_type = self.env.ref('arrow_sales.sale_order_approval_1')
        res_id = self.id
        res_model = 'sale.order'
        activitie = self.env['mail.activity'].search(
            [('activity_type_id', '=', activity_type.id), ('res_model', '=', res_model),
             ('res_id', '=', res_id)])
        for act in activitie:
            act.unlink()
        if self._get_forbidden_state_confirm() & set(self.mapped('state')):
            raise UserError(_(
                'It is not allowed to confirm an order in the following states: %s'
            ) % (', '.join(self._get_forbidden_state_confirm())))

        for order in self.filtered(lambda order: order.partner_id not in order.message_partner_ids):
            order.message_subscribe([order.partner_id.id])
        self.write({
            'state': 'sale',
            'date_order': fields.Datetime.now()
        })
        for line in self.order_line:
            if not line.stock_boe_id:
                raise UserError(_('Please Add BOE In LINE'))
            line.original_qty = line.product_uom_qty

        if self.quotation_id:
            reservation = self.env['stock.reservation'].search(
                [('quotation_id', '=', self.quotation_id.id), ('state', '=', 'confirm')])
            if reservation:
                move_lines = reservation.picking_ids.mapped('move_lines')
                products = self.order_line.mapped('product_id')
                for line in move_lines:
                    if line.product_id in products:
                        line._do_unreserve()

        self._action_confirm()
        if self.env.user.has_group('sale.group_auto_done_setting'):
            self.action_done()

        for picking in self.picking_ids:
            picking.payment_term_id = self.payment_term_id.id
            picking.currency_id = self.currency_id.id
            picking.shipping_terms_id = self.shipping_terms_id.id
            picking.transaction_type_id = self.transaction_type_id.id

        for order in self.order_line:
            move = self.env['stock.move'].search([('sale_line_id', '=', order.id)])
            move.price_unit_store = order.price_unit
            move.cpo_sequence = order.cpo_sequence

        return True

    @api.onchange('currency_rate')
    def onchange_currency_rate(self):
        for order in self:
            if order.currency_rate:
                order.update({'amount_total': order.amount_total * order.currency_rate})

    # @api.onchange('currency_id')
    # def onchange_currency_id(self):
    #     for order in self:
    #         if order.currency_id:
    #             order.currency_rate = self.env['res.currency']._get_conversion_rate(order.company_id.currency_id,
    #                                                                                 order.currency_id, order.company_id,
    #                                                                                 order.date_order)

    @api.onchange('quotation_id')
    def _onchange_quotation_id(self):

        # if self.client_po_id and self.quotation_id.client_po_id != self.client_po_id :
        # if not self.quotation_id:
        #     self.order_line = False
        self.order_line = False
        self.other_charge_ids = False
        if len(self.quotation_id) != 0:
            self.partner_id = self.quotation_id.partner_id.id
            self.pricelist_id = self.quotation_id.pricelist_id.id
            self.currency_id = self.quotation_id.currency_id
            self.currency_rate = self.quotation_id.currency_rate
            order_lines = []
            other_charges = []
            self.order_line = False
            self.other_charge_ids = False
            for line in self.quotation_id.quotation_line:
                if line.product_id:
                    quotation_line_values = {
                        'product_id': line.product_id.id,
                        'cpo_sequence': line.cpo_sequence,
                        'product_uom_qty': line.product_uom_qty,
                        'price_unit': line.price_unit,
                        'product_uom': line.product_uom.id,
                        'name': line.name,
                        'tax_id': line.tax_id.ids,

                    }
                    order_lines.append((0, 0, quotation_line_values))
            # self.other_charge_ids = False

            for line in self.quotation_id.other_charge_ids:
                other_charge_line_values = {
                    'other_charge_id': line.other_charge_id.id,
                    'account_id': line.account_id,
                    'based_on': line.based_on,
                    'amt_rate': line.amt_rate,

                }
                other_charges.append((0, 0, other_charge_line_values))

            self.order_line = order_lines
            self.other_charge_ids = other_charges

    @api.onchange('client_po_id')
    def _onchange_client_po_id(self):

        # if not self.client_po_id:
        #     self.order_line = False

        if len(self.client_po_id) != 0:
            self.partner_id = self.client_po_id.partner_id.id
            self.pricelist_id = self.client_po_id.pricelist_id.id
            self.currency_id = self.client_po_id.currency_id
            order_lines = []
            self.order_line = False
            self.other_charge_ids = False
            other_charges = []
            for line in self.client_po_id.purchase_line:
                if line.product_id:
                    quotation_line_values = {
                        'quotation_id': self.quotation_id and self.quotation_id.id or False,
                        'product_id': line.product_id.id,
                        'cpo_sequence': line.sequence,
                        'product_uom_qty': line.product_uom_qty,
                        'price_unit': line.price_unit,
                        'product_uom': line.product_uom.id,
                        'name': line.name,
                        'tax_id': line.tax_id.ids,

                    }
                    order_lines.append((0, 0, quotation_line_values))
            self.order_line = order_lines

    def write(self, values):
        # Add code here
        if values.get('user_id'):
            note = _(
                'Please approve the sale order "%(mag)s"',
                mag=self.name)
            self.sudo().activity_schedule('arrow_sales.sale_order_approval', note=note, user_id=values.get('user_id'))
        if values.get('sales_coordinator'):
            note = _(
                'Please approve the sale order "%(mag)s"',
                mag=self.name)
            self.sudo().activity_schedule('arrow_sales.sale_order_approval', note=note,
                                          user_id=values.get('sales_coordinator'))
        if values.get('transaction_type_id'):
            transaction_type = self.env['transaction.type'].browse(
                values.get('transaction_type_id'))
            if transaction_type.sequence_id:
                values['transaction_number'] = transaction_type.sequence_id.next_by_id()
        for rec in self.order_line:
            total_reserved = 0
            all_stock = self.env['stock.move.line'].search(
                [('product_id', '=', rec.product_id.id), ('stock_boe_id', '=', rec.stock_boe_id.id),
                 ('state', '=', 'assigned')])
            reserved_quantity = sum(all_stock.mapped('product_uom_qty'))
            sale_order_line = self.env['sale.order.line'].search(
                [('order_id.state', 'in', ['draft', 'sent', 'aprv_cordinator', 'aprv_saleman']),
                 ('product_id', '=', rec.product_id.id)])
            sale_order_quantity = sum(sale_order_line.mapped('product_uom_qty'))
            total_reserved = reserved_quantity + sale_order_quantity
            # if rec.stock_boe_id:
            #     boe_quantity = int(rec.stock_boe_id.quantity) - int(total_reserved)
            #     if rec.product_uom_qty > boe_quantity:
            #         raise UserError(
            #             _('Not enough stock for product %s in BOE %s!') % (rec.product_id.name, rec.stock_boe_id.name))

        return super(SaleOrder, self).write(values)


class ShippingTerms(models.Model):
    _name = 'shipping.terms'

    name = fields.Char('Name', required=True)


class TransactionType(models.Model):
    _name = 'transaction.type'

    name = fields.Char('Name', required=True)
    sequence_id = fields.Many2one('ir.sequence', 'Sequence', readonly=True)
    sequence_code = fields.Char('Sequence Code', required=True)
    export_check = fields.Boolean('Export', default=False)
    local_check = fields.Boolean('Local', default=False)
    journal_id = fields.Many2one('account.journal')
    type = fields.Selection([('sale', 'Sale'), ('purchase', 'Purchase')], default='sale')

    @api.constrains("export_check", "local_check")
    def check_type(self):
        if self.export_check and self.local_check:
            raise UserError('Transaction type can not set both export and local')

    @api.model
    def create(self, vals):
        if vals.get('sequence_code'):
            sequence = self.env['ir.sequence'].create({
                'name': _('Sequence') + ' ' + vals['sequence_code'],
                'padding': 5,
                'prefix': vals['sequence_code'],

            })
            vals['sequence_id'] = sequence.id

        res = super(TransactionType, self).create(vals)
        return res


class SaleOtherCharges(models.Model):
    _name = 'sale.other.charges'

    def get_move_line(self):
        for other_charge in self:
            move_line = self.env['account.move.line'].search([('other_charge_line_id', '=', other_charge.id)])
            if move_line:
                other_charge.move_line_id = move_line[0].id
            else:
                other_charge.move_line_id = False

    based_on = fields.Selection([('percent', 'Percent'), ('amount', 'Amount')], default='amount', string='Based On')
    amt_rate = fields.Float('Rate')

    other_charge_id = fields.Many2one('other.charges', 'Other Charges')
    name = fields.Char(related='other_charge_id.name')
    sale_id = fields.Many2one('sale.order')
    quotation_id = fields.Many2one('sale.quotation')
    cpo_id = fields.Many2one('client.purchase.order')
    currency_id = fields.Many2one('res.currency', 'Currency')
    account_id = fields.Many2one('account.account', 'Account', related='other_charge_id.account_id')
    amount = fields.Monetary('Amount', compute='comp_amt', store=True)
    purchase_id = fields.Many2one('purchase.order', 'Purchase')
    invoice_id = fields.Many2one('account.move', 'Invoice')
    move_line_id = fields.Many2one('account.move.line', compute='get_move_line')

    line_ids = fields.One2many('account.move.line', 'other_charge_line_id', string='Lines')

    customs_duty = fields.Boolean('Customs Duty', related='other_charge_id.customs_duty')

    @api.depends('sale_id.order_line', 'sale_id.transaction_type_id', 'quotation_id.quotation_line',
                 'quotation_id.transaction_type_id',
                 'purchase_id.order_line', 'purchase_id.transaction_type_id', 'cpo_id.purchase_line',
                 'cpo_id.transaction_type_id',
                 'based_on', 'amt_rate', )
    def comp_amt(self):
        for rec in self:
            if rec.invoice_id and rec.invoice_id.manual_currency_rate_active:
                self = self.with_context(override_currency_rate=rec.invoice_id.manual_currency_rate)
            if rec.based_on == 'amount':
                rec.amount = rec.amt_rate
            else:
                if rec.invoice_id:
                    if rec.invoice_id.sale_id:
                        if rec.customs_duty == False:
                            discounted_rate = sum(order.price_subtotal for order in rec.invoice_id.sale_id.order_line)
                            amt = discounted_rate * (rec.amt_rate / 100)
                            rec.amount = amt

                        elif rec.customs_duty == True:
                            if rec.invoice_id.sale_id.transaction_type_id.export_check == False:
                                discounted_rate = sum(
                                    order.price_subtotal for order in rec.invoice_id.sale_id.order_line)
                                amt = discounted_rate * (rec.amt_rate / 100)
                                rec.amount = amt

                            if rec.invoice_id.sale_id.transaction_type_id.export_check == True:
                                other_charges_sum = sum(each.amount for each in self.env['sale.other.charges'].search(
                                    [('sale_id', '=', rec.invoice_id.sale_id.id), ('customs_duty', '=', False)]))
                                discounted_sum = sum(
                                    order.price_subtotal for order in rec.invoice_id.sale_id.order_line)
                                discounted_rate = discounted_sum + other_charges_sum
                                rec.amount = discounted_rate * (rec.amt_rate / 100)

                    if rec.invoice_id.purchase_id:
                        if rec.customs_duty == False:
                            discounted_rate = sum(
                                order.price_subtotal for order in rec.invoice_id.purchase_id.order_line)
                            amt = discounted_rate * (rec.amt_rate / 100)
                            rec.amount = amt

                        elif rec.customs_duty == True:
                            if rec.invoice_id.purchase_id.transaction_type_id.export_check == False:
                                discounted_rate = sum(
                                    order.price_subtotal for order in rec.invoice_id.purchase_id.order_line)
                                amt = discounted_rate * (rec.amt_rate / 100)
                                rec.amount = amt

                            if rec.invoice_id.purchase_id.transaction_type_id.export_check == True:
                                other_charges_sum = sum(each.amount for each in self.env['sale.other.charges'].search(
                                    [('purchase_id', '=', rec.invoice_id.purchase_id.id),
                                     ('customs_duty', '=', False)]))
                                discounted_sum = sum(
                                    order.price_subtotal for order in rec.invoice_id.purchase_id.order_line)
                                discounted_rate = discounted_sum + other_charges_sum
                                rec.amount = discounted_rate * (rec.amt_rate / 100)

                                # discounted_rate = rec.invoice_id.amount_wo_other_charges
                    # amt = discounted_rate * (rec.amt_rate / 100)
                    # rec.amount = amt

                elif rec.sale_id:
                    if rec.customs_duty == False:
                        discounted_rate = sum(order.price_subtotal for order in rec.sale_id.order_line)
                        amt = discounted_rate * (rec.amt_rate / 100)
                        rec.amount = amt

                    elif rec.customs_duty == True:
                        if rec.sale_id.transaction_type_id.export_check == False:
                            discounted_rate = sum(order.price_subtotal for order in rec.sale_id.order_line)
                            amt = discounted_rate * (rec.amt_rate / 100)
                            rec.amount = amt

                        if rec.sale_id.transaction_type_id.export_check == True:
                            other_charges_sum = sum(each.amount for each in self.env['sale.other.charges'].search(
                                [('sale_id', '=', rec.sale_id.id), ('customs_duty', '=', False)]))
                            discounted_sum = sum(order.price_subtotal for order in rec.sale_id.order_line)
                            discounted_rate = discounted_sum + other_charges_sum
                            rec.amount = discounted_rate * (rec.amt_rate / 100)

                    # amt = discounted_rate * (rec.amt_rate / 100)
                    # rec.amount = amt
                elif rec.quotation_id:
                    if rec.customs_duty == False:
                        discounted_rate = sum(order.price_subtotal for order in rec.quotation_id.quotation_line)
                        amt = discounted_rate * (rec.amt_rate / 100)
                        rec.amount = amt

                    elif rec.customs_duty == True:
                        if rec.quotation_id.transaction_type_id.export_check == False:
                            discounted_rate = sum(order.price_subtotal for order in rec.quotation_id.quotation_line)
                            amt = discounted_rate * (rec.amt_rate / 100)
                            rec.amount = amt

                        if rec.quotation_id.transaction_type_id.export_check == True:
                            other_charges_sum = sum(each.amount for each in self.env['sale.other.charges'].search(
                                [('quotation_id', '=', rec.quotation_id.id), ('customs_duty', '=', False)]))
                            discounted_sum = sum(order.price_subtotal for order in rec.quotation_id.quotation_line)
                            discounted_rate = discounted_sum + other_charges_sum
                            rec.amount = discounted_rate * (rec.amt_rate / 100)

                    # discounted_rate = rec.quotation_id.amount_untaxed
                    # amt = discounted_rate * (rec.amt_rate / 100)
                    # rec.amount = amt
                elif rec.purchase_id:
                    if rec.customs_duty == False:
                        discounted_rate = sum(order.price_subtotal for order in rec.purchase_id.order_line)
                        amt = discounted_rate * (rec.amt_rate / 100)
                        rec.amount = amt

                    elif rec.customs_duty == True:
                        if rec.purchase_id.transaction_type_id.export_check == False:
                            discounted_rate = sum(order.price_subtotal for order in rec.purchase_id.order_line)
                            amt = discounted_rate * (rec.amt_rate / 100)
                            rec.amount = amt

                        if rec.purchase_id.transaction_type_id.export_check == True:
                            other_charges_sum = sum(each.amount for each in self.env['sale.other.charges'].search(
                                [('purchase_id', '=', rec.purchase_id.id), ('customs_duty', '=', False)]))
                            discounted_sum = sum(order.price_subtotal for order in rec.purchase_id.order_line)
                            discounted_rate = discounted_sum + other_charges_sum
                            rec.amount = discounted_rate * (rec.amt_rate / 100)

                    # discounted_rate = rec.purchase_id.amount_untaxed
                    # amt = discounted_rate * (rec.amt_rate / 100)
                    # rec.amount = amt

                elif rec.cpo_id:
                    if rec.customs_duty == False:
                        discounted_rate = sum(order.price_subtotal for order in rec.cpo_id.purchase_line)
                        amt = discounted_rate * (rec.amt_rate / 100)
                        rec.amount = amt

                    elif rec.customs_duty == True:
                        if rec.cpo_id.transaction_type_id.export_check == False:
                            discounted_rate = sum(order.price_subtotal for order in rec.cpo_id.purchase_line)
                            amt = discounted_rate * (rec.amt_rate / 100)
                            rec.amount = amt

                        if rec.cpo_id.transaction_type_id.export_check == True:
                            other_charges_sum = sum(each.amount for each in self.env['sale.other.charges'].search(
                                [('cpo_id', '=', rec.cpo_id.id), ('customs_duty', '=', False)]))
                            discounted_sum = sum(order.price_subtotal for order in rec.cpo_id.purchase_line)
                            discounted_rate = discounted_sum + other_charges_sum
                            rec.amount = discounted_rate * (rec.amt_rate / 100)

                    # discounted_rate = rec.cpo_id.amount_untaxed
                    # amt = discounted_rate * (rec.amt_rate / 100)
                    # rec.amount = amt


    def unlink(self):
        inv = self.invoice_id
        res = super(SaleOtherCharges, self).unlink()
        inv._recompute_dynamic_lines()
        return res
    def write(self, vals):
        res = super(SaleOtherCharges, self).write(vals)
        for rec in self:

            if vals.get('amt_rate'):
                inv_lines = self.env['account.move.line'].search(
                    [('move_id', '=', rec.invoice_id.id), ('other_charge_line_id', '=', rec.id)])
                if rec.invoice_id:
                    if inv_lines:
                        inv_lines.price_unit = rec.amount

                    if rec.invoice_id.currency_id != rec.env.company.currency_id:
                        price_unit = rec.invoice_id.currency_id.with_context(
                            override_currency_rate=rec.invoice_id.manual_currency_rate)._convert(
                            rec.amount, rec.env.company.currency_id, rec.env.company, date.today())
                    else:
                        price_unit = rec.amount
                    if rec.invoice_id.move_type == 'in_invoice':
                        inv_lines.debit = price_unit
                        inv_lines.credit = 0.0

                        if rec.invoice_id.currency_id != rec.env.company.currency_id:
                            inv_lines.currency_id = rec.invoice_id.currency_id.id
                            inv_lines.amount_currency = rec.amount

                    elif rec.invoice_id.move_type == 'out_invoice':
                        inv_lines.credit = price_unit
                        inv_lines.debit = 0.0

                        if rec.invoice_id.currency_id != rec.env.company.currency_id:
                            inv_lines.currency_id = rec.invoice_id.currency_id.id
                            inv_lines.amount_currency = -(rec.amount)

            if vals.get('other_charge_id'):
                inv_lines = self.env['account.move.line'].search(
                    [('move_id', '=', rec.invoice_id.id), ('other_charge_line_id', '=', rec.id)])
                if inv_lines:
                    inv_lines.name = rec.name
                    # inv_lines.product_id = rec.other_charge_id.product_id.id
                    inv_lines.account_id = rec.account_id.id
                    # inv_lines.product_uom_id = rec.other_charge_id.uom.id
            if rec.invoice_id:
                rec.invoice_id._recompute_dynamic_lines()
        return res

    @api.model
    def create(self, vals):
        res = super(SaleOtherCharges, self).create(vals)
        inv_lines = self.env['account.move.line'].search(
            [('move_id', '=', res.invoice_id.id), ('other_charge_line_id', '=', res.id)])
        if not inv_lines and res.invoice_id:
            if res.invoice_id.manual_currency_rate_active:
                res.invoice_id = res.invoice_id.with_context(override_currency_rate=res.invoice_id.manual_currency_rate)

            if res.invoice_id.currency_id != self.env.company.currency_id:
                price_unit = res.invoice_id.currency_id.with_context(
                    override_currency_rate=res.invoice_id.manual_currency_rate)._convert(
                    res.amount, self.env.company.currency_id, self.env.company, date.today())
            else:
                price_unit = res.amount
            other_charges = {
                'sequence': False,
                'name': res.name,
                # 'product_id': res.other_charge_id.product_id.id,
                # 'product_uom_id': res.other_charge_id.uom.id,
                'account_id': res.account_id.id,
                'quantity': 1,
                'discount': 0,
                'price_unit': res.amount,
                'tax_ids': [(6, 0, [])],
                'analytic_tag_ids': [(6, 0, [])],
                'sale_line_ids': False,
                'is_other_charge': True,
                'other_charge_line_id': res.id,
                'move_id': res.invoice_id.id
            }
            if res.invoice_id.move_type == 'in_invoice':
                other_charges['debit'] = price_unit
                other_charges['credit'] = 0.0

                if res.invoice_id.currency_id != self.env.company.currency_id:
                    other_charges['currency_id'] = res.invoice_id.currency_id.id
                    other_charges['amount_currency'] = res.amount


            elif res.invoice_id.move_type == 'out_invoice':
                other_charges['credit'] = price_unit
                other_charges['debit'] = 0.0

                if res.invoice_id.currency_id != self.env.company.currency_id:
                    other_charges['currency_id'] = res.invoice_id.currency_id.id
                    other_charges['amount_currency'] = -(res.amount)

            move_line_id = self.env['account.move.line'].create(other_charges)
            res.invoice_id._recompute_dynamic_lines()
        return res

    def _prepare_account_move_line(self, move):
        self.ensure_one()
        if move:
            other_charges = {

                'other_charge_id': self.other_charge_id.id,
                'account_id': self.account_id.id,
                'amount': self.amount

            }

            move.write({'other_charge_ids': [(0, 0, other_charges)]})

        if self.currency_id == move.company_id.currency_id:
            currency = False
        else:
            currency = move.currency_id

        return {
            'name': self.other_charge_id.name,
            'move_id': move.id,
            'currency_id': currency and currency.id or False,
            'purchase_line_id': False,
            'date_maturity': move.invoice_date_due,
            'product_uom_id': self.other_charge_id.uom.id,
            'product_id': self.other_charge_id.product_id.id,
            'price_unit': self.amount,
            'quantity': 1,
            'partner_id': move.partner_id.id,
            'is_other_charge': True,
            'exclude_from_invoice_tab': True,
            'other_charge_line_id': self.id
        }

    # def unlink(self):
    #     aml = self.env['account.move.line'].search(
    #         [('move_id', '=', self.invoice_id.id), ('other_charge_line_id', '=', self.id)])
    #     if aml:
    #         for inv_lines in aml:
    #             inv_lines.credit = inv_lines.credit - self.amount
    #             debit_val = inv_lines.move_id.line_ids.filtered(lambda r: r.debit > 0)
    #             debit_val.amount_residual_currency = debit_val.amount_residual_currency - self.amount
    #             debit_val.debit = debit_val.debit - self.amount
    #             inv_lines.move_id._compute_amount()
    #             debit_val._onchange_balance()
    #     return super(SaleOtherCharges, self).unlink()


class OtherCharges(models.Model):
    _name = 'other.charges'
    _check_company_auto = True

    name = fields.Char('Name')
    account_id = fields.Many2one('account.account', 'Account', company_dependent=True)
    company_id = fields.Many2one('res.company', string='Company', required=True, readonly=True,
                                 default=lambda self: self.env.user.company_id)
    discount = fields.Boolean('Discount', default=False)
    product_id = fields.Many2one('product.product', 'Product')
    uom = fields.Many2one('uom.uom', 'Unit')
    customs_duty = fields.Boolean('Customs Duty', default=False)

    @api.model
    def create(self, vals):
        product_id = self.env['product.product'].create(
            {'sale_ok': False, 'purchase_ok': False, 'name': vals.get("name"),
             'property_account_income_id': vals.get('account_id'),
             'property_account_expense_id': vals.get('account_id')})
        if product_id:
            vals.update({'product_id': product_id.id})
        res = super(OtherCharges, self).create(vals)
        return res


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    property_stock_production = fields.Many2one('stock.location', "Production Location", related='')
    property_stock_inventory = fields.Many2one('stock.location', "Inventory Location")
    remaining_product_uom_qty = fields.Float('Remaining Qty', compute='_get_qties_inherit_sales')
    cancelled_qty = fields.Float('Cancelled Qty', copy=True)
    cpo_sequence = fields.Char(string='Client PO Sequence')
    sequence_ref = fields.Integer('Sequence No.', compute="_sequence_ref", default=10)
    original_qty = fields.Float(
        string='Original Qty',
        required=False, readonly=1)
    quotation_line_id = fields.Many2one('sale.quotation.line', string='Sale Quotation Line')
    quotation_id = fields.Many2one('sale.quotation', string='Sale Quotation')
    remarks = fields.Text()

    @api.constrains('price_unit')
    def price_unit_change(self):
        if self.price_unit:
            self.quotation_line_id.price_unit = self.price_unit

    def _prepare_procurement_values(self, group_id=False):
        self.ensure_one()
        vals = super(SaleOrderLine, self)._prepare_procurement_values(group_id=group_id)
        vals.update({'boe_id': self.stock_boe_id.boe_id.id, 'stock_boe_id': self.stock_boe_id.id})
        return vals

    @api.onchange('product_uom', 'product_uom_qty')
    def product_uom_change(self):
        if not self.product_uom or not self.product_id:
            self.price_unit = 0.0

        if self.order_id.pricelist_id and self.order_id.partner_id:
            product = self.product_id.with_context(
                lang=self.order_id.partner_id.lang,
                partner=self.order_id.partner_id,
                quantity=self.product_uom_qty,
                date=self.order_id.date_order,
                pricelist=self.order_id.pricelist_id.id,
                uom=self.product_uom.id,
                fiscal_position=self.env.context.get('fiscal_position')
            )
            # self.price_unit = self.env['account.tax']._fix_tax_included_price_company(self._get_display_price(product),
            #                                                                           product.taxes_id, self.tax_id,
            #                                                                           self.company_id)

    @api.onchange('stock_boe_id', 'product_uom_qty')
    def onchange_stock_boe_id(self):
        # for line in self:
        #     if line.stock_boe_id:
        #         if line.stock_boe_id.quantity < line.product_uom_qty:
        #             line.stock_boe_id = False
        #             raise UserError('Not enough stock in BOE!')

        for rec in self:
            total_reserved = 0
            all_stock = self.env['stock.move.line'].search(
                [('product_id', '=', rec.product_id.id), ('stock_boe_id', '=', rec.stock_boe_id.id),
                 ('state', '=', 'assigned')])
            record_name = str(rec.id)
            record_id = False
            if 'NewId' in record_name:
                b = record_name.split('_')
                # if b:
                #     record_id = int(b[1])
            reserved_quantity = sum(all_stock.mapped('product_uom_qty'))
            sale_order_line = self.env['sale.order.line'].search(
                [('order_id.state', 'in', ['draft', 'sent', 'waiting']), ('stock_boe_id', '=', rec.stock_boe_id.id),
                 ('product_id', '=', rec.product_id.id), ('id', '!=', record_id)])
            sale_order_quantity = sum(sale_order_line.mapped('product_uom_qty'))

            if rec.stock_boe_id:
                boe_quantity = float(rec.stock_boe_id.available_qty) - float(total_reserved)
                if rec.product_uom_qty > boe_quantity:
                    raise UserError(
                        _('Not enough stock for product %s in BOE %s!') % (rec.product_id.name, rec.stock_boe_id.name))

    def write(self, vals):
        if vals.get('cpo_sequence'):
            stock_picking_ids = self.order_id.picking_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
            for line in stock_picking_ids.move_ids_without_package.filtered(
                    lambda m: m.product_id.id == self.product_id.id):
                line.cpo_sequence = vals.get('cpo_sequence')

            client_po_id = self.order_id.client_po_id
            if client_po_id:
                for line in client_po_id.purchase_line:
                    if line.product_id == self.product_id:
                        line.sequence = vals.get('cpo_sequence')
                        break
            sale_quot = self.order_id.quotation_id
            if sale_quot:
                for line in sale_quot.quotation_line:
                    if line.product_id == self.product_id:
                        line.cpo_sequence = vals.get('cpo_sequence')
                        break
        res = super(SaleOrderLine, self).write(vals)
        return res

    # @api.constrains('stock_boe_qty','stock_boe_id')
    # def _check_stock_boe_qty(self):
    #     for rec in self:
    #         if rec.stock_boe_qty <= 0:
    #             raise UserError(
    #                 _('Not enough stock for product %s in BOE %s!') % (rec.product_id.name, rec.stock_boe_id.name))

    @api.model
    def create(self, vals):
        res = super(SaleOrderLine, self).create(vals)
        stock_picking_ids = res.order_id.picking_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
        for line in stock_picking_ids.move_ids_without_package.filtered(
                lambda m: m.product_id.id == res.product_id.id):
            line.cpo_sequence = res.cpo_sequence
        return res

    def get_sale_order_line_multiline_description_sale(self, product):
        """ Compute a default multiline description for this sales order line.

        In most cases the product description is enough but sometimes we need to append information that only
        exists on the sale order line itself.
        e.g:
        - custom attributes and attributes that don't create variants, both introduced by the "product configurator"
        - in event_sale we need to know specifically the sales order line as well as the product to generate the name:
          the product is not sufficient because we also need to know the event_id and the event_ticket_id (both which belong to the sale order line).
        """
        return product.description

    @api.onchange('product_uom_qty')
    def _onchange_product_uom_qty(self):
        # When modifying a one2many, _origin doesn't guarantee that its values will be the ones
        # in database. Hence, we need to explicitly read them from there.
        if self._origin:
            product_uom_qty_origin = self._origin.read(["product_uom_qty"])[0]["product_uom_qty"]
        else:
            product_uom_qty_origin = 0

        if self.state == 'sale' and self.product_id.type in ['product',
                                                             'consu'] and self.product_uom_qty < product_uom_qty_origin:
            # Do not display this warning if the new quantity is below the delivered
            # one; the `write` will raise an `UserError` anyway.
            if self.product_uom_qty < self.qty_delivered:
                return {}
            warning_mess = {
                'title': _('Ordered quantity decreased!'),
                'message': _(
                    'You are decreasing the ordered quantity!'),
            }
            return {'warning': warning_mess}
        return {}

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

    @api.constrains('product_id', 'cpo_sequence')
    def _check_cpo_is_same(self):
        for rec in self:
            if rec.order_id and rec.product_id:
                cpo_sequence_list = list(set(self.search(
                    [('order_id', '=', rec.order_id.id), ('product_id', '=', rec.product_id.id)]).mapped(
                    'cpo_sequence')))
                cpo_product_list = self.search(
                    [('order_id', '=', rec.order_id.id), ('cpo_sequence', '=', rec.cpo_sequence)])
                product_list = self.search([('order_id', '=', rec.order_id.id), ('product_id', '=', rec.product_id.id)])
                # if len(product_list) != len(cpo_product_list):
                #     raise ValidationError(_("CPO Sequence should be different for different products"))

                if len(cpo_sequence_list) > 1:
                    raise ValidationError(_("CPO Sequence should be same for identical products"))

    @api.depends('stock_boe_id', 'product_uom_qty')
    def _get_cancelled_qties(self):
        for each in self:
            each.remaining_product_uom_qty = each.product_uom_qty - each.qty_delivered

    @api.depends('stock_boe_id', 'product_uom_qty')
    def _get_qties_inherit_sales(self):
        for each in self:
            each.remaining_product_uom_qty = each.product_uom_qty - each.qty_delivered

    @api.depends('product_id', 'price_unit')
    def compute_rate(self):
        for line in self:
            aed_currency_rate = self.env['res.currency'].search([('name', '=', 'AED')]).rate
            usd_currency_rate = self.env['res.currency'].search([('name', '=', 'USD')]).rate
            if line.product_id and line.product_id.weight > 0:
                line.rate_in_ton = (line.price_unit * aed_currency_rate * 1000 / line.product_id.weight) / 3.674
            else:
                line.rate_in_ton = 0.0

    rate_in_ton = fields.Monetary('Rate in Ton', compute='compute_rate')
    stock_boe_id = fields.Many2one('stock.bill.of.entry', 'BOE')
    stock_boe_date = fields.Date('BOE Date', related='stock_boe_id.boe_id.be_date')
    stock_boe_qty = fields.Float('BOE Quantity')

    @api.onchange('stock_boe_id')
    def onchange_stock_boe_id(self):
        if self.stock_boe_id:
            add_qty = sum(
                li.qty_done for li in self.stock_boe_id.all_stock if
                li.location_dest_id.usage == 'internal' and li.state == 'done')
            # diff_qty =sum(li.qty_done for li in rec.all_stock if li.location_dest_id.usage in ('customer','supplier','inventory') and li.state == 'done')
            diff_qty = 0
            for li in self.stock_boe_id.all_stock:
                if li.location_dest_id.usage != 'internal' and li.state != 'cancel':
                    if li.qty_done == 0 and li.move_id.picking_id.state not in ['done', 'cancel']:
                        diff_qty += li.product_uom_qty
                    else:
                        diff_qty += li.qty_done
            self.stock_boe_qty = add_qty - diff_qty

    @api.onchange('product_template_id')
    def onchange_product_template_id(self):
        for line in self:
            if len(line.property_stock_production) == 0:
                line.property_stock_production = line.product_template_id.property_stock_production.id
            if len(line.property_stock_inventory) == 0:
                line.property_stock_inventory = line.product_template_id.property_stock_inventory.id
            line.name = line.product_id.name

    def _prepare_invoice_line(self):
        """
        Prepare the dict of values to create the new invoice line for a sales order line.

        :param qty: float quantity to invoice
        """
        self.ensure_one()
        return {
            'cpo_sequence': self.cpo_sequence,
            'display_type': self.display_type,
            'sequence': self.sequence,
            'name': self.name,
            'product_id': self.product_id.id,
            'product_uom_id': self.product_uom.id,
            'quantity': self.qty_to_invoice,
            'discount': self.discount,
            'price_unit': self.price_unit * self.order_id.currency_rate,
            'tax_ids': [(6, 0, self.tax_id.ids)],
            'analytic_account_id': self.order_id.analytic_account_id.id,
            'analytic_tag_ids': [(6, 0, self.analytic_tag_ids.ids)],
            'sale_line_ids': [(4, self.id)],
        }

    def action_check_boe(self):
        stock_boe_id = self.env['stock.bill.of.entry'].search(
            [('product_id', '=', self.product_id.id), ('available_qty', '>', 0)])
        data = []
        if stock_boe_id:
            for vals in stock_boe_id:
                stock_boe_vals = {
                    'complete_name': vals.complete_name,
                    'bill_no': vals.name,
                    'qty': vals.quantity,
                    'available_qty': vals.available_qty,
                    'stock_bill_of_entry_id': vals.id,
                }
                data.append((0, 0, stock_boe_vals))
        else:
            raise UserError(_('Not enough stock for product %s in BOE') % (self.product_id.name))

        ctx = {
            'default_so_line_id': self.id,
            'default_product_id': self.product_id.id,
            'default_stock_boe_ids': data
        }
        return {
            'name': 'Check BOE',
            'type': 'ir.actions.act_window',
            'view_mode': 'form',
            'res_model': 'check.boe.wizard',
            'target': 'new',
            'context': ctx
        }


class StockRule(models.Model):
    _inherit = 'stock.rule'

    boe_id = fields.Many2one('bill.of.entry', 'BOE Stock')
    stock_boe_id = fields.Many2one('stock.bill.of.entry', 'BOE Stock')

    def _get_stock_move_values(self, product_id, product_qty, product_uom, location_id, name, origin, company_id,
                               values):
        result = super(StockRule, self)._get_stock_move_values(product_id, product_qty, product_uom, location_id, name,
                                                               origin, company_id, values)
        price_unit = 0
        if result.get('sale_line_id'):
            sale_line = self.env['sale.order.line'].browse(result['sale_line_id'])
            price_unit = sale_line.price_unit
        if values.get('boe_id', False):
            result['boe_id'] = values['boe_id']
            result['stock_boe_id'] = values['stock_boe_id']
            result['price_unit'] = price_unit
            result['edit_price_unit'] = price_unit
            result['price_unit_store'] = price_unit
        return result

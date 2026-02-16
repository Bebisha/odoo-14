# -*- coding: utf-8 -*-
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from datetime import date, datetime
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_repr


class CustomervendorStatementWizard(models.TransientModel):
    """Customer vendor Statement wizard."""

    _name = 'customer.vendor.statement.wizard'
    _description = 'Customer vendor Statement Wizard'

    @api.onchange('currency_id')
    def get_data(self):
        for data in self:
            context = dict(self._context or {})
            active_id = context.get('active_id', False)
            data.currency_rate = data.currency_id.rate
            # data.sale_id = active_id

    change_currency_rate = fields.Boolean(string='Change Currency', default=False)
    currency_id = fields.Many2one('res.currency', string="Currency",
                                  default=lambda self: self.env.company.currency_id.id)
    new_currency_id = fields.Many2one('res.currency', string="Currency",
                                      default=lambda self: self.env.company.currency_id.id)
    currency_id_new = fields.Char(string="Currency Symbol", related="company_id.currency_id.symbol")
    currency_symbol = fields.Char(string="Currency Symbol", related="company_id.currency_id.symbol")
    currency_new_symbol = fields.Char(string="Currency Symbol", related="new_currency_id.symbol")
    currency_rate = fields.Float("Currency Rate")

    company_id = fields.Many2one(comodel_name='res.company', default=lambda self: self.env.user.company_id,
                                 string='Company')
    partner_id = fields.Many2one(comodel_name='res.partner', string='Partner', domain=[('parent_id', '=', False)], )

    date_start = fields.Date(required=True, default=datetime.now().strftime('%Y-01-01'))
    date_end = fields.Date(required=True, default=fields.Date.to_string(date.today()))

    show_aging_buckets = fields.Boolean(string='Include Aging Buckets', default=False)
    # number_partner_ids = fields.Integer(default=lambda self: len(self._context['active_ids']))
    filter_partners_non_due = fields.Boolean(string='Don\'t show partners with no due entries', default=False)

    statement_type = fields.Selection([('statement', 'Statement'),
                                       ('overdue', 'Overdue')],
                                      'Report Type', default="statement", required=True
                                      )
    account_type = fields.Selection([('receivable', 'Receivable'),
                                     ('payable', 'Payable'),
                                     ('receivable_and_payable', 'Receivable and Payable')],
                                    'Account Type', default="receivable_and_payable", required=True
                                    )
    partner_type = fields.Selection([('customer', 'Customer'),
                                     ('vendor', 'Vendor')],
                                    'Account Type', default="customer", required=True
                                    )

    @api.onchange('new_currency_id')
    def onchange_new_currency_id(self):
        for each in self:
            each.currency_rate = each.new_currency_id.rate

    def print_report(self):
        debit_total = 0
        credit_total = 0
        balance_total = 0
        price_subtotal_total = 0
        opening_balance = 0
        opening_debit = 0
        opening_credit = 0
        pdc_ids = False
        voucher_pdc_ids = False
        appointments = False
        if self.statement_type == 'statement':
            if self.change_currency_rate == False:
                self.ensure_one()
                data = {
                    'model': 'customer.vendor.statement.wizard',
                    'form': self.read()[0]
                }
                if self.partner_id:
                    to_date = data['form']['date_end']
                    type = data['form']['account_type']
                    if type == 'payable' or type == 'receivable':
                        appointments = self.env['account.move.line'].search(
                            [('partner_id', '=', self.partner_id.id), ('date', '<=', to_date),
                             ('account_id.internal_type', '=', type), ('move_id.state', '=', 'posted')],
                            order='date asc')
                        pdc_ids = self.env['account.payment'].search(
                            [('partner_id', '=', self.partner_id.id), ('payment_method_code', '=', 'pdc'),
                             ('pdc_cleared', '=', False)], order='date asc')
                        voucher_pdc_ids = self.env['journal.voucher'].search([]).filtered(lambda
                                                                                              x: x.partner_id.id == self.partner_id.id and x.payment_type == 'pdc' and x.pdc_cleared == False)

                        opening_credit = opening_debit = 0
                        opening_balance = opening_debit - opening_credit

                    if type == 'receivable_and_payable':
                        appointments = self.env['account.move.line'].search(
                            [('partner_id', '=', self.partner_id.id), ('date', '<=', to_date),
                             ('account_id.internal_type', 'in', ('payable', 'receivable')),
                             ('move_id.state', '=', 'posted')], order='date asc')
                        pdc_ids = self.env['account.payment'].search(
                            [('partner_id', '=', self.partner_id.id), ('payment_method_code', '=', 'pdc'),
                             ('pdc_cleared', '=', False)], order='date asc')
                        voucher_pdc_ids = self.env['journal.voucher'].search([]).filtered(lambda
                                                                                              x: x.partner_id.id == self.partner_id.id and x.payment_type == 'pdc' and x.pdc_cleared == False)

                        opening_credit = opening_debit = 0

                        opening_balance = opening_debit - opening_credit

                pdc_ids_list = []
                for pdc in pdc_ids:
                    amount = float_repr(pdc.amount, self.currency_id.decimal_places if self.currency_id else 2)
                    vals = {
                        'name': pdc.name,
                        'bill_ref': pdc.ref,
                        'pdc_cheque_number': pdc.cheque_reference,
                        'pdc_cheque_date': pdc.effective_date,
                        'date': pdc.date,
                        'pdc_bank_id': pdc.journal_partner_bank_id.bank_id.name or '',
                        'price_subtotal': amount,
                        'currency': self.currency_id.symbol,
                    }
                    price_subtotal_total = price_subtotal_total + pdc.amount
                    pdc_ids_list.append(vals)
                for rec in voucher_pdc_ids:
                    amount = float_repr(abs(rec.amount), rec.currency_id.decimal_places if rec.currency_id else 2)
                    vals = {
                        'name': rec.name,
                        'bill_ref': '',
                        'pdc_cheque_number': rec.cheq_no,
                        'pdc_cheque_date': rec.pdc_date,
                        'date': rec.date,
                        'pdc_bank_id': rec.bank_id.name or '',
                        'price_subtotal': amount,
                        'currency': rec.currency_id.symbol,
                    }
                    price_subtotal_total = price_subtotal_total + abs(rec.amount)
                    pdc_ids_list.append(vals)

                appointment_list = []
                balance1 = opening_balance
                for app in appointments:
                    balance1 = balance1 + (app.debit - app.credit)
                    balance2 = (app.debit - app.credit)
                    balance = float_repr(balance1, self.currency_id.decimal_places if self.currency_id else 2)
                    debit = float_repr(app.debit, self.currency_id.decimal_places if self.currency_id else 2)
                    credit = float_repr(app.credit, self.currency_id.decimal_places if self.currency_id else 2)
                    ref = ''
                    if app.move_id.local_po:
                        ref = app.move_id.local_po
                    vals = {
                        'name': app.move_id.name,
                        'invoice_origin': app.invoice_origin,
                        'sale_id': app.move_id.sale_id.name,
                        'purchase_id': app.move_id.po_id.name,
                        'bill_ref': ref,

                        'debit': debit,
                        'credit': credit,
                        'balance': balance,
                        'date': app.date,
                        'due_date': app.date_maturity,
                        'currency': self.currency_id.symbol,
                    }
                    debit_total = debit_total + app.debit
                    credit_total = credit_total + app.credit
                    balance_total = balance_total + balance2
                    appointment_list.append(vals)

                data['appointments'] = appointment_list
                data['pdc_ids'] = pdc_ids_list

                data['opening_debit'] = float_repr(opening_debit,
                                                   self.currency_id.decimal_places if self.currency_id else 2)
                data['opening_credit'] = float_repr(opening_credit,
                                                    self.currency_id.decimal_places if self.currency_id else 2)
                data['opening_balance'] = float_repr(opening_balance,
                                                     self.currency_id.decimal_places if self.currency_id else 2)

                data['price_subtotal_total'] = float_repr(price_subtotal_total,
                                                          self.currency_id.decimal_places if self.currency_id else 2)
                data['debit_total'] = float_repr((debit_total + opening_debit),
                                                 self.currency_id.decimal_places if self.currency_id else 2)
                data['credit_total'] = float_repr((credit_total + opening_credit),
                                                  self.currency_id.decimal_places if self.currency_id else 2)
                data['balance_total'] = float_repr((balance_total + opening_balance),
                                                   self.currency_id.decimal_places if self.currency_id else 2)

                data['partner_id'] = self.partner_id.name
                data['ref'] = self.partner_id.ref
                data['date_now'] = date.today()
                # data['date_start'] = self.date_start
                data['date_end'] = self.date_end
                data['currency'] = self.currency_id.symbol
                data['account_type'] = self.account_type
                data['statement_type'] = self.statement_type

                return self.env.ref('partner_statements.action_print_partner_statement').with_context(
                    landscape=False).report_action(self, data=data)
            else:
                self.ensure_one()
                data = {
                    'model': 'customer.vendor.statement.wizard',
                    'form': self.read()[0]
                }
                if self.partner_id:
                    # from_date = data['form']['date_start']
                    to_date = data['form']['date_end']
                    type = data['form']['account_type']
                    currency_id = data['form']['new_currency_id']
                    if type == 'payable' or type == 'receivable':
                        appointments = self.env['account.move.line'].search(
                            [('partner_id', '=', self.partner_id.id), ('date', '<=', to_date),
                             ('account_id.internal_type', '=', type), ('move_id.state', '=', 'posted')],
                            order='date asc')
                        pdc_ids = self.env['account.payment'].search(
                            [('partner_id', '=', self.partner_id.id), ('payment_method_code', '=', 'pdc'),
                             ('pdc_cleared', '=', False)], order='date asc')
                        voucher_pdc_ids = self.env['journal.voucher'].search([]).filtered(lambda
                                                                                              x: x.partner_id.id == self.partner_id.id and x.payment_type == 'pdc' and x.pdc_cleared == False)
                        # opening_balance_ids = self.env['account.move.line'].search([('partner_id', '=',  self.partner_id.id),('date','<',from_date),
                        #                                                             ('account_id.internal_type','=',type),('move_id.state','=','posted')],order='date asc')
                        #
                        # opening_debit = sum(each.debit * self.currency_rate for each in opening_balance_ids)
                        # opening_credit = sum(each.credit * self.currency_rate for each in opening_balance_ids)
                        opening_debit = opening_credit = 0
                        opening_balance = (opening_debit) - (opening_credit)

                    if type == 'receivable_and_payable':
                        appointments = self.env['account.move.line'].search(
                            [('partner_id', '=', self.partner_id.id), ('date', '<=', to_date),
                             ('account_id.internal_type', 'in', ('payable', 'receivable')),
                             ('move_id.state', '=', 'posted')], order='date asc')
                        pdc_ids = self.env['account.payment'].search(
                            [('partner_id', '=', self.partner_id.id), ('payment_method_code', '=', 'pdc'),
                             ('pdc_cleared', '=', False)], order='date asc')
                        voucher_pdc_ids = self.env['journal.voucher'].search([]).filtered(lambda
                                                                                              x: x.partner_id.id == self.partner_id.id and x.payment_type == 'pdc' and x.pdc_cleared == False)
                        # opening_balance_ids = self.env['account.move.line'].search([('partner_id', '=', self.partner_id.id), ('date', '<', from_date),
                        #                                                             ('account_id.internal_type', 'in', ('payable', 'receivable')), ('move_id.state', '=', 'posted')],order='date asc')
                        #
                        # opening_debit = sum(each.debit * self.currency_rate for each in opening_balance_ids)
                        # opening_credit = sum(each.credit * self.currency_rate for each in opening_balance_ids)
                        opening_debit = opening_credit = 0

                        opening_balance = (opening_debit) - (opening_credit)

                pdc_ids_list = []
                for pdc in pdc_ids:
                    amount = float_repr(pdc.amount * self.currency_rate,
                                        self.new_currency_id.decimal_places if self.new_currency_id else 2)
                    vals = {
                        'name': pdc.name,
                        'bill_ref': pdc.ref,
                        'pdc_cheque_number': pdc.cheque_reference,
                        'pdc_cheque_date': pdc.effective_date,
                        'date': pdc.date,
                        'pdc_bank_id': pdc.journal_partner_bank_id.bank_id.name or '',
                        'price_subtotal': amount,
                        'currency': self.new_currency_id.symbol,
                    }

                    price_subtotal_total = price_subtotal_total + pdc.amount * self.currency_rate
                    pdc_ids_list.append(vals)

                for rec in voucher_pdc_ids:
                    amount = float_repr(abs(rec.amount), rec.currency_id.decimal_places if rec.currency_id else 2)
                    vals = {
                        'name': rec.name,
                        'bill_ref': '',
                        'pdc_cheque_number': rec.cheq_no,
                        'pdc_cheque_date': rec.pdc_date,
                        'date': rec.date,
                        'pdc_bank_id': rec.bank_id.name or '',
                        'price_subtotal': amount,
                        'currency': rec.currency_id.symbol,
                    }
                    price_subtotal_total = price_subtotal_total + abs(rec.amount)
                    pdc_ids_list.append(vals)
                appointment_list = []
                balance1 = opening_balance
                for app in appointments:
                    balance1 = balance1 + (app.debit * self.currency_rate - app.credit * self.currency_rate)
                    balance2 = (app.debit * self.currency_rate - app.credit * self.currency_rate)
                    balance = float_repr(balance1, self.new_currency_id.decimal_places if self.new_currency_id else 2)
                    debit = float_repr(app.debit * self.currency_rate,
                                       self.new_currency_id.decimal_places if self.new_currency_id else 2)
                    credit = float_repr(app.credit * self.currency_rate,
                                        self.new_currency_id.decimal_places if self.new_currency_id else 2)
                    ref = ''
                    if app.move_id.local_po:
                        ref = app.move_id.local_po
                    vals = {
                        'name': app.move_id.name,
                        'debit': debit,
                        'credit': credit,
                        'balance': balance,
                        'date': app.date,
                        'bill_ref': ref,

                        'due_date': app.date_maturity,
                        'currency': self.new_currency_id.symbol,
                    }
                    debit_total = debit_total + (app.debit * self.currency_rate)
                    credit_total = credit_total + (app.credit * self.currency_rate)
                    balance_total = balance_total + balance2
                    appointment_list.append(vals)

                data['appointments'] = appointment_list
                data['pdc_ids'] = pdc_ids_list

                data['opening_debit'] = float_repr(opening_debit,
                                                   self.new_currency_id.decimal_places if self.new_currency_id else 2)
                data['opening_credit'] = float_repr(opening_credit,
                                                    self.new_currency_id.decimal_places if self.new_currency_id else 2)
                data['opening_balance'] = float_repr(opening_balance,
                                                     self.new_currency_id.decimal_places if self.new_currency_id else 2)

                data['price_subtotal_total'] = float_repr(price_subtotal_total,
                                                          self.new_currency_id.decimal_places if self.new_currency_id else 2)
                data['debit_total'] = float_repr((debit_total + opening_debit),
                                                 self.new_currency_id.decimal_places if self.new_currency_id else 2)
                data['credit_total'] = float_repr((credit_total + opening_credit),
                                                  self.new_currency_id.decimal_places if self.new_currency_id else 2)
                data['balance_total'] = float_repr((balance_total + opening_balance),
                                                   self.new_currency_id.decimal_places if self.new_currency_id else 2)

                data['partner_id'] = self.partner_id.name
                data['ref'] = self.partner_id.ref
                data['date_now'] = date.today()
                # data['date_start'] = self.date_start
                data['date_end'] = self.date_end
                data['currency'] = self.new_currency_id.symbol
                data['account_type'] = self.account_type
                data['statement_type'] = self.statement_type

                return self.env.ref('partner_statements.action_print_partner_statement_currency').with_context(
                    landscape=False).report_action(self, data=data)

        elif self.statement_type == 'overdue':
            if self.change_currency_rate == False:
                self.ensure_one()
                data = {
                    'model': 'customer.vendor.statement.wizard',
                    'form': self.read()[0]
                }
                if self.partner_id:
                    to_date = data['form']['date_end']
                    type = data['form']['account_type']
                    if type == 'payable' or type == 'receivable':
                        appointments = self.env['account.move.line'].search(
                            [('partner_id', '=', self.partner_id.id), ('debit', '>', 0), ('date', '<=', to_date),
                             ('account_id.internal_type', '=', type), ('move_id.state', '=', 'posted'),
                             ('move_id.amount_residual', '>', 0)],
                            order='date asc')

                        pdc_ids = self.env['account.payment'].search(
                            [('partner_id', '=', self.partner_id.id), ('payment_method_code', '=', 'pdc'),
                             ('pdc_cleared', '=', False)], order='date asc')
                        voucher_pdc_ids = self.env['journal.voucher'].search([]).filtered(lambda
                                                                                              x: x.partner_id.id == self.partner_id.id and x.payment_type == 'pdc' and x.pdc_cleared == False)

                    if type == 'receivable_and_payable':
                        appointments = self.env['account.move.line'].search(
                            [('partner_id', '=', self.partner_id.id), ('debit', '>', 0), ('date', '<=', to_date),
                             ('account_id.internal_type', 'in', ('payable', 'receivable')),
                             ('move_id.state', '=', 'posted'), ('move_id.amount_residual', '>', 0)], order='date asc')

                        pdc_ids = self.env['account.payment'].search(
                            [('partner_id', '=', self.partner_id.id), ('payment_method_code', '=', 'pdc'),
                             ('pdc_cleared', '=', False)], order='date asc')
                        voucher_pdc_ids = self.env['journal.voucher'].search([]).filtered(lambda
                                                                                              x: x.partner_id.id == self.partner_id.id and x.payment_type == 'pdc' and x.pdc_cleared == False)


                elif not self.partner_id:
                    to_date = data['form']['date_end']
                    type = data['form']['account_type']
                    if type == 'payable' or type == 'receivable':
                        appointments = self.env['account.move.line'].search(
                            [('debit', '>', 0),
                             ('date', '<=', to_date), ('account_id.internal_type', '=', type),
                             ('move_id.state', '=', 'posted'), ('move_id.amount_residual', '>', 0)], order='date asc')

                        pdc_ids = self.env['account.payment'].search(
                            [('partner_id', '=', self.partner_id.id), ('payment_method_code', '=', 'pdc'),
                             ('pdc_cleared', '=', False)], order='date asc')
                        voucher_pdc_ids = self.env['journal.voucher'].search([]).filtered(lambda
                                                                                              x: x.partner_id.id == self.partner_id.id and x.payment_type == 'pdc' and x.pdc_cleared == False)

                    if type == 'receivable_and_payable':
                        appointments = self.env['account.move.line'].search([('debit', '>', 0), ('date', '<=', to_date),
                                                                             ('account_id.internal_type', 'in',
                                                                              ('payable', 'receivable')),
                                                                             ('move_id.state', '=', 'posted'),
                                                                             ('move_id.amount_residual', '>', 0)],
                                                                            order='date asc')

                        pdc_ids = self.env['account.payment'].search(
                            [('partner_id', '=', self.partner_id.id), ('payment_method_code', '=', 'pdc'),
                             ('pdc_cleared', '=', False)], order='date asc')
                        voucher_pdc_ids = self.env['journal.voucher'].search([]).filtered(lambda
                                                                                              x: x.partner_id.id == self.partner_id.id and x.payment_type == 'pdc' and x.pdc_cleared == False)

                appointment_list = []
                for app in appointments:
                    ref = ''
                    if app.move_id.po_id:
                        ref = app.move_id.po_id.name
                    debit = float_repr(app.debit, self.currency_id.decimal_places if self.currency_id else 2)
                    vals = {
                        'name': app.move_id.name,
                        'debit': debit,
                        'date': app.date,
                        'bill_ref': ref,

                        'due_date': app.date_maturity,
                        'diff': abs((app.date_maturity - date.today()).days),
                        'currency': self.currency_id.symbol,
                        'partner_name': app.partner_id.name,
                    }

                    debit_total = debit_total + app.debit
                    appointment_list.append(vals)

                pdc_ids_list = []
                for pdc in pdc_ids:
                    amount = float_repr(pdc.amount * self.currency_rate,
                                        self.new_currency_id.decimal_places if self.new_currency_id else 2)
                    vals = {
                        'name': pdc.name,
                        'bill_ref': pdc.ref,
                        'pdc_cheque_number': pdc.cheque_reference,
                        'pdc_cheque_date': pdc.effective_date,
                        'date': pdc.date,
                        'pdc_bank_id': pdc.journal_partner_bank_id.bank_id.name or '',
                        'price_subtotal': amount,
                        'currency': self.new_currency_id.symbol,
                    }

                    price_subtotal_total = price_subtotal_total + pdc.amount * self.currency_rate
                    pdc_ids_list.append(vals)

                for rec in voucher_pdc_ids:
                    amount = float_repr(abs(rec.amount), rec.currency_id.decimal_places if rec.currency_id else 2)
                    vals = {
                        'name': rec.name,
                        'bill_ref': '',
                        'pdc_cheque_number': rec.cheq_no,
                        'pdc_cheque_date': rec.pdc_date,
                        'date': rec.date,
                        'pdc_bank_id': rec.bank_id.name or '',
                        'price_subtotal': amount,
                        'currency': rec.currency_id.symbol,
                    }
                    price_subtotal_total = price_subtotal_total + abs(rec.amount)
                    pdc_ids_list.append(vals)

                data['appointments'] = appointment_list
                data['pdc_ids'] = pdc_ids_list

                data['debit_total'] = float_repr((debit_total),
                                                 self.currency_id.decimal_places if self.currency_id else 2)

                data['partner_id'] = self.partner_id.name or ''
                data['ref'] = self.partner_id.ref or ''
                data['date_now'] = date.today()
                data['date_start'] = self.date_start
                data['date_end'] = self.date_end
                data['currency'] = self.currency_id.symbol
                data['account_type'] = self.account_type
                data['statement_type'] = self.statement_type

                return self.env.ref('partner_statements.action_print_overdue').with_context(
                    landscape=False).report_action(self, data=data)
            else:
                self.ensure_one()
                data = {
                    'model': 'customer.vendor.statement.wizard',
                    'form': self.read()[0]
                }
                if self.partner_id:
                    to_date = data['form']['date_end']
                    type = data['form']['account_type']
                    if type == 'payable' or type == 'receivable':
                        appointments = self.env['account.move.line'].search(
                            [('partner_id', '=', self.partner_id.id), ('debit', '>', 0), ('date', '<=', to_date),
                             ('account_id.internal_type', '=', type), ('move_id.state', '=', 'posted')],
                            order='date asc')

                    if type == 'receivable_and_payable':
                        appointments = self.env['account.move.line'].search(
                            [('partner_id', '=', self.partner_id.id), ('debit', '>', 0), ('date', '<=', to_date),
                             ('account_id.internal_type', 'in', ('payable', 'receivable')),
                             ('move_id.state', '=', 'posted')], order='date asc')
                elif self.partner_id:
                    to_date = data['form']['date_end']
                    type = data['form']['account_type']
                    if type == 'payable' or type == 'receivable':
                        appointments = self.env['account.move.line'].search(
                            [('debit', '>', 0), ('date', '<=', to_date), ('account_id.internal_type', '=', type),
                             ('move_id.state', '=', 'posted')], order='date asc')

                    if type == 'receivable_and_payable':
                        appointments = self.env['account.move.line'].search([('debit', '>', 0), ('date', '<=', to_date),
                                                                             ('account_id.internal_type', 'in',
                                                                              ('payable', 'receivable')),
                                                                             ('move_id.state', '=', 'posted')],
                                                                            order='date asc')

                appointment_list = []
                for app in appointments:
                    debit = float_repr(app.debit * self.currency_rate,
                                       self.currency_id.decimal_places if self.currency_id else 2)
                    ref = ''
                    if app.move_id.local_po:
                        ref = app.move_id.local_po
                    vals = {
                        'name': app.move_id.name,
                        'debit': debit,
                        'date': app.date,
                        'bill_ref': ref,

                        'due_date': app.date_maturity,
                        'diff': abs((app.date_maturity - date.today()).days),
                        'currency': self.currency_id.symbol,
                        'partner_name': app.partner_id.name,

                    }

                    debit_total = debit_total + (app.debit * self.currency_rate)
                    appointment_list.append(vals)

                data['appointments'] = appointment_list

                data['debit_total'] = float_repr((debit_total),
                                                 self.currency_id.decimal_places if self.currency_id else 2)

                data['price_subtotal_total'] = float_repr(price_subtotal_total,
                                                          self.new_currency_id.decimal_places if self.new_currency_id else 2)

                data['partner_id'] = self.partner_id.name or ''
                data['ref'] = self.partner_id.ref or ''
                data['date_now'] = date.today()
                data['date_start'] = self.date_start
                data['date_end'] = self.date_end
                data['currency'] = self.currency_id.symbol

                data['account_type'] = self.account_type
                data['statement_type'] = self.statement_type

                return self.env.ref('partner_statements.action_print_overdue_currency').with_context(
                    landscape=False).report_action(self, data=data)

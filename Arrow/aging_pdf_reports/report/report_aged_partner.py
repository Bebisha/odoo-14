# -*- coding: utf-8 -*-

import time
from odoo import api, models, _
from odoo.exceptions import UserError
from odoo.tools import float_is_zero
from datetime import datetime
from dateutil.relativedelta import relativedelta
from odoo.tools import float_repr


class ReportAgedPartnerBalance(models.AbstractModel):
    _name = 'report.aging_pdf_reports.report_agedpartnerbalance'
    _description = 'Aged Partner Balance Report'

    def _get_partner_move_lines(self, account_type, date_from, target_move, period_length, period_length_months,
                                period_length_type,uneven,period_leght_uneven,data):
        # This method can receive
        # the context key 'include_nullified_amount' {Boolean}
        # Do an invoice and a payment and unreconcile. The amount will be nullified
        # By default, the partner wouldn't appear in this report.
        # The context key allow it to appear
        # In case of a period_length of 30 days as of 2019-02-08, we want the following periods:
        # Name       Stop         Start
        # 1 - 30   : 2019-02-07 - 2019-01-09
        # 31 - 60  : 2019-01-08 - 2018-12-10
        # 61 - 90  : 2018-12-09 - 2018-11-10
        # 91 - 120 : 2018-11-09 - 2018-10-11
        # +120     : 2018-10-10
        periods = {}
        start = datetime.strptime(str(date_from), "%Y-%m-%d")
        date_from = datetime.strptime(str(date_from), "%Y-%m-%d").date()
        range_count = 5
        if uneven :
            range_count = period_leght_uneven+1

        if period_length_type == 'months':
            range_count = period_length_months
            count = period_length_months
            for i in range(period_length_months)[period_length_months::-1]:
                stop = start - relativedelta(months=1)
                # stop = start - relativedelta(months=period_length_months - count)
                if i == 0:
                    period_name = '>=' + str(stop.strftime("%b")) + '-' + str(stop.year)
                else:
                    period_name = str(stop.strftime("%b")) + '-' + str(stop.year)
                period_stop = (start - relativedelta(days=1)).strftime('%Y-%m-%d')
                periods[str(i)] = {
                    'name': period_name,
                    'stop': period_stop,
                    'start': (i != 0 and stop.strftime('%Y-%m-%d') or False),
                }
                start = stop
                count = count - 1
        if period_length_type == 'days':
            if uneven:
                periods = data['periods']
            else:
                for i in range(range_count)[::-1]:
                    stop = start - relativedelta(days=period_length)
                    period_name = str((5 - (i + 1)) * period_length + 1) + '-' + str((5 - i) * period_length)
                    period_stop = (start - relativedelta(days=1)).strftime('%Y-%m-%d')
                    if i == 0:
                        period_name = '+' + str(4 * period_length)
                    periods[str(i)] = {
                        'name': period_name,
                        'stop': period_stop,
                        'start': (i != 0 and stop.strftime('%Y-%m-%d') or False),
                    }
                    start = stop

        res = []
        total = []
        pdc_ttl = []
        cr = self.env.cr
        user_company = self.env.user.company_id
        user_currency = user_company.currency_id
        ResCurrency = self.env['res.currency'].with_context(date=date_from)
        company_ids = self._context.get('company_ids') or [user_company.id]
        move_state = ['draft', 'posted']
        if target_move == 'posted':
            move_state = ['posted']
        arg_list = (tuple(move_state), tuple(account_type))
        # build the reconciliation clause to see what partner needs to be printed
        reconciliation_clause = '(l.reconciled IS FALSE)'
        cr.execute('SELECT debit_move_id, credit_move_id FROM account_partial_reconcile where max_date > %s',
                   (date_from,))
        reconciled_after_date = []
        for row in cr.fetchall():
            reconciled_after_date += [row[0], row[1]]
        if reconciled_after_date:
            reconciliation_clause = '(l.reconciled IS FALSE OR l.id IN %s)'
            arg_list += (tuple(reconciled_after_date),)
        arg_list += (date_from, tuple(company_ids))
        query = '''
            SELECT DISTINCT l.partner_id, UPPER(res_partner.name)
            FROM account_move_line AS l left join res_partner on l.partner_id = res_partner.id, account_account, account_move am
            WHERE (l.account_id = account_account.id)
                AND (l.move_id = am.id)
                AND (am.state IN %s)
                AND (account_account.internal_type IN %s)
                AND ''' + reconciliation_clause + '''
                AND (l.date <= %s)
                AND l.company_id IN %s
            ORDER BY UPPER(res_partner.name)'''
        cr.execute(query, arg_list)

        partners = cr.dictfetchall()
        # put a total of 0
        for i in range(range_count + 2):
            total.append(0)

        # Build a string like (1,2,3) for easy use in SQL query
        partner_ids = [partner['partner_id'] for partner in partners if partner['partner_id']]
        lines = dict((partner['partner_id'] or False, []) for partner in partners)
        if not partner_ids:
            return [], [], {}

        # This dictionary will store the not due amount of all partners
        undue_amounts = {}
        paid_amounts = {}
        query = '''SELECT l.id
                FROM account_move_line AS l, account_account, account_move am
                WHERE (l.account_id = account_account.id) AND (l.move_id = am.id)
                    AND (am.state IN %s)
                    AND (account_account.internal_type IN %s)
                    AND (COALESCE(l.date_maturity,l.date) >= %s)\
                    AND ((l.partner_id IN %s) OR (l.partner_id IS NULL))
                AND (l.date <= %s)
                AND l.company_id IN %s'''
        cr.execute(query, (
        tuple(move_state), tuple(account_type), date_from, tuple(partner_ids), date_from, tuple(company_ids)))
        aml_ids = cr.fetchall()
        aml_ids = aml_ids and [x[0] for x in aml_ids] or []
        for line in self.env['account.move.line'].browse(aml_ids):
            partner_id = line.partner_id.id or False
            if partner_id not in undue_amounts:
                undue_amounts[partner_id] = 0.0
            if partner_id not in paid_amounts:
                paid_amounts[partner_id] = 0.0
            line_amount = ResCurrency._compute(line.company_id.currency_id, user_currency, line.balance)
            line_pdc_amount = 0
            if user_currency.is_zero(line_amount):
                continue
            for partial_line in line.matched_debit_ids:
                if partial_line.max_date <= date_from:
                    line_amount += ResCurrency._compute(partial_line.company_id.currency_id, user_currency,
                                                        partial_line.amount)
            for partial_line in line.matched_credit_ids:
                if partial_line.max_date <= date_from:
                    line_amount -= ResCurrency._compute(partial_line.company_id.currency_id, user_currency,
                                                        partial_line.amount)
            if not self.env.user.company_id.currency_id.is_zero(line_amount):
                undue_amounts[partner_id] += line_amount
                lines[partner_id].append({
                    'line': line,
                    'amount': line_amount,
                    'period': 6,
                })

        # Use one query per period and store results in history (a list variable)
        # Each history will contain: history[1] = {'<partner_id>': <partner_debit-credit>}
        history = []
        history_pdc_amt = []
        history_paid_amt = []
        for i in range(range_count):
            args_list = (tuple(move_state), tuple(account_type), tuple(partner_ids),)
            dates_query = '(COALESCE(l.date_maturity,l.date)'
            if periods[str(i)]['start'] and periods[str(i)]['stop']:
                dates_query += ' BETWEEN %s AND %s)'
                args_list += (periods[str(i)]['start'], periods[str(i)]['stop'])
            elif periods[str(i)]['start']:
                dates_query += ' >= %s)'
                args_list += (periods[str(i)]['start'],)
            else:
                dates_query += ' <= %s)'
                args_list += (periods[str(i)]['stop'],)
            args_list += (date_from, tuple(company_ids))

            query = '''SELECT l.id
                    FROM account_move_line AS l, account_account, account_move am
                    WHERE (l.account_id = account_account.id) AND (l.move_id = am.id)
                        AND (am.state IN %s)
                        AND (account_account.internal_type IN %s)
                        AND ((l.partner_id IN %s) OR (l.partner_id IS NULL))
                        AND ''' + dates_query + '''
                    AND (l.date <= %s)
                    AND l.company_id IN %s'''
            cr.execute(query, args_list)
            partners_amount = {}
            partners_pdc_amount = {}
            partners_paid_amount = {}
            aml_ids = cr.fetchall()
            aml_ids = aml_ids and [x[0] for x in aml_ids] or []
            for line in self.env['account.move.line'].browse(aml_ids):
                partner_id = line.partner_id.id or False

                if partner_id not in partners_amount:
                    partners_amount[partner_id] = 0.0
                    partners_pdc_amount[partner_id] = 0.0
                    partners_paid_amount[partner_id] = 0.0
                line_amount = ResCurrency._compute(line.company_id.currency_id, user_currency, line.balance)

                if user_currency.is_zero(line_amount):
                    continue
                for partial_line in line.matched_debit_ids:

                    if partial_line.max_date <= date_from:
                        line_amount += ResCurrency._compute(partial_line.company_id.currency_id, user_currency,
                                                            partial_line.amount)

                for partial_line in line.matched_credit_ids:

                    if partial_line.max_date <= date_from:
                        line_amount -= ResCurrency._compute(partial_line.company_id.currency_id, user_currency,
                                                            partial_line.amount)

                payment_obj = self.env['account.payment']

                # payment_lines = payment_obj.search(
                #     [('partner_id', '=', partner_id), ('date', '<=', date_from), ('payment_method_id.code', '=', 'pdc'),
                #      ('company_id', 'in', tuple(company_ids)),
                #      ('pdc_cleared', '=', False)])
                payment_lines =self.env['journal.voucher.line'].search(
                    [('partner_id', '=', partner_id), ('voucher_id.date', '<=', date_from), ('voucher_id.payment_type', '=', 'pdc'),
                     ('voucher_id.company_id', 'in', tuple(company_ids)),
                     ('voucher_id.pdc_cleared', '=', False)])
                paid_payment_lines = payment_obj.search(
                    [('partner_id', '=', partner_id), ('date', '<=', date_from), ('state', '=', 'posted'),
                     ('company_id', 'in', tuple(company_ids)), ])

                line_pdc_amount = 0
                for rec in payment_lines:
                    line_pdc_amount = float_repr(abs(rec.amount), rec.voucher_id.currency_id.decimal_places if rec.voucher_id.currency_id else 2)
                line_paid_amount = sum(payment.amount for payment in paid_payment_lines)
                partners_pdc_amount[partner_id] = float(line_pdc_amount)
                line_pdc_amount =0
                partners_paid_amount[partner_id] = line_paid_amount

                if not self.env.user.company_id.currency_id.is_zero(line_amount):
                    partners_amount[partner_id] += line_amount
                    # partners_pdc_amount[partner_id] += line_pdc_amount
                    lines[partner_id].append({
                        'line': line,
                        'amount': line_amount,
                        'period': i + 1,
                    })
            history.append(partners_amount)
            # partners_pdc_amount[partner_id] += line_pdc_amount

            history_pdc_amt.append(partners_pdc_amount)
            history_paid_amt.append(partners_paid_amount)

        for partner in partners:

            if partner['partner_id'] is None:
                partner['partner_id'] = False
            at_least_one_amount = False
            values = {}
            undue_amt = 0.0
            if partner['partner_id'] in undue_amounts:  # Making sure this partner actually was found by the query
                undue_amt = undue_amounts[partner['partner_id']]

            total[range_count + 1] = total[range_count + 1] + undue_amt
            values['direction'] = undue_amt
            if not float_is_zero(values['direction'], precision_rounding=self.env.user.company_id.currency_id.rounding):
                at_least_one_amount = True

            line_pdc_amount = 0
            # partner_id = partner.id or False

            for i in range(range_count):
                during = False
                during_pdc = False
                if partner['partner_id'] in history[i]:
                    during = [history[i][partner['partner_id']]]
                    pdc_ttl_amt = (during_pdc and during_pdc[0] or 0)
                    values['pdc_ttl_amt'] = pdc_ttl_amt

                if partner['partner_id'] in history_pdc_amt[i]:
                    during_pdc = [history_pdc_amt[i][partner['partner_id']]]
                    pdc_ttl_amt = (during_pdc and during_pdc[0] or 0)
                    values['pdc_ttl_amt'] = pdc_ttl_amt
                if partner['partner_id'] in history_paid_amt[i]:
                    payment = [history_paid_amt[i][partner['partner_id']]]
                    paid_ttl_amt = (payment and payment[0] or 0)
                    values['paid_ttl_amt'] = paid_ttl_amt
                if not  'paid_ttl_amt' in values.keys():
                    values['paid_ttl_amt'] = 0
                if not  'pdc_ttl_amt' in values.keys():
                    values['pdc_ttl_amt'] = 0

                # Adding counter
                total[(i)] = total[(i)] + (during and during[0] or 0)
                values[str(i)] = during and during[0] or 0.0
                if not float_is_zero(values[str(i)], precision_rounding=self.env.user.company_id.currency_id.rounding):
                    at_least_one_amount = True
            values['total'] = sum([values['direction']] + [values[str(i)] for i in range(range_count)])
            # values['pdc_ttl_amt'] = 0
            ## Add for total
            total[(i + 1)] += values['total']
            values['partner_id'] = partner['partner_id']
            if partner['partner_id']:
                browsed_partner = self.env['res.partner'].browse(partner['partner_id'])
                values['name'] = browsed_partner.name and len(browsed_partner.name) >= 45 and browsed_partner.name[
                                                                                             0:40] + '...' or browsed_partner.name

                if account_type[0] ==  'receivable':
                    values['payment_terms'] = sum(
                        term.days for term in browsed_partner.property_payment_term_id.line_ids)
                else:
                    values['payment_terms'] = sum(
                    term.days for term in browsed_partner.property_supplier_payment_term_id.line_ids)
                values['trust'] = browsed_partner.trust
                values['range_count'] = range_count
            else:
                values['name'] = _('Unknown Partner')
                values['payment_terms'] = False
                values['trust'] = False
                values['range_count'] = range_count

            if at_least_one_amount or (self._context.get('include_nullified_amount') and lines[partner['partner_id']]):
                res.append(values)

        return res, total, lines

    @api.model
    def _get_report_values(self, docids, data=None):
        if not data.get('form') or not self.env.context.get('active_model') or not self.env.context.get('active_id'):
            raise UserError(_("Form content is missing, this report cannot be printed."))

        total = []
        model = self.env.context.get('active_model')
        docs = self.env[model].browse(self.env.context.get('active_id'))

        target_move = data['form'].get('target_move', 'all')
        date_from = data['form'].get('date_from', time.strftime('%Y-%m-%d'))

        if data['form']['result_selection'] == 'customer':
            account_type = ['receivable']
        elif data['form']['result_selection'] == 'supplier':
            account_type = ['payable']
        else:
            account_type = ['payable', 'receivable']
        movelines, total, dummy = self._get_partner_move_lines(account_type, date_from, target_move,
                                                               data['form']['period_length'],
                                                               data['form']['period_length_months'],
                                                               data['form']['period_length_type'],
                                                               data['form']['un_even'],
                                                               data['form']['period_length_uneven'],
                                                               data)
        return {
            'doc_ids': self.ids,
            'doc_model': model,
            'data': data['form'],
            'docs': docs,
            'time': time,
            'get_partner_lines': movelines,
            'get_direction': total,
        }

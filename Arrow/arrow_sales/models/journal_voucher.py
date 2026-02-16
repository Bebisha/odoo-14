from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class JournalVoucher(models.Model):
    _name = 'journal.voucher'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    @api.depends('line_id.amount')
    def _compute_amount(self):
        round_curr = self.currency_id.round
        self.amount = sum(round_curr(line.amount) for line in self.line_id)

    @api.depends('amount','rate','cvt_currency_id')
    def _compute_cvt_amount(self):
        for rec in self:
            rec.cvt_amount = 0
            if rec.rate != 0:
                rec.cvt_amount = rec.amount * rec.rate

    def _get_default_currency(self):
        return self.env.company.currency_id.id

    name = fields.Char(string='Journal ID', required=True, copy=False, readonly=True,
                       index=True, default=lambda self: _('New'))
    partner_id = fields.Many2one('res.partner', 'Customer', tracking=True, copy=False)
    move_id = fields.Many2one('account.move', 'Journal entry', readonly=True, tracking=True, copy=False)
    company_id = fields.Many2one('res.company', 'Company', default=lambda self: self.env.company)
    # currency_id = fields.Many2one('res.currency','Currency',related='currency_id',tracking=True)
    journal_id = fields.Many2one('account.journal', 'Journal', tracking=True)
    account_id = fields.Many2one('account.account', 'Account', tracking=True)
    date = fields.Date('Date', default=fields.Date.today(), tracking=True)
    # type = fields.Selection([('income', 'Income/Receipt'), ('expense', 'Expense/Payment')], 'Type',default='income')
    state = fields.Selection([('draft', 'New'), ('post', 'Posted'), ('cancel', 'Cancelled')], 'Status', default='draft',
                             tracking=True)
    note = fields.Text('Note', tracking=True)
    line_id = fields.One2many('journal.voucher.line', 'voucher_id', 'Move Lines', copy=True)
    amount = fields.Monetary('Total Amount', readonly=True, store=True, track_visibility='onchange',
                             compute='_compute_amount', )
    cheq_no = fields.Char('Cheque No')
    cheq_date = fields.Date('Cheque Date')
    journal_type = fields.Selection([
        ('sale', 'Sales'),
        ('purchase', 'Purchase'),
        ('cash', 'Cash'),
        ('bank', 'Bank'),
        ('general', 'Miscellaneous'),
    ],
        help="Select 'Sale' for customer invoices journals.\n" \
             "Select 'Purchase' for vendor bills journals.\n" \
             "Select 'Cash' or 'Bank' for journals that are used in customer or vendor payments.\n" \
             "Select 'General' for miscellaneous operations journals.", related='journal_id.type')
    payment_type = fields.Selection([
        ('manual', 'Manual'),
        ('pdc', 'PDC'),
        ('cheque', 'Cheque'),
    ], default="manual", required='1')
    recipt_payment = fields.Selection([
        ('receipt', 'Receipt'),
        ('payment', 'Payment'),
    ], default="receipt", required='1')
    pdc_date = fields.Date('PDC Date',tracking=True)
    pdc_cleared = fields.Boolean('PDC Cleared', tracking=True, default=False,copy=False)
    heading = fields.Char(string="Heading", compute="_get_heading")
    paid_to = fields.Char(string="Paid To")
    received_from = fields.Char(string="Received From")
    bank_id = fields.Many2one('res.bank', string='Bank', copy=False)
    # currency_id = fields.Many2one('res.currency', store=True, tracking=True, required=True,
    #     string='Currency',
    #     default=_get_default_currency)
    currency_id = fields.Many2one('res.currency', 'Currency', default=_get_default_currency, store=True, tracking=True,
                                  required=True, )
    cvt_currency_id = fields.Many2one('res.currency', 'Currency', store=True, tracking=True, )
    rate = fields.Float()
    cvt_amount = fields.Monetary('Convert Amount', readonly=True, store=True, track_visibility='onchange',
                             compute='_compute_cvt_amount', )

    def button_clear_pdc(self):
        for order in self:
            if not order.pdc_date:
                raise ValidationError("Please fill PDC Clear date")
            company = self.env['res.company'].browse(self._context.get('company_id')) or self.env.company
            lines = []
            for data in order.line_id:
                sign = 1 if data.debit - data.credit >= 0 else -1
                if data.debit > 0:
                    if order.currency_id == order.cvt_currency_id and order.rate != 0:
                        debit = data.debit * order.rate
                    else:
                        debit = order.currency_id._convert(data.debit, order.currency_id, company,
                                                           order.date or fields.Date.context_today(order))
                    vals = {
                        'account_id': data.account_id.id,
                        'partner_id': data.partner_id.id or False,
                        'name': data.label + "-" + str(self.name),
                        'currency_id': order.currency_id.id,
                        'amount_currency': sign * data.debit,
                        'debit': debit,
                        'credit': 0,
                    }
                if data.credit > 0:
                    if order.currency_id == order.cvt_currency_id and order.rate != 0:
                        credit = data.credit * order.rate
                    else:
                        credit = order.currency_id._convert(data.credit, order.currency_id, company,
                                                            order.date or fields.Date.context_today(order))
                    vals = {
                        'account_id': data.account_id.id,
                        'partner_id': data.partner_id.id or False,
                        'name': data.label + "-" + str(self.name),
                        'currency_id': order.currency_id.id,
                        'amount_currency': sign * data.credit,
                        'credit': credit,
                        'debit': 0,
                    }
                if data.credit == 0 and data.debit == 0:
                    raise ValidationError('Please enter non zero values')
                elif data.credit > 0 and data.debit > 0:
                    raise ValidationError("Cant add debit and credit amounts in the same line!")
                else:
                    lines.append((0, 0, vals))
            if order.amount > 0:
                if order.currency_id == order.cvt_currency_id and order.rate != 0:
                    amount = order.amount * order.rate
                else:
                    amount = order.currency_id._convert(order.amount, order.currency_id, company,
                                                        order.date or fields.Date.context_today(order))
                l2 = {
                    'account_id': order.account_id.id,
                    'partner_id': order.partner_id.id or False,
                    'currency_id': order.currency_id.id,
                    'amount_currency': -order.amount,
                    'name': order.name + "-" + str(self.name),
                    'debit': 0,
                    'credit': amount,
                }
            elif order.amount < 0:
                if order.currency_id == order.cvt_currency_id and order.rate != 0:
                    amount = order.amount * order.rate
                else:
                    amount = order.currency_id._convert(order.amount, order.currency_id, company,
                                                        order.date or fields.Date.context_today(order))
                l2 = {
                    'account_id': order.account_id.id,
                    'partner_id': order.partner_id.id or False,
                    'currency_id': order.currency_id.id,
                    'amount_currency': abs(order.amount),
                    'name': 'Receipt' + "-" + str(self.name),
                    'credit': 0,
                    'debit': abs(amount),
                }
            if order.amount != 0:
                lines.append((0, 0, l2))

            if order.move_id:
                self.env['account.move.line'].search([('move_id', '=', order.move_id.id)]).unlink()
                order.move_id.line_ids = lines
                order.move_id.name = False
                order.move_id.date = order.pdc_date if order.payment_type == 'pdc' else order.date
                order.move_id.state = 'posted'
            else:
                values = {
                    'move_type': 'entry',
                    # 'partner_id': order.partner_id.id,
                    'currency_id': order.currency_id.id,
                    'date': order.pdc_date if order.payment_type == 'pdc' else order.date,
                    'journal_id': order.journal_id.id,
                    'line_ids': lines,
                }
                result = self.env['account.move'].create(values)
                order.move_id = result.id
            order.pdc_cleared = True

    def _get_heading(self):
        for each in self:
            if each.journal_type == 'bank' and each.payment_type == 'manual' and each.recipt_payment == 'receipt':
                each.heading = 'Bank Receipt Voucher'
            elif each.journal_type == 'bank' and each.payment_type == 'manual' and each.recipt_payment == 'payment':
                each.heading = 'Bank Payment Voucher'
            elif each.journal_type == 'bank' and each.payment_type == 'pdc' and each.recipt_payment == 'receipt':
                each.heading = 'PDC Receipt Voucher'
            elif each.journal_type == 'bank' and each.payment_type == 'pdc' and each.recipt_payment == 'payment':
                each.heading = 'PDC Payment Voucher'
            elif each.journal_type == 'bank' and each.payment_type == 'cheque' and each.recipt_payment == 'receipt':
                each.heading = 'Bank Receipt Voucher'
            elif each.journal_type == 'bank' and each.payment_type == 'cheque' and each.recipt_payment == 'payment':
                each.heading = 'Bank Payment Voucher'
            elif each.journal_type == 'cash' and each.recipt_payment == 'receipt':
                each.heading = 'Cash Receipt Voucher'
            elif each.journal_type == 'cash' and each.recipt_payment == 'payment':
                each.heading = 'Cash Payment Voucher'
            else:
                each.heading = 'Journal Voucher'

    @api.onchange('journal_id', 'type')
    def onchange_journal_type(self):
        for rec in self:
            if rec.journal_id:
                rec.account_id = rec.journal_id.default_account_id and rec.journal_id.default_account_id.id or False
                rec.journal_type = rec.journal_id.type

    @api.model
    def create(self, vals):
        # overriding the create method to add the sequence
        if vals.get('name', _('New')) == _('New'):
            vals['name'] = self.env['ir.sequence'].next_by_code('journal.voucher') or _('New')
        result = super(JournalVoucher, self).create(vals)
        return result

    def button_post(self):
        for order in self:
            if order.payment_type == 'pdc':
                if order.pdc_cleared == False:
                    raise ValidationError('Sorry..PDC should be cleared to post the voucher')
                else:
                    order.move_id.post()
                    order.state = 'post'
            else:
                company = self.env['res.company'].browse(self._context.get('company_id')) or self.env.company
                lines = []
                for data in order.line_id:
                    sign = 1 if data.debit - data.credit >= 0 else -1
                    if data.debit > 0:
                        if order.currency_id == order.cvt_currency_id and order.rate != 0:
                            debit = data.debit * order.rate
                        else:
                            debit = order.currency_id._convert(data.debit, order.currency_id, company,
                                                                      order.date or fields.Date.context_today(order))
                        vals = {
                            'account_id': data.account_id.id,
                            'partner_id': data.partner_id.id or False,
                            'name': data.label+"-"+str(self.name),
                            'currency_id': order.currency_id.id,
                            'amount_currency': sign * data.debit ,
                            'debit': debit,
                            'credit': 0,
                        }
                    if data.credit > 0:
                        if order.currency_id == order.cvt_currency_id and order.rate != 0:
                            credit = data.credit * order.rate
                        else:
                            credit = order.currency_id._convert(data.credit, order.currency_id, company,
                                                                order.date or fields.Date.context_today(order))
                        vals = {
                            'account_id': data.account_id.id,
                            'partner_id': data.partner_id.id or False,
                            'name': data.label+"-"+str(self.name),
                            'currency_id': order.currency_id.id,
                            'amount_currency': sign * data.credit ,
                            'credit': credit,
                            'debit': 0,
                        }
                    if data.credit == 0 and data.debit == 0:
                        raise ValidationError('Please enter non zero values')
                    elif data.credit > 0 and data.debit > 0:
                        raise ValidationError("Cant add debit and credit amounts in the same line!")
                    else:
                        lines.append((0, 0, vals))
                if order.amount > 0:
                    if order.currency_id == order.cvt_currency_id and order.rate != 0:
                        amount = order.amount * order.rate
                    else:
                        amount = order.currency_id._convert(order.amount, order.currency_id, company,
                                                            order.date or fields.Date.context_today(order))
                    l2 = {
                        'account_id': order.account_id.id,
                        'partner_id': order.partner_id.id or False,
                        'currency_id': order.currency_id.id,
                        'amount_currency': -order.amount ,
                        'name': order.name+"-"+str(self.name),
                        'debit': 0,
                        'credit': amount,
                    }
                elif order.amount < 0:
                    if order.currency_id == order.cvt_currency_id and order.rate != 0:
                        amount = order.amount * order.rate
                    else:
                        amount = order.currency_id._convert(order.amount, order.currency_id, company,
                                                            order.date or fields.Date.context_today(order))
                    l2 = {
                        'account_id': order.account_id.id,
                        'partner_id': order.partner_id.id or False,
                        'currency_id': order.currency_id.id,
                        'amount_currency': abs(order.amount) ,
                        'name': 'Receipt'+"-"+str(self.name),
                        'credit': 0,
                        'debit': abs(amount),
                    }
                if order.amount != 0:
                    lines.append((0, 0, l2))

                if order.move_id:
                    self.env['account.move.line'].search([('move_id', '=', order.move_id.id)]).unlink()
                    order.move_id.line_ids = lines
                    order.move_id.name = False
                    order.move_id.date = order.pdc_date if order.payment_type=='pdc' else  order.date
                    order.move_id.state='posted'
                else:
                    values = {
                        'move_type': 'entry',
                        # 'partner_id': order.partner_id.id,
                        'currency_id': order.currency_id.id,
                        'date': order.pdc_date if order.payment_type=='pdc' else  order.date,
                        'journal_id': order.journal_id.id,
                        'line_ids': lines,
                    }
                    result = self.env['account.move'].create(values)
                    result.action_post()
                    order.move_id = result.id
                order.state = 'post'
        return True

    def cancel(self):
        for order in self:
            order.state = 'cancel'
            if order.move_id:
                order.move_id.button_draft()
                order.move_id.button_cancel()
        return

    def reset(self):
        for order in self:
            order.state = 'draft'
        return


class JournalVoucherLine(models.Model):
    _name = 'journal.voucher.line'
    _inherit = ['mail.thread']

    voucher_id = fields.Many2one('journal.voucher', 'Voucher')
    partner_id = fields.Many2one('res.partner', 'Partner')
    account_id = fields.Many2one('account.account', 'Account')

    label = fields.Char('Label')
    amount = fields.Float('Amount', compute='comp_amount')
    debit = fields.Float('Debit')
    credit = fields.Float('Credit')

    @api.depends('debit', 'credit')
    def comp_amount(self):
        for rec in self:
            rec.amount = rec.debit - rec.credit

    tag_ids = fields.Many2many(comodel_name='account.account.tag', string="Tax Grids",
                               help="Tax tags populating this line")

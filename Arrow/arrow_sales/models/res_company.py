# -*- coding: utf-8 -*-

from datetime import timedelta, datetime
import calendar
import time
from dateutil.relativedelta import relativedelta

from odoo import fields, models, api, _
from odoo.exceptions import ValidationError, UserError, RedirectWarning
from odoo.tools.misc import DEFAULT_SERVER_DATE_FORMAT
from odoo.tools.float_utils import float_round, float_is_zero
from odoo.tools import date_utils



class ResCompany(models.Model):
    _inherit = 'res.company'

    image_iso = fields.Binary('Upload ISO image')
    bank_name = fields.Char('Bank Name')
    account_name = fields.Char('Account Name')
    account_no = fields.Char('Account Number')
    iban_no = fields.Char('IBAN Number')
    swift_code = fields.Char('Swift Code')
    fax = fields.Char('Fax')
    beneficiary = fields.Char('Beneficiary')
    branch = fields.Char('Branch')

    accrual_expense_account = fields.Many2one('account.account', string='Accrual Expense Account',
                                               )
    accrual_liability_account = fields.Many2one('account.account', string='Accrual Liability Account',
                                                )


    po_level1_approval_ids = fields.Many2many('res.users', 'po_approval_level1_rel', string='Approval Level 1')
    po_level2_approval_ids = fields.Many2many('res.users', 'po_approval_level2_rel', string='Approval Level 2')
    po_level3_approval_ids = fields.Many2many('res.users', 'po_approval_level3_rel', string="Approval Level 3")


    po_double_validation_amount_second = fields.Monetary(string='Double validation amount', default=10000,
        help="Minimum amount for which a double validation is required")
    purchase_limit = fields.Float()

from odoo import models, fields, api, _


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    accrual_expense_account = fields.Many2one('account.account',related='company_id.accrual_expense_account',string='Accrual Expense Account',required=True,readonly=False)
    accrual_liability_account = fields.Many2one('account.account',related='company_id.accrual_liability_account',string='Accrual Liability Account',required=True,readonly=False)
    po_double_validation_amount_second = fields.Monetary(related='company_id.po_double_validation_amount_second', string="Second Level Minimum Amount", currency_field='company_currency_id', readonly=False)


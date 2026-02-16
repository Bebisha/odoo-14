from odoo import api, fields, models, _

class ResPartnerBank(models.Model):
    _inherit='res.partner.bank'

    bank_iban = fields.Char('IBAN')
    bank_branch = fields.Char('Branch')

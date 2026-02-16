# -*- coding: utf-8 -*-
from odoo import fields, models, api, _
from odoo.exceptions import UserError
from odoo.tools import float_compare
from odoo.addons import decimal_precision as dp
import logging

class AccountMoveLine(models.Model):
    _inherit ='account.move.line'
    
    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.move_id.manual_currency_rate_active:
            self = self.with_context(override_currency_rate=self.move_id.manual_currency_rate)
        return super(AccountMoveLine, self)._onchange_product_id()

    @api.onchange('quantity', 'discount', 'price_unit', 'tax_ids')
    def _onchange_price_subtotal(self):
        if self.move_id.manual_currency_rate_active:
            self = self.with_context(override_currency_rate=self.move_id.manual_currency_rate)
        return super(AccountMoveLine, self)._onchange_price_subtotal()




    @api.onchange('account_id')
    def _onchange_account_id(self):

        if self.move_id.manual_currency_rate_active:

            self = self.with_context(override_currency_rate=self.move_id.manual_currency_rate)
        return super(AccountMoveLine, self)._onchange_account_id()


class AccountMove(models.Model):
    _inherit ='account.move'
    
    manual_currency_rate_active = fields.Boolean('Apply Manual Exchange')
    manual_currency_rate = fields.Float('Rate', digits=(12, 4))

    def _recompute_tax_lines(self, recompute_tax_base_amount=False):
        if self.manual_currency_rate_active:
            self = self.with_context(override_currency_rate=self.manual_currency_rate)
        return super(AccountMove, self)._recompute_tax_lines()

    def _recompute_dynamic_lines(self, recompute_all_taxes=False, recompute_tax_base_amount=False):
        if self.manual_currency_rate_active:
            self = self.with_context(override_currency_rate=self.manual_currency_rate)
        return super(AccountMove, self)._recompute_dynamic_lines()

    # @api.onchange('manual_currency_rate_active','manual_currency_rate')
    # def onchange_currency_rate(self):
    #     for rec in self:
    #         if rec.manual_currency_rate_active:
    #             # return rec.with_context(override_currency_rate=rec.manual_currency_rate)
    #             # rec._recompute_dynamic_lines()
                # rec._recompute_tax_lines()





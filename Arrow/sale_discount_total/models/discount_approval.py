# -*- coding: utf-8 -*-
#############################################################################
#
#    Cybrosys Technologies Pvt. Ltd.
#
#    Copyright (C) 2019-TODAY Cybrosys Technologies(<https://www.cybrosys.com>).
#    Author: Faslu Rahman(odoo@cybrosys.com)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU AFFERO GENERAL PUBLIC LICENSE (AGPL v3) for more details.
#
#    You should have received a copy of the GNU AFFERO GENERAL PUBLIC LICENSE
#    (AGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
#############################################################################

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class sale_discount(models.Model):
    _inherit = 'sale.order'

    # state = fields.Selection([
    #     ('draft', 'Quotation'),
    #     ('sent', 'Quotation Sent'),
    #     ('waiting', 'Waiting Approval'),
    #     ('waiting_second_approval', 'Waiting Second Approval'),
    #     ('sale', 'Sales Order'),
    #     ('done', 'Locked'),
    #     ('cancel', 'Cancelled'),
    #     ], string='Status', readonly=True, copy=False, index=True, track_visibility='onchange', default='draft')


    # def action_confirm(self):
    #     discnt = 0.0
    #     no_line = 0.0
    #     if self.company_id.so_double_validation == 'two_step':
    #         for line in self.order_line:
    #             no_line += 1
    #             discnt += line.discount
    #         discnt = (discnt / no_line)
    #         if self.company_id.so_double_validation_limit and discnt > self.company_id.so_double_validation_limit:
    #             self.state = 'waiting'
    #             # return True
    #         if self.amount_total > self.env.company.currency_id._convert(
    #                 self.company_id.so_double_validation_amount, self.currency_id, self.company_id,
    #                         self.date_order or fields.Date.today()):
    #             self.write({'state': 'waiting'})
    #         else:
    #             super(sale_discount, self).action_confirm()
    #             # super(sale_discount, self).action_confirm()


    def action_approve(self):
        if self.company_id.so_double_validation == 'two_step':
            if self.user_has_groups('sales_team.group_sale_manager'):
                if self.amount_total > self.env.company.currency_id._convert(
                        self.company_id.so_double_validation_amount_second, self.currency_id, self.company_id,
                        self.date_order or fields.Date.today()):
                    self.write({'state': 'waiting_second_approval','approved_2_by':self.env.user.id})

                else:
                    self.write({'approved_2_by':self.env.user.id})

                    res = super(sale_discount, self).action_confirm()
                    return res
            else:
                raise ValidationError('Sorry..You are not allowed to do this operation..')
            # super(sale_discount, self).action_confirm()
            # return True

    def button_second_level_approve(self):
        if self.company_id.so_double_validation == 'two_step':
            if self.user_has_groups('arrow_sales.group_general_management'):
                self.write({'approved_3_by': self.env.user.id})

                res = super(sale_discount, self).action_confirm()
                return res
            else:
                raise ValidationError('Sorry..You are not allowed to do this operation..')


class Company(models.Model):
    _inherit = 'res.company'

    so_double_validation = fields.Selection([
        ('one_step', 'Confirm sale orders in one step'),
        ('two_step', 'Get 2 levels of approvals to confirm a sale order')
    ], string="Levels of Approvals", default='one_step',
        help="Provide a double validation mechanism for sales discount")

    so_double_validation_limit = fields.Float(string="Percentage of Discount that requires double validation'",
                                  help="Minimum discount percentage for which a double validation is required")

    so_double_validation_amount = fields.Monetary(string='Double validation amount[1]', default=5000,
        help="Minimum amount for which a double validation is required")
    so_double_validation_amount_second = fields.Monetary(string='Double validation amount[2]', default=10000,
        help="Minimum amount for which a double validation is required")
    discount_account_id = fields.Many2one('account.account')

class ResDiscountSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    so_order_approval = fields.Boolean("Sale Order Approval", default=lambda self: self.env.user.company_id.so_double_validation == 'two_step')

    so_double_validation = fields.Selection(related='company_id.so_double_validation',string="Levels of Approvals *", readonly=False)
    so_double_validation_limit = fields.Float(string="Discount limit requires approval in %",
                                              related='company_id.so_double_validation_limit', readonly=False)
    so_double_validation_amount = fields.Monetary(related='company_id.so_double_validation_amount', string="Minimum Amount",readonly=False)
    so_double_validation_amount_second = fields.Monetary(string='Double validation amount', default=10000,
        help="Minimum amount for which a double validation is required")

    discount_account_id = fields.Many2one('account.account',related='company_id.discount_account_id',config_parameter='sale_discount_total.discount_account_id',readonly=False)

    def set_values(self):
        super(ResDiscountSettings, self).set_values()
        self.so_double_validation = 'two_step' if self.so_order_approval else 'one_step'

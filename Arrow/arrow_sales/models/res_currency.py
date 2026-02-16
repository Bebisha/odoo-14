from odoo import api, fields, models, _

class ResCurrency(models.Model):
    _inherit='res.currency'

    # def _get_conversion_rate(self, from_currency, to_currency, company, date):
    #     currency_rates = (from_currency + to_currency)._get_rates(company, date)
    #     res = currency_rates.get(to_currency.id) / currency_rates.get(from_currency.id)
    #     if self._context.get('active_model'):
    #         if self._context.get('active_model') == 'purchase.order':
    #             po = self.env['purchase.order'].browse(self._context.get('active_id'))
    #             if po.picking_ids:
    #                 res = 1 / po.picking_ids[0].currency_rate
    #             else:
    #                 res = 1 / po.currency_rate
    #
    #     if self._context.get('active_model'):
    #         if self._context.get('active_model') == 'stock.picking':
    #             picking = self.env['stock.picking'].browse(self._context.get('active_id'))
    #             if picking:
    #                 res = 1 / picking.currency_rate
    #



        # return res
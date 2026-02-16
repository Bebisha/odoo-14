# -*- coding: utf-8 -*-
from odoo import models, fields, api


class SoWizard(models.TransientModel):
    _name = "so.wizard"
    _description = "SO Wizard"

    @api.model
    def default_get(self, field_list):
        res = super(SoWizard, self).default_get(field_list)
        company = self.env.user.company_id
        context = dict(self._context or {})
        active_id = context.get('active_id', False)
        obj = self.env['sale.order'].browse([active_id])
        res.update(
            {
                "currency_rate": 1,
                "currency_id": obj.currency_id.id
            }
        )
        return res

    @api.onchange('currency_id')
    def get_data(self):
        for data in self:
            context = dict(self._context or {})
            active_id = context.get('active_id', False)
            # data.currency_rate = data.currency_id.rate
            data.sale_id = active_id

    sale_id = fields.Many2one('sale.order', string="Sale Id",)
    currency_id = fields.Many2one('res.currency', string="Currency")
    currency_rate = fields.Float("Currency Rate",readonly=0)
    with_cpo_seq = fields.Boolean('With CPO Sequence',default=False)

    # def print_report(self,context=None):
    #     context = dict(self._context or {})
    #     active_id = context.get('active_id', False)
    #     if context is None:
    #         context = {}
    #     data = {
    #         'model': 'so.wizard',
    #         'form': self.read()[0],
    #     }
    #     sale_id = self.env['sale.order'].search([('id', '=', self.sale_id.id)])
    #     data['docs'] = sale_id
    #     return self.env.ref('arrow_sales.report_so_appointment').report_action(sale_id, data=data)

    def print_report(self, context=None):
        self.ensure_one()
        data = {'ids': self.env.context.get('active_ids', [])}
        res = self.read()
        sale_id = self.env['sale.order'].search([('id', '=', self.env.context.get('active_ids', [0]))])
        res = res and res[0] or {}
        data.update({'form': res})
        data.update({'currency': self.currency_id.name})
        # data['docs'] =  sale_id.id
        # data['currency'] =  self.currency_id.name
        if self.with_cpo_seq:
            cpo_list = []
            for line in sale_id.order_line:
                if cpo_list:
                    list_found = False
                    for cpo_item in cpo_list:
                        if line.cpo_sequence == cpo_item['cpo_sequence']:
                            new_qty = cpo_item['product_uom_qty'] + line.product_uom_qty
                            cpo_item['product_uom_qty'] = new_qty
                            list_found = True
                            break
                    if not list_found:
                        cpo_list.append({
                            'cpo_sequence':line.cpo_sequence,
                            'name':line.name,
                            'item_code':line.product_id.default_code,
                            'weight':line.product_id.weight,
                            'origin':line.product_id.origin_id.name,
                            'uom':line.product_uom.name,
                            'price_unit':line.price_unit,


                            'product_uom_qty':line.product_uom_qty
                        })

                else:
                    cpo_list.append({
                        'cpo_sequence': line.cpo_sequence,
                        'name': line.name,
                        'item_code': line.product_id.default_code,
                        'weight': line.product_id.weight,
                        'origin': line.product_id.origin_id.name,
                        'uom': line.product_uom.name,
                        'price_unit': line.price_unit,

                        'product_uom_qty': line.product_uom_qty
                    })
            data['form']['cpo_list'] = cpo_list

            return self.env.ref('arrow_sales.report_so_appointment_cpo').report_action(self, data=data)
        else:
            return self.env.ref('arrow_sales.report_so_appointment').report_action(self, data=data)



    def print_xls_report(self):
        self.ensure_one()

        data = {'ids': self.env.context.get('active_ids', [])}
        res = self.read()
        sale_id = self.env['sale.order'].search([('id', '=', self.env.context.get('active_ids', [0]))])
        res = res and res[0] or {}
        data.update({'form': res})
        data.update({'currency': self.currency_id.name})
        return self.env.ref('arrow_sales.report_so_appointment_xls').report_action(self, data=data)

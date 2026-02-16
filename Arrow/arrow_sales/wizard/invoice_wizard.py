# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class InvoiceWizard(models.TransientModel):
    _name = "invoice.wizard"
    _description = "Invoice Wizard"

    @api.onchange('invoice_id')
    def get_data(self):
        for data in self:
            context = dict(self._context or {})
            active_id = context.get('active_id', False)

            data.invoice_id = active_id

    @api.model
    def default_get(self, field_list):
        res = super(InvoiceWizard, self).default_get(field_list)
        company = self.env.user.company_id
        context = dict(self._context or {})
        active_id = context.get('active_id', False)
        obj = self.env['account.move'].browse([active_id])
        res.update(
            {
                "currency_rate": 1,
                "currency_id": obj.currency_id.id
            }
        )
        return res


    invoice_id = fields.Many2one('account.move', string="Invoice Id",)
    invoice_id_no = fields.Integer(string="Invoice Id",related='invoice_id.id')
    currency_id = fields.Many2one('res.currency', string="Currency")
    currency_rate = fields.Float("Currency Rate",readonly=0)
    with_cpo_seq = fields.Boolean('With CPO Sequence',default=False)



    def print_report(self, context=None):
        self.ensure_one()
        data = {'ids': self.env.context.get('active_ids', [])}
        res = self.read()
        invoice_id = self.env['account.move'].search([('id', '=', self.env.context.get('active_ids'))])
        res = res and res[0] or {}
        data.update({'form': res})
        data.update({'currency': self.currency_id.name})
        data.update({'invoice_id_no': self.invoice_id_no})
        if self.with_cpo_seq:
            cpo_list = []
            for line in invoice_id.invoice_line_ids:
                if cpo_list:
                    list_found = False
                    for cpo_item in cpo_list:
                        if line.cpo_sequence == cpo_item['cpo_sequence']:
                            new_qty = cpo_item['quantity'] + line.quantity
                            cpo_item['quantity'] = new_qty
                            price_subtotal_wo_disc_new = cpo_item['price_subtotal_wo_disc'] + line.price_subtotal_wo_disc
                            cpo_item['price_subtotal_wo_disc']  = price_subtotal_wo_disc_new
                            list_found = True
                            break
                    if not list_found:
                        cpo_list.append({
                            'cpo_sequence': line.cpo_sequence,
                            'name': (line.product_id.name if line.product_id else line.name) + ' ' + (line.product_id.default_code if line.product_id else '-'),
                            'kg_per_feet': line.product_id.kg_per_feet*line.quantity,
                            'price_subtotal_wo_disc': line.price_subtotal_wo_disc,
                            'uom': line.product_uom_id.name,
                            'price_unit': line.price_unit,

                            'quantity': line.quantity
                        })

                else:
                    cpo_list.append({
                        'cpo_sequence': line.cpo_sequence,
                        'name': (line.product_id.name if line.product_id else line.name) + ' ' + (line.product_id.default_code if line.product_id else '-'),
                        'kg_per_feet': line.product_id.kg_per_feet * line.quantity,
                        'price_subtotal_wo_disc': line.price_subtotal_wo_disc,
                        'uom': line.product_uom_id.name,
                        'price_unit': line.price_unit,

                        'quantity': line.quantity
                    })
            data['form']['cpo_list'] = cpo_list
            res = self.env.ref('arrow_sales.report_invoice_appointment_cpo').report_action(self, data=data)
        else:
            res = self.env.ref('arrow_sales.report_invoice_appointment').report_action(self, data=data)
        return res

    def print_xls_report(self, context=None):
        self.ensure_one()
        data = {'ids': self.env.context.get('active_ids', [])}
        res = self.read()
        invoice_id = self.env['account.move'].search([('id', '=', self.env.context.get('active_ids'))])
        res = res and res[0] or {}
        data.update({'form': res})
        data.update({'currency': self.currency_id.name})
        data.update({'invoice_id_no': self.invoice_id_no})
        return self.env.ref('arrow_sales.report_invoice_appointment_xls').report_action(self, data=data)



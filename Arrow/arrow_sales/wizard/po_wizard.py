# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class PoWizard(models.TransientModel):
    _name = "po.wizard"
    _description = "PO Wizard"

    @api.model
    def default_get(self, field_list):
        res = super(PoWizard, self).default_get(field_list)
        company = self.env.user.company_id
        context = dict(self._context or {})
        active_id = context.get('active_id', False)
        obj = self.env['purchase.order'].browse([active_id])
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
            data.po_id = active_id


    po_id = fields.Many2one('purchase.order', string="Purchase Id",)
    currency_id = fields.Many2one('res.currency', string="Currency",)
    currency_rate = fields.Float("Currency Rate",readonly=0)


    def print_report(self, context=None):
        # if self.currency_id == self.po_id.currency_id:
        #     raise ValidationError(_('Currency same as PO!!'))
        self.ensure_one()
        ids = [self.po_id and self.po_id.id] or []
        data = {'ids': ids}
        res = self.read()
        res = res and res[0] or {}
        data.update({'form': res})
        data.update({'currency': self.currency_id.name})
        return self.env.ref('arrow_sales.report_po_appointment').report_action(self, data=data)



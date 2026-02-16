
from odoo import _, fields,api, models
from odoo.exceptions import UserError
from ast import literal_eval
import logging



class PrintWizard(models.TransientModel):
    _name = 'inventory.print'

    options = fields.Selection([('delivery_slip','Delivery Slip'),('delivery_slip_wt_cpo','Delivery Slip With CPO'),('delivery_slip_wot_price','Delivery Slip Without Price')],default='delivery_slip')
    del_options = fields.Selection([('delivery_slip_wt_cpo','Delivery Slip With CPO'),('with_boe','With BOE')],default='delivery_slip_wt_cpo')    
    picking_type= fields.Selection([('incoming','Inc'),('outgoing','Out')])



    def submit_to_print(self):
        self.ensure_one()
        data = {'ids': self.env.context.get('active_ids', [])}
        res = self.read()
        res = res and res[0] or {}
        data.update({'form': res})
        if self.picking_type == 'incoming':
            if self.options == 'delivery_slip':
                return self.env.ref('stock.action_report_delivery').report_action(self.env['stock.picking'].browse(self._context.get('active_ids', [])))
            if self.options == 'delivery_slip_wt_cpo':
                return self.env.ref('arrow_sales.action_report_delivery_with_cpo').report_action(self.env['stock.picking'].browse(self._context.get('active_ids', [])))
            if self.options == 'delivery_slip_wot_price':
                return self.env.ref('arrow_sales.action_report_delivery_wo_price').report_action(self.env['stock.picking'].browse(self._context.get('active_ids', []))) 
        elif self.picking_type == 'outgoing':
            if self.del_options == 'delivery_slip_wt_cpo':
                return self.env.ref('arrow_sales.action_report_delivery_with_cpo').report_action(self.env['stock.picking'].browse(self._context.get('active_ids', [])))
            if self.del_options == 'with_boe':
                return self.env.ref('arrow_sales.action_report_delivery_with_boe').report_action(self.env['stock.picking'].browse(self._context.get('active_ids', [])))
                        

    
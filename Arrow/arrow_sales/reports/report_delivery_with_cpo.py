#-*- coding:utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, models

class DeliveryCPOReport(models.AbstractModel):
    _name = 'report.arrow_sales.report_picking_cpo'
    _description = 'Picking CPO Report'


    def moves_with_cpo(self,picking_id):
        cpo_list = []
        picking = self.env['stock.picking'].browse([picking_id])

        for line in picking.move_ids_without_package:
            if cpo_list:
                list_found = False
                for cpo_item in cpo_list:
                    if line.cpo_sequence == cpo_item['cpo_sequence']:
                        new_qty = cpo_item['product_uom_qty'] + line.product_uom_qty
                        cpo_item['product_uom_qty'] = new_qty

                        quantity_done_new = cpo_item['quantity_done'] + line.quantity_done
                        cpo_item['quantity_done'] = quantity_done_new

                        price_subtotal_new =  cpo_item['price_subtotal'] + line.price_subtotal
                        cpo_item['price_subtotal'] = price_subtotal_new
                        list_found = True
                        break
                if not list_found:
                    cpo_list.append({
                        'cpo_sequence': line.cpo_sequence,
                        'name': line.product_id.name + '' + line.product_id.default_code,
                        'quantity_done': line.quantity_done,
                        'uom': line.product_uom.name,
                        'price_unit': line.price_unit,
                        'price_subtotal':line.price_subtotal,

                        'product_uom_qty': line.product_uom_qty
                    })

            else:
                cpo_list.append({
                    'cpo_sequence': line.cpo_sequence,
                    'name': line.product_id.name + '' + line.product_id.default_code,
                    'quantity_done': line.quantity_done,
                    'uom': line.product_uom.name,
                    'price_unit': line.price_unit,
                    'price_subtotal': line.price_subtotal,

                    'product_uom_qty': line.product_uom_qty
                })
        return cpo_list

    @api.model
    def _get_report_values(self, docids, data=None):
        pickings = self.env['stock.picking'].browse(docids)

        return {
            'doc_ids': docids,
            'doc_model': 'hr.payslip',
            'docs': pickings,
            'data': data,
            'cpo_list':self.moves_with_cpo,

        }
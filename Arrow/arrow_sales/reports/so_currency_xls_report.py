from odoo import models,_,api
import xlsxwriter

class SOCurrencyReport(models.AbstractModel):
    _name = 'report.arrow_sales.so_currency_xls_report'

    _inherit = 'report.report_xlsx.abstract'

    def _get_report_name(self):
        return ('SO Report')

    def generate_xlsx_report(self, workbook, data, records):

        with_cpo_seq = data['form']['with_cpo_seq']

        sale_id  = data['form']['sale_id'][0]
        sale_obj = self.env['sale.order'].browse([sale_id])
        format_header = workbook.add_format({'bold': 1, 'border': 0, 'align': 'center', 'valign': 'vcenter'})
        format_header_date = workbook.add_format({'bold': 1, 'border': 0, 'align': 'center', 'valign': 'vcenter', 'num_format': 'dd/mm/yyyy'})

        cell_ttl_num_format = workbook.add_format({'border': 1, 'align': 'center', })
        cell_ttl_text_format = workbook.add_format({'border': 0, 'align': 'center', })
        cell_num_format = workbook.add_format({'border': 0, 'align': 'center', })
        cell_text_format = workbook.add_format({'border': 0, 'align': 'left', })

        worksheet = workbook.add_worksheet(self._get_report_name()[:31])
        row = column = 0
        worksheet.merge_range(row, column, row, column + 9, sale_obj.name, format_header)
        row += 1
        row += 1

        ##header Details
        worksheet.write(row,column,'M/s',format_header)
        worksheet.write(row,column+1,sale_obj.partner_id.name,format_header)


        worksheet.write(row, column+8, 'No', format_header)
        worksheet.write(row, column + 9, sale_obj.name, format_header)

        row += 1
        doc = sale_obj
        worksheet.write(row, column, 'PO', format_header)
        worksheet.write(row, column + 1, 'P.O.Box:'+(doc.partner_id.zip or '')+','+(doc.partner_id.street or '')+','+(doc.partner_id.street2 or '')+','+(doc.partner_id.city or '')+','+(doc.partner_id.state_id.name or '')+','+(doc.partner_id.country_id.name or '')+', TEL:'+(doc.partner_id.phone or ''), format_header)

        worksheet.write(row, column + 8, 'Date', format_header)
        worksheet.write(row, column + 9, sale_obj.date_order, format_header_date)

        row += 1
        row += 1

        worksheet.write(row, column, 'SL.No', format_header)
        worksheet.write(row, column + 1, 'Item Code', format_header)
        worksheet.write(row, column + 2, 'Weight in Tons', format_header)
        worksheet.write(row, column + 3, 'Rate in Tons', format_header)

        worksheet.write(row, column + 4, 'Description', format_header)
        worksheet.write(row, column + 5, 'Origin', format_header)
        worksheet.write(row, column + 6, 'Unit', format_header)
        worksheet.write(row, column + 7, 'Qty', format_header)
        worksheet.write(row, column + 8, 'Rate', format_header)
        worksheet.write(row, column + 9, 'Amount', format_header)
        count = 0
        row += 1

        if with_cpo_seq:
            cpo_list = []
            for line in sale_obj.order_line:
                if cpo_list:
                    list_found = False

                    for cpo_item in cpo_list:
                        if line.cpo_sequence == cpo_item['cpo_sequence']:
                            new_qty = cpo_item['quantity'] + line.product_uom_qty
                            cpo_item['quantity'] = new_qty
                            price_subtotal_wo_disc_new = cpo_item['price_subtotal_wo_disc'] + line.price_subtotal_wo_disc
                            cpo_item['price_subtotal_wo_disc'] = price_subtotal_wo_disc_new

                            price_subtotal_new = cpo_item['price_subtotal'] + line.price_subtotal
                            cpo_item['price_subtotal'] = price_subtotal_new
                            list_found = True
                            break
                    if not list_found:
                        cpo_list.append({
                            'cpo_sequence': line.cpo_sequence,
                            'default_code': line.product_id.default_code,
                            'weight':line.product_id.weight,
                            'rate_in_ton':line.rate_in_ton,
                            'name':line.name,
                            'product_uom':line.product_uom.name,
                            'quantity':line.product_uom_qty,
                            'price_unit':line.price_unit,
                            'price_subtotal':line.price_subtotal,
                            'price_subtotal_wo_disc':line.price_subtotal_wo_disc,
                        })

                else:
                    cpo_list.append({
                        'cpo_sequence': line.cpo_sequence,
                        'default_code': line.product_id.default_code,
                        'weight': line.product_id.weight,
                        'rate_in_ton': line.rate_in_ton,
                        'name': line.name,
                        'product_uom': line.product_uom.name,
                        'quantity': line.product_uom_qty,
                        'price_unit': line.price_unit,
                        'price_subtotal': line.price_subtotal,
                        'price_subtotal_wo_disc': line.price_subtotal_wo_disc,
                    })
            for line in cpo_list:
                count += 1
                worksheet.write(row, column, line['cpo_sequence'], cell_num_format)
                worksheet.write(row, column + 1, line['default_code'], cell_text_format)
                worksheet.write(row, column + 2, line['weight'], cell_num_format)
                worksheet.write(row, column + 3, line['rate_in_ton'], cell_num_format)
                worksheet.write(row, column + 4, line['name'], cell_text_format)
                worksheet.write(row, column + 5, line['product_uom'], cell_text_format)
                worksheet.write(row, column + 6, line['quantity'], cell_num_format)
                worksheet.write(row, column + 7, line['price_unit'], cell_num_format)
                worksheet.write(row, column + 8, line['price_subtotal'], cell_num_format)
                worksheet.write(row, column + 9, line['price_subtotal_wo_disc'], cell_num_format)
                row += 1

        else:
            for line in sale_obj.order_line:
                count += 1
                worksheet.write(row, column, count  , cell_num_format)
                worksheet.write(row, column + 1, line.product_id.default_code, cell_text_format)
                worksheet.write(row, column + 2, line.product_id.weight, cell_num_format)
                worksheet.write(row, column + 3, line.rate_in_ton, cell_num_format)

                worksheet.write(row, column + 4, line.name, cell_text_format)
                worksheet.write(row, column + 5, line.product_uom.name, cell_text_format)
                worksheet.write(row, column + 6, line.product_uom_qty, cell_num_format)
                worksheet.write(row, column + 7, line.price_unit, cell_num_format)
                worksheet.write(row, column + 8, line.price_subtotal, cell_num_format)
                worksheet.write(row, column + 9, line.price_subtotal_wo_disc, cell_num_format)

                row += 1

        if sale_obj.discount_type:
            type = 'Percentage'
        else:
            type = 'Amount'
        row = row + 1
        worksheet.merge_range(row, column, row, column + 1, "Discount Type:", cell_text_format)
        worksheet.write(row, column + 2, type, cell_num_format)
        worksheet.merge_range(row, column + 4, row, column + 8, "Untaxed Amount:", cell_text_format)
        worksheet.write(row, column + 9, sale_obj.amount_untaxed, cell_num_format)

        row = row + 1
        worksheet.merge_range(row, column, row, column + 1, "Discount Rate:", cell_text_format)
        worksheet.write(row, column + 2, sale_obj.discount_rate, cell_num_format)
        worksheet.merge_range(row, column + 4, row, column + 8, "Discount:", cell_text_format)
        worksheet.write(row, column + 9, sale_obj.amount_discount, cell_num_format)

        row = row + 1
        worksheet.merge_range(row, column + 4, row, column + 8, "Other Charges:", cell_text_format)
        worksheet.write(row, column + 9, sale_obj.amount_other_charges, cell_num_format)

        row = row + 1
        worksheet.merge_range(row, column + 4, row, column + 8, "Tax 5%:", cell_text_format)
        worksheet.write(row, column + 9, sale_obj.amount_tax, cell_num_format)

        row = row + 1
        worksheet.merge_range(row, column + 4, row, column + 8, "Total:", cell_ttl_text_format)
        worksheet.write(row, column + 9, sale_obj.amount_total, cell_ttl_text_format)
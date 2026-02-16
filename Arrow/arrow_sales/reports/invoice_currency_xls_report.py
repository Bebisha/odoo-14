from odoo import models,_,api
import xlsxwriter

class InvoiceCurrencyReport(models.AbstractModel):
    _name = 'report.arrow_sales.invoice_currency_xls_report'

    _inherit = 'report.report_xlsx.abstract'

    def _get_report_name(self):
        return ('SO Report')

    def generate_xlsx_report(self, workbook, data, records):
        wizard_currency_id = data['form']['currency_id']
        wizard_currency_obj = self.env['res.currency'].search([('name','=',wizard_currency_id)])
        wizard_currency_rate= data['form']['currency_rate']
        with_cpo_seq = data['form']['with_cpo_seq']
        invoice_id  = data['form']['invoice_id'][0]
        invoice_obj = self.env['account.move'].browse([invoice_id])
        if invoice_obj.currency_id == wizard_currency_obj:
            conv_rate = 1
        else:
            conv_rate = wizard_currency_rate
        format_header = workbook.add_format({'bold': 1, 'border': 0, 'align': 'center', 'valign': 'vcenter'})
        format_header_date = workbook.add_format({'bold': 1, 'border': 0, 'align': 'center', 'valign': 'vcenter', 'num_format': 'dd/mm/yyyy'})

        cell_ttl_num_format = workbook.add_format({'border': 1, 'align': 'center', })
        cell_ttl_text_format = workbook.add_format({'border': 0, 'align': 'center', })
        cell_num_format = workbook.add_format({'border': 0, 'align': 'center', })
        cell_text_format = workbook.add_format({'border': 0, 'align': 'left', })

        worksheet = workbook.add_worksheet(self._get_report_name()[:31])
        row = column = 0
        worksheet.merge_range(row, column, row, column + 9, invoice_obj.name, format_header)
        row += 1
        row += 1

        ##header Details
        worksheet.write(row, column, 'M/s', format_header)
        worksheet.write(row, column + 1, invoice_obj.partner_id.name, format_header)

        worksheet.write(row, column + 8, 'No', format_header)
        worksheet.write(row, column + 9, invoice_obj.name, format_header)

        row += 1
        doc = invoice_obj
        worksheet.write(row, column, 'PO', format_header)
        worksheet.write(row, column + 1,
                        'P.O.Box:' + (doc.partner_id.zip or '') + ',' + (doc.partner_id.street or '') + ',' + (
                                    doc.partner_id.street2 or '') + ',' + (doc.partner_id.city or '') + ',' + (
                                    doc.partner_id.state_id.name or '') + ',' + (
                                    doc.partner_id.country_id.name or '') + ', TEL:' + (doc.partner_id.phone or ''),
                        format_header)

        worksheet.write(row, column + 8, 'Date', format_header)
        worksheet.write(row, column + 9, invoice_obj.invoice_date, format_header_date)

        row += 1
        row += 1


        worksheet.write(row, column, 'SL.No', format_header)
        worksheet.write(row, column + 1, 'Product', format_header)
        worksheet.write(row, column + 2, 'Label', format_header)
        worksheet.write(row, column + 3, 'Account', format_header)
        worksheet.write(row, column + 4, 'Quantity', format_header)
        worksheet.write(row, column + 5, 'UoM', format_header)
        worksheet.write(row, column + 6, 'Price', format_header)
        worksheet.write(row, column + 7, 'Discount', format_header)
        worksheet.write(row, column + 8, 'Subtotal', format_header)
        worksheet.write(row, column + 9, 'Subtotal (W/O Discount)', format_header)
        count = 0
        row += 1
        if with_cpo_seq:
            cpo_list = []
            for line in invoice_obj.invoice_line_ids:
                if cpo_list:
                    list_found = False

                    for cpo_item in cpo_list:

                        if line.cpo_sequence == cpo_item['cpo_sequence']:
                            new_qty = cpo_item['quantity'] + line.quantity
                            cpo_item['quantity'] = new_qty
                            price_subtotal_wo_disc_new = cpo_item['price_subtotal_wo_disc'] + line.price_subtotal_wo_disc
                            cpo_item['price_subtotal_wo_disc'] = price_subtotal_wo_disc_new*conv_rate

                            price_subtotal_new = cpo_item['price_subtotal'] + line.price_subtotal
                            cpo_item['price_subtotal'] = price_subtotal_new*conv_rate
                            list_found = True
                    if not list_found:
                        cpo_list.append({
                            'cpo_sequence': line.cpo_sequence,
                            'name': line.product_id.name + ' ' + line.product_id.default_code,
                            'kg_per_feet': line.product_id.kg_per_feet * line.quantity,
                            'price_subtotal_wo_disc': line.price_subtotal_wo_disc*conv_rate,
                            'uom': line.product_uom_id.name,
                            'price_unit': line.price_unit*conv_rate,
                            'price_subtotal': line.price_subtotal*conv_rate,

                            'quantity': line.quantity
                        })

                else:
                    cpo_list.append({
                        'cpo_sequence': line.cpo_sequence,
                        'name': line.product_id.name + ' ' + line.product_id.default_code,
                        'kg_per_feet': line.product_id.kg_per_feet * line.quantity,
                        'price_subtotal_wo_disc': line.price_subtotal_wo_disc*conv_rate,
                        'uom': line.product_uom_id.name,
                        'price_unit': line.price_unit*conv_rate,
                        'price_subtotal': line.price_subtotal*conv_rate,

                        'quantity': line.quantity
                    })

        basic_tot = hra_tot = ta_tot = oth_tot = gross_tot = lp_tot = af_tot = ot_tot = other_tot = lwp_tot = oadd_tot = mob_tot = loan_tot = oded_tot = ded_tot = net_tot = 0
        if with_cpo_seq:
            for line in cpo_list:
                count += 1
                worksheet.write(row, column, line['cpo_sequence'], cell_num_format)
                worksheet.write(row, column + 1, line['name'], cell_text_format)
                worksheet.write(row, column + 2, line['name'], cell_text_format)
                worksheet.write(row, column + 3, '', cell_text_format)
                worksheet.write(row, column + 4, line['quantity'], cell_num_format)
                worksheet.write(row, column + 5, line['uom'], cell_text_format)
                worksheet.write(row, column + 6, line['price_unit'], cell_num_format)
                worksheet.write(row, column + 7, '', cell_text_format)
                worksheet.write(row, column + 8, line['price_subtotal'], cell_num_format)
                worksheet.write(row, column + 9,line['price_subtotal_wo_disc'], cell_num_format)
                row += 1
        else:
            for line in invoice_obj.invoice_line_ids:
                count += 1
                worksheet.write(row, column, count, cell_num_format)
                worksheet.write(row, column + 1, line.product_id.name, cell_text_format)
                worksheet.write(row, column + 2, line.name, cell_text_format)
                worksheet.write(row, column + 3, line.account_id.name, cell_text_format)
                worksheet.write(row, column + 4, line.quantity, cell_num_format)
                worksheet.write(row, column + 5, line.product_uom_id.name, cell_text_format)
                worksheet.write(row, column + 6, line.price_unit*conv_rate, cell_num_format)
                worksheet.write(row, column + 7, line.discount*conv_rate, cell_text_format)
                worksheet.write(row, column + 8, line.price_subtotal*conv_rate, cell_num_format)
                worksheet.write(row, column + 9, line.price_subtotal_wo_disc*conv_rate, cell_num_format)
                row += 1
        if invoice_obj.discount_type:
            type = 'Percentage'
        else:
            type = 'Amount'
        row = row + 1
        worksheet.merge_range(row, column, row, column + 1, "Discount Type:", cell_text_format)
        worksheet.write(row, column + 2, type, cell_num_format)
        worksheet.merge_range(row, column + 4, row, column + 8, "Untaxed Amount:", cell_text_format)
        worksheet.write(row, column + 9, invoice_obj.amount_untaxed*conv_rate, cell_num_format)

        row = row + 1
        worksheet.merge_range(row, column, row, column + 1, "Discount Rate:", cell_text_format)
        worksheet.write(row, column + 2, invoice_obj.discount_rate, cell_num_format)
        worksheet.merge_range(row, column + 4, row, column + 8, "Discount:", cell_text_format)
        worksheet.write(row, column + 9, invoice_obj.amount_discount*conv_rate, cell_num_format)

        row = row + 1
        worksheet.merge_range(row, column + 4, row, column + 8, "Other Charges:", cell_text_format)
        worksheet.write(row, column + 9, invoice_obj.amount_other_charges*conv_rate, cell_num_format)

        row = row + 1
        worksheet.merge_range(row, column + 4, row, column + 8, "Tax 5%:", cell_text_format)
        worksheet.write(row, column + 9, invoice_obj.amount_tax*conv_rate, cell_num_format)

        row = row + 1
        worksheet.merge_range(row, column + 4, row, column + 8, "Total:", cell_ttl_text_format)
        worksheet.write(row, column + 9, invoice_obj.amount_total*conv_rate, cell_ttl_text_format)
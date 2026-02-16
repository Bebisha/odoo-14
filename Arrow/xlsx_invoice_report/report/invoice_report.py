from odoo import models
import string


class InvoicelReport(models.AbstractModel):
    _name = 'report.xlsx_invoice_report.xlsx_invoice_report'
    _inherit = 'report.report_xlsx.abstract'

    def _get_report_name(self):
        return ('General Report')

    def generate_xlsx_report(self, workbook, data, lines):
        format_header = workbook.add_format({'bold': 1, 'border': 0, 'align': 'center', 'valign': 'vcenter'})

        cell_ttl_num_format = workbook.add_format({'border': 1,'align': 'center',})
        cell_ttl_text_format = workbook.add_format({'border': 0,'align': 'center',})
        cell_num_format = workbook.add_format({'border': 0,'align': 'center',})
        cell_text_format = workbook.add_format({'border': 0,'align': 'left',})

        worksheet = workbook.add_worksheet(self._get_report_name()[:31])
        row = column = 0
        worksheet.merge_range(row, column, row, column + 9, lines.name,format_header)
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
        count=0
        row += 1
        basic_tot = hra_tot = ta_tot = oth_tot = gross_tot = lp_tot = af_tot = ot_tot = other_tot = lwp_tot = oadd_tot = mob_tot = loan_tot = oded_tot = ded_tot = net_tot = 0
        for line in lines.invoice_line_ids:
            count += 1
            worksheet.write(row, column, count, cell_num_format)
            worksheet.write(row, column + 1, line.product_id.name, cell_text_format)
            worksheet.write(row, column + 2, line.name, cell_text_format)
            worksheet.write(row, column + 3, line.account_id.name, cell_text_format)
            worksheet.write(row, column + 4, line.quantity, cell_num_format)
            worksheet.write(row, column + 5, line.product_uom_id.name, cell_text_format)
            worksheet.write(row, column + 6, line.price_unit, cell_num_format)
            worksheet.write(row, column + 7, line.discount, cell_text_format)
            worksheet.write(row, column + 8, line.price_subtotal, cell_num_format)
            worksheet.write(row, column + 9, line.price_subtotal_wo_disc, cell_num_format)
            row += 1

        if lines.discount_type: type='Percentage'
        else: type='Amount'
        row = row + 1
        worksheet.merge_range(row, column, row, column + 1, "Discount Type:", cell_text_format)
        worksheet.write(row, column + 2, type, cell_num_format)
        worksheet.merge_range(row, column+4, row, column + 8, "Untaxed Amount:", cell_text_format)
        worksheet.write(row, column + 9, lines.amount_untaxed, cell_num_format)

        row = row + 1
        worksheet.merge_range(row, column, row, column + 1, "Discount Rate:", cell_text_format)
        worksheet.write(row, column + 2, lines.discount_rate, cell_num_format)
        worksheet.merge_range(row, column+4, row, column + 8, "Discount:", cell_text_format)
        worksheet.write(row, column + 9, lines.amount_discount, cell_num_format)

        row = row + 1
        worksheet.merge_range(row, column+4, row, column + 8, "Other Charges:", cell_text_format)
        worksheet.write(row, column + 9, lines.amount_other_charges, cell_num_format)

        row = row + 1
        worksheet.merge_range(row, column+4, row, column + 8, "Tax 5%:",  cell_text_format)
        worksheet.write(row, column + 9, lines.amount_tax, cell_num_format)

        row = row + 1
        worksheet.merge_range(row, column+4, row, column + 8, "Total:", cell_ttl_text_format)
        worksheet.write(row, column + 9, lines.amount_total, cell_ttl_text_format)

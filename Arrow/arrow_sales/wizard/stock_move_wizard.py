# -*- coding: utf-8 -*-
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
import time
from odoo.tools import float_is_zero
from datetime import date, datetime
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError, UserError
from odoo.tools import float_repr
from odoo.tools.misc import xlwt
import io
import base64
import operator
import itertools
from odoo.tools import date_utils

import json

try:
    from odoo.tools.misc import xlsxwriter
except ImportError:
    import xlsxwriter


class StockMoveWizard(models.TransientModel):
    """In Out Ledger Wizard."""

    _name = 'stock.move.wizard'
    _description = 'Stock Report'

    date_start = fields.Date(required=True, default=date.today().strftime('%Y-01-01'))
    date_end = fields.Date(required=True, default=fields.Date.to_string(date.today()))
    company_id = fields.Many2one('res.company', default=lambda self: self.env.user.company_id, string='Company')
    default_code = fields.Char('Internal Reference')
    categ_ids = fields.Many2many('product.category', string='Product Category')
    file_name = fields.Char('File Name')

    # Upon clicking the print button, the print_xlsx() function in the python file gets executed
    def print_xlsx(self):
        if not self.date_start:
            raise UserError(_("Please enter start date"))
        if not self.date_end:
            raise UserError(_("Please enter end date"))
        data = {
            'date_start': self.date_start,
            'date_end': self.date_end,
            'default_code': self.default_code,
            'categ_ids': self.categ_ids.ids,
        }
        return {
            'type': 'ir.actions.report',
            'data': {'model': 'stock.move.wizard',
                     'options': json.dumps(data, default=date_utils.json_default),
                     'output_format': 'xlsx',
                     'report_name': 'Stock Report',
                     },
            'report_type': 'xlsx',
        }

    # The controller calls get_xlsx_report() function in the wizard python file since output format is 'xlsx' in print function of wizard
    def get_xlsx_report(self, data, response):
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})

        # Add formating for cells in excel
        style_specification_data_blue = workbook.add_format()
        style_specification_data_blue.set_fg_color('#9ACEEB')
        style_specification_data_blue.set_font_name('Times New Roman')
        style_specification_data_blue.set_bold()
        style_specification_data_blue.set_text_wrap()
        style_specification_data_blue.set_align('left')
        style_specification_data_blue.set_border()

        style_specifications_white_center = workbook.add_format()
        style_specifications_white_center.set_fg_color('white')
        style_specifications_white_center.set_font_name('Times New Roman')
        style_specifications_white_center.set_bold()
        style_specifications_white_center.set_text_wrap()
        style_specifications_white_center.set_align('center')
        style_specifications_white_center.set_border()

        style_specification_data_white = workbook.add_format()
        style_specification_data_white.set_fg_color('white')
        style_specification_data_white.set_font_name('Times New Roman')
        style_specification_data_white.set_bold()
        style_specification_data_white.set_text_wrap()
        style_specification_data_white.set_align('left')
        style_specification_data_white.set_border()

        style_maintenance_majenta = workbook.add_format({})
        style_maintenance_majenta.set_fg_color('#F7D6D0')
        style_maintenance_majenta.set_font_name('Times New Roman')
        style_maintenance_majenta.set_bold()
        style_maintenance_majenta.set_text_wrap()
        style_maintenance_majenta.set_align('left')
        style_maintenance_majenta.set_border()

        style_specifications_majenta = workbook.add_format()
        style_specifications_majenta.set_fg_color('#F7D6D0')
        style_specifications_majenta.set_font_name('Times New Roman')
        style_specifications_majenta.set_bold()
        style_specifications_majenta.set_text_wrap()
        style_specifications_majenta.set_align('left')
        style_specifications_majenta.set_border()

        style_specifications_white = workbook.add_format()
        style_specifications_white.set_fg_color('white')
        style_specifications_white.set_font_name('Times New Roman')
        style_specifications_white.set_bold()
        style_specifications_white.set_text_wrap()
        style_specifications_white.set_align('left')
        style_specifications_white.set_border()

        date_start = data['date_start']
        date_end = data['date_end']
        default_code = data['default_code']
        categ_ids = data['categ_ids']

        existing_ids = []
        domain = [('date_deadline', '<=', date_end), ('date_deadline', '>=', date_start)]

        if default_code:
            domain.append(('product_id.default_code', 'ilike', default_code))

        if categ_ids:
            domain.append(('product_id.categ_id', 'in', categ_ids))

        move_ids = self.env['stock.move'].search(
                domain, order="boe_id desc")
        sheet = workbook.add_worksheet()
        row = 1
        right_row = 4  # For login details
        col = 0
        sheet.merge_range(row + 1, col, row, col + 6, 'STOCK REPORT', style_specifications_white_center)
        row = row + 3
        sheet.merge_range(row + 1, col, row, col + 3, self.env.user.company_id.name, style_specification_data_white)
        row = row + 2
        sheet.merge_range(row + 1, col, row, col + 3, "PO BOX : " + str(self.env.user.company_id.zip) + ", " + str(
            self.env.user.company_id.state_id.name) + ", " + str(self.env.user.company_id.country_id.name)
                          , style_specification_data_white)
        row = row + 3
        sheet.merge_range(right_row + 1, col + 4, right_row, col + 6, "Period From : " + date_start + " To " + date_end,
                          style_specification_data_white)
        row = row + 3
        right_row = right_row + 2
        sheet.merge_range(right_row + 1, col + 4, right_row, col + 6, "Login ID : " + self.env.user.name,
                          style_specification_data_white)
        right_row = right_row + 2
        sheet.merge_range(right_row + 1, col + 4, right_row, col + 6,
                          "Date & Time : " + str(datetime.now().strftime("%H:%M:%S")), style_specification_data_white)
        check = []
        check_product = []
        for each in move_ids:
            if each.id not in existing_ids:
                existing_ids.append(each.id)
                if str(each.boe_id.name) not in check:
                    # sheet.write(row, col, each.boe_id.name, style_maintenance_majenta)
                    sheet.merge_range(row, col, row, col + 6, each.boe_id.name, style_maintenance_majenta)

                    check.append(str(each.boe_id.name))
                    row = row + 1
                    col = col

                product_move_ids = self.env['stock.move'].search(
                    [('boe_id', '=', each.boe_id.id), ('product_tmpl_id', '=', each.product_tmpl_id.id),
                     ('date_deadline', '<=', date_end), ('date_deadline', '>=', date_start)], order="boe_id desc")
                check_opening = False
                value = 0
                kg_weight = 0
                kg_per_tonnnes = 0
                for line in product_move_ids:
                    # if line.id not in existing_ids:
                    existing_ids.append(line.id)
                    if str(line.product_id.default_code) not in check_product:
                        # sheet.write(row, col, line.product_id.default_code,style_specification_data_white )
                        sheet.merge_range(row, col, row, col + 6, each.product_id.default_code,
                                          style_specification_data_white)
                        check_product.append(str(line.product_id.default_code))
                        row = row + 1
                        col = col
                        header_row = row
                        header_col = col
                        sheet.write(header_row, header_col, 'Item Code', style_specification_data_blue)
                        sheet.write(header_row, header_col + 1, 'Description', style_specification_data_blue)
                        sheet.write(header_row, header_col + 2, 'Qty', style_specification_data_blue)
                        sheet.write(header_row, header_col + 3, 'Qty in Tons', style_specification_data_blue)
                        sheet.write(header_row, header_col + 4, 'Qty in MTRS/Nos', style_specification_data_blue)
                        sheet.write(header_row, header_col + 5, 'Rate', style_specification_data_blue)
                        sheet.write(header_row, header_col + 6, 'Value', style_specification_data_blue)
                        sheet.write(header_row, header_col + 7, 'Brand', style_specification_data_blue)
                        sheet.write(header_row, header_col + 8, 'Category', style_specification_data_blue)
                        sheet.write(header_row, header_col + 9, 'Product', style_specification_data_blue)
                        sheet.write(header_row, header_col + 10, 'Origin', style_specification_data_blue)
                        sheet.write(header_row, header_col + 11, 'Group', style_specification_data_blue)
                        sheet.write(header_row, header_col + 12, 'Sub Group', style_specification_data_blue)
                        sheet.write(header_row, header_col + 13, 'Size', style_specification_data_blue)
                        sheet.write(header_row, header_col + 14, 'Schedule', style_specification_data_blue)
                        sheet.write(header_row, header_col + 15, 'Grade', style_specification_data_blue)



                        row = row + 1
                        col = col

                    opening_product_move_ids = self.env['stock.move'].search(
                        [('product_tmpl_id', '=', each.product_tmpl_id.id), ('date_deadline', '<', date_start)],
                        order="boe_id desc")
                    opening_balance_qty = sum(each1.product_uom_qty for each1 in opening_product_move_ids)
                    if check_opening == False:
                        check_opening = True
                        sheet.write(row, col, 'Opening Stock', style_specification_data_white)
                        sheet.write(row, col + 1, 'Opening Stock', style_specification_data_white)
                        sheet.write(row, col + 2, opening_balance_qty, style_specification_data_white)
                        sheet.write(row, col + 3, '', style_specification_data_white)
                        sheet.write(row, col + 4, '', style_specification_data_white)
                        sheet.write(row, col + 5, '', style_specification_data_white)
                        sheet.write(row, col + 6, '', style_specification_data_white)

                        row = row + 1
                        col = col

                    value = round(line.product_uom_qty * line.product_id.standard_price,2)
                    if line.product_id.product_tmpl_id.kg_weight:
                        kg_per_tonnnes = line.product_uom_qty * (line.product_id.product_tmpl_id.kg_weight / 1000)
                        kg_weight = line.product_uom_qty * (line.product_id.product_tmpl_id.kg_weight)
                        value = kg_weight * line.product_id.standard_price

                    sheet.write(row, col, str(line.product_id.default_code), style_specification_data_white)
                    sheet.write(row, col + 1, line.name, style_specification_data_white)
                    sheet.write(row, col + 2, line.product_uom_qty, style_specification_data_white)
                    sheet.write(row, col + 3, kg_per_tonnnes, style_specification_data_white)
                    sheet.write(row, col + 4, kg_weight, style_specification_data_white)
                    sheet.write(row, col + 5, round(line.product_id.standard_price,2), style_specification_data_white)
                    sheet.write(row, col + 6, round(value,2), style_specification_data_white)
                    sheet.write(row, col + 7, line.product_id.brand_id.name, style_specification_data_white)
                    sheet.write(row, col + 8, str(line.product_id.categ_id.name), style_specification_data_white)
                    sheet.write(row, col + 9, line.product_id.item_id.name, style_specification_data_white)
                    sheet.write(row, col + 10, line.product_id.origin_id.name, style_specification_data_white)
                    sheet.write(row, col + 11, line.product_id.group_id.name, style_specification_data_white)
                    sheet.write(row, col + 12, line.product_id.sub_group_id.name, style_specification_data_white)
                    sheet.write(row, col + 13, line.product_id.size_id.name, style_specification_data_white)
                    sheet.write(row, col + 14, line.product_id.schedule_id.name, style_specification_data_white)
                    sheet.write(row, col + 15, line.product_id.grade_id.name, style_specification_data_white)




                    row = row + 1
                    col = col

        workbook.close()
        output.seek(0)
        response.stream.write(output.read())
        output.close()

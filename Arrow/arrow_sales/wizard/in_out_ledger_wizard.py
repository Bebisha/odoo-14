# -*- coding: utf-8 -*-
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
import io
import json
from datetime import date, datetime

from odoo import fields, models, _
from odoo.exceptions import UserError, ValidationError
from odoo.tools import DEFAULT_SERVER_DATETIME_FORMAT
from odoo.tools import date_utils

try:
    from odoo.tools.misc import xlsxwriter
except ImportError:
    import xlsxwriter


class InOutLedgerWizard(models.TransientModel):
    """In Out Ledger Wizard."""

    _name = 'in.out.ledger.wizard'
    _description = 'In Out Ledger'

    date_start = fields.Date(required=True, default=date.today().strftime('%Y-01-01'))
    date_end = fields.Date(required=True, default=fields.Date.to_string(date.today()))
    company_id = fields.Many2one('res.company', default=lambda self: self.env.user.company_id, string='Company')
    file_name = fields.Char('File Name')
    type = fields.Selection([
        ('boe', 'BOE Based'),
        ('product', 'Product Based'),('both','BOE and Product')
    ], required=True,
        help="Select to get report based on BOE or product")

    # Upon clicking the print button, the print_xlsx() function in the python file gets executed
    def print_xlsx(self):
        if not self.date_start:
            raise UserError(_("Please enter start date"))
        if not self.date_end:
            raise UserError(_("Please enter end date"))
        data = {
            'date_start': self.date_start,
            'date_end': self.date_end,
            'type': self.type,
        }
        return {
            'type': 'ir.actions.report',
            'data': {'model': 'in.out.ledger.wizard',
                     'options': json.dumps(data, default=date_utils.json_default),
                     'output_format': 'xlsx',
                     'report_name': 'In Out Ledger',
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

        style_specifications_white_center = workbook.add_format()
        style_specifications_white_center.set_fg_color('white')
        style_specifications_white_center.set_font_name('Times New Roman')
        style_specifications_white_center.set_bold()
        style_specifications_white_center.set_text_wrap()
        style_specifications_white_center.set_align('center')
        style_specifications_white_center.set_border()

        style_specifications_yellow = workbook.add_format()
        style_specifications_yellow.set_fg_color('#ffff94')
        style_specifications_yellow.set_font_name('Times New Roman')
        style_specifications_yellow.set_bold()
        style_specifications_yellow.set_text_wrap()
        style_specifications_yellow.set_align('left')
        style_specifications_yellow.set_border()

        style_specifications_green = workbook.add_format()
        style_specifications_green.set_fg_color('#96e281')
        style_specifications_green.set_font_name('Times New Roman')
        style_specifications_green.set_bold()
        style_specifications_green.set_text_wrap()
        style_specifications_green.set_align('left')
        style_specifications_green.set_border()

        date_start = data['date_start']
        date_end = data['date_end']
        type = data['type']
        product_ids = data['product_ids']
        stock_boe_ids = data['stock_boe_ids']

        if type == 'boe':
            existing_ids = []
            if stock_boe_ids:
                move_ids = self.env['stock.move'].search(
                    [('state', '=', 'done'), ('date', '<=', date_end), ('date', '>=', date_start),
                     ('boe_id', 'in', stock_boe_ids)], order="boe_id desc")
            else:
                move_ids = self.env['stock.move'].search(
                    [('state', '=', 'done'), ('date', '<=', date_end), ('date', '>=', date_start)],
                    order="boe_id desc")
            sheet = workbook.add_worksheet()
            row = 1
            right_row = 3
            col = 0
            sheet.merge_range(row + 1, col, row, col + 10, 'IN OUT LEDGER (BOE BASED)',
                              style_specifications_white_center)
            row = row + 2
            sheet.merge_range(row + 1, col, row, col + 4, self.env.user.company_id.name, style_specification_data_white)
            row = row + 2
            sheet.merge_range(row + 1, col, row, col + 4, "PO BOX : " + str(self.env.user.company_id.zip) + ", " + str(
                self.env.user.company_id.state_id.name) + ", " + str(self.env.user.company_id.country_id.name)
                              , style_specification_data_white)
            row = row + 3
            sheet.merge_range(right_row + 1, col + 6, right_row, col + 10,
                              "Period From : " + date_start + " To " + date_end, style_specification_data_white)
            row = row + 2
            right_row = right_row + 2
            sheet.merge_range(right_row + 1, col + 6, right_row, col + 10, "Login ID : " + self.env.user.name,
                              style_specification_data_white)
            right_row = right_row + 2
            sheet.merge_range(right_row + 1, col + 6, right_row, col + 10,
                              "Date & Time : " + str(datetime.now().strftime(DEFAULT_SERVER_DATETIME_FORMAT)),
                              style_specification_data_white)
            check = []

            # check_product = []
            type = ''
            for each in move_ids:
                if each.id not in existing_ids:
                    existing_ids.append(each.id)
                    if str(each.boe_id.name) not in check:
                        # sheet.write(row, col, each.boe_id.name, style_maintenance_majenta)
                        sheet.merge_range(row, col, row, col + 10, each.boe_id.name, style_maintenance_majenta)

                        check.append(str(each.boe_id.name))
                        row = row + 1
                        col = col

                    check_product = []
                    product_move_ids = self.env['stock.move'].search(
                        [('state', '=', 'done'), ('boe_id', '=', each.boe_id.id),
                         ('product_tmpl_id', '=', each.product_tmpl_id.id), ('date', '<=', date_end),
                         ('date', '>=', date_start)], order="boe_id desc")

                    check_opening = False
                    balance = 0
                    balance_amt = 0
                    balance_ttl = 0
                    in_qty = 0
                    out_qty = 0
                    for line in product_move_ids:
                        # if line.id not in existing_ids:
                        existing_ids.append(line.id)
                        if line.product_id.id not in check_product:
                            sheet.merge_range(row, col, row, col + 10, line.product_id.default_code,
                                              style_specifications_green)
                            check_product.append(line.product_id.id)

                            col = col
                            header_row = row
                            header_col = col
                            sheet.write(header_row, header_col, 'Doc.Date', style_specification_data_blue)
                            sheet.write(header_row, header_col + 1, 'Type', style_specification_data_blue)
                            sheet.write(header_row, header_col + 2, 'Doc.No.', style_specification_data_blue)
                            sheet.write(header_row, header_col + 3, 'Reference', style_specification_data_blue)
                            sheet.write(header_row, header_col + 4, 'Loc', style_specification_data_blue)
                            sheet.write(header_row, header_col + 5, 'Cost', style_specification_data_blue)
                            sheet.write(header_row, header_col + 6, 'Rate', style_specification_data_blue)
                            sheet.write(header_row, header_col + 7, 'In Qty', style_specification_data_blue)
                            sheet.write(header_row, header_col + 8, 'Out Qty', style_specification_data_blue)
                            sheet.write(header_row, header_col + 9, 'Balance', style_specification_data_blue)
                            sheet.write(header_row, header_col + 10, 'Balance(Amt)', style_specification_data_blue)
                            row = row + 1
                            col = col

                        picking_name = line.picking_id.name
                        if line.picking_id.name == False:
                            picking_name = ''

                        if line.picking_code == 'incoming':
                            in_qty = line.product_uom_qty
                            out_qty = 0
                            type = 'MRCN'

                        elif line.picking_code == 'outgoing':
                            in_qty = 0
                            out_qty = line.product_uom_qty
                            type = 'DCLN'
                        else:
                            in_qty = line.product_uom_qty if line.location_id.usage == 'inventory' else 0
                            out_qty = line.product_uom_qty if line.location_id.usage != 'inventory' else 0
                            type = 'ADJT'

                        opening_product_move_ids = self.env['stock.move'].search(
                            [('state', '=', 'done'), ('product_tmpl_id', '=', line.product_tmpl_id.id),
                             ('boe_id', '=', line.boe_id.id),
                             ('date', '<', date_start)], order="boe_id desc")
                        opening_balance_qty = sum(each1.product_uom_qty for each1 in opening_product_move_ids)
                        opening_balance_amt = sum(
                            each1.product_tmpl_id.standard_price for each1 in opening_product_move_ids)
                        balance = balance + in_qty - out_qty
                        # balance_ttl = balance_ttl + balance
                        if opening_balance_qty != 0:
                            balance = opening_balance_qty + in_qty - out_qty
                            balance_amt = round(opening_balance_qty * opening_balance_amt, 2)

                            check_opening = True
                            sheet.write(row, col, str(date_start), style_specification_data_white)
                            sheet.write(row, col + 1, 'Opening Stock', style_specification_data_white)
                            sheet.write(row, col + 2, '', style_specification_data_white)
                            sheet.write(row, col + 3, '', style_specification_data_white)
                            sheet.write(row, col + 4, '', style_specification_data_white)
                            sheet.write(row, col + 5, f"{opening_balance_amt:.2f}", style_specification_data_white)
                            sheet.write(row, col + 6, '', style_specification_data_white)
                            sheet.write(row, col + 7, f"{opening_balance_qty:.2f}", style_specification_data_white)
                            sheet.write(row, col + 8, '', style_specification_data_white)
                            sheet.write(row, col + 9, f"{opening_balance_qty:.2f}", style_specification_data_white)
                            sheet.write(row, col + 10, f"{balance_amt:.2f}", style_specification_data_white)
                            row = row + 1
                            col = col
                            # balance_ttl = balance_ttl + balance

                        balance_amt = round(balance * line.product_tmpl_id.standard_price, 2)

                        sheet.write(row, col, str(line.date), style_specification_data_white)
                        sheet.write(row, col + 1, type, style_specification_data_white)
                        # sheet.write(row, col+1, line.picking_type_id.name, style_specification_data_white)
                        sheet.write(row, col + 2, picking_name, style_specification_data_white)
                        # sheet.write(row, col+2, line.origin, style_specification_data_white)
                        sheet.write(row, col + 3, line.partner_id.name or ' ', style_specification_data_white)
                        # sheet.write(row, col+3, line.reference, style_specification_data_white)
                        sheet.write(row, col + 4, line.location_id.name, style_specification_data_white)
                        sheet.write(row, col + 5, f"{line.product_tmpl_id.standard_price:.2f}",
                                    style_specification_data_white)
                        sheet.write(row, col + 6,
                                    f"{line.purchase_line_id.price_unit:.2f}" or f"{line.sale_line_id.price_unit:.2f}" or 0,
                                    style_specification_data_white)
                        sheet.write(row, col + 7, in_qty, style_specification_data_white)
                        sheet.write(row, col + 8, out_qty, style_specification_data_white)
                        sheet.write(row, col + 9, f"{balance:.2f}", style_specification_data_white)
                        sheet.write(row, col + 10, f"{balance_amt:.2f}", style_specification_data_white)
                        row = row + 1
                        col = col
                    sheet.write(row, col + 9, f"{balance:.2f}", style_specifications_yellow)
                    row = row + 1
                    col = col

        if type == 'product':
            existing_ids = []
            if product_ids:
                move_ids = self.env['stock.move'].search(
                    [('state', '=', 'done'),
                     ('date', '>=', date_start),
                     ('date', '<=', date_end),
                     ('product_id', 'in', product_ids)],
                    order="boe_id desc"
                )
            else:
                move_ids = self.env['stock.move'].search(
                    [('state', '=', 'done'), ('date', '<=', date_end), ('date', '>=', date_start)],
                    order="boe_id desc")

            sheet = workbook.add_worksheet()
            row = 1
            right_row = 3
            col = 0
            sheet.merge_range(row + 1, col, row, col + 10, 'IN OUT LEDGER (PRODUCT BASED)',
                              style_specifications_white_center)
            row = row + 2
            sheet.merge_range(row + 1, col, row, col + 4, self.env.user.company_id.name, style_specification_data_white)
            row = row + 2
            sheet.merge_range(row + 1, col, row, col + 4, "PO BOX : " + str(self.env.user.company_id.zip) + ", " + str(
                self.env.user.company_id.state_id.name) + ", " + str(self.env.user.company_id.country_id.name)
                              , style_specification_data_white)
            row = row + 3
            sheet.merge_range(right_row + 1, col + 6, right_row, col + 10,
                              "Period From : " + date_start + " To " + date_end, style_specification_data_white)
            row = row + 2
            right_row = right_row + 2
            sheet.merge_range(right_row + 1, col + 6, right_row, col + 10, "Login ID : " + self.env.user.name,
                              style_specification_data_white)
            right_row = right_row + 2
            sheet.merge_range(right_row + 1, col + 6, right_row, col + 10,
                              "Date & Time : " + str(datetime.now().strftime(DEFAULT_SERVER_DATETIME_FORMAT)),
                              style_specification_data_white)

            for each in move_ids:
                if each.id not in existing_ids:
                    existing_ids.append(each.id)
                    check_product = []
                    product_move_ids = self.env['stock.move'].search(
                        [('state', '=', 'done'), ('boe_id', '=', each.boe_id.id),
                         ('product_tmpl_id', '=', each.product_tmpl_id.id), ('date', '<=', date_end),
                         ('date', '>=', date_start)], order="boe_id desc")

                    check_opening = False
                    balance = 0
                    for line in product_move_ids:
                        existing_ids.append(line.id)
                        if line.product_id.id not in check_product:
                            sheet.merge_range(row, col, row, col + 10, line.product_id.default_code,
                                              style_specifications_green)
                            check_product.append(line.product_id.id)
                            row = row + 1
                            col = col
                            header_row = row
                            header_col = col
                            sheet.write(header_row, header_col, 'Doc.Date', style_specification_data_blue)
                            sheet.write(header_row, header_col + 1, 'Type', style_specification_data_blue)
                            sheet.write(header_row, header_col + 2, 'Doc.No.', style_specification_data_blue)
                            sheet.write(header_row, header_col + 3, 'Reference', style_specification_data_blue)
                            sheet.write(header_row, header_col + 4, 'Loc', style_specification_data_blue)
                            sheet.write(header_row, header_col + 5, 'Cost', style_specification_data_blue)
                            sheet.write(header_row, header_col + 6, 'Rate', style_specification_data_blue)
                            sheet.write(header_row, header_col + 7, 'In Qty', style_specification_data_blue)
                            sheet.write(header_row, header_col + 8, 'Out Qty', style_specification_data_blue)
                            sheet.write(header_row, header_col + 9, 'Balance', style_specification_data_blue)
                            sheet.write(header_row, header_col + 10, 'Balance(Amt)', style_specification_data_blue)
                            row = row + 1
                            col = col

                        picking_name = line.picking_id.name
                        if line.picking_id.name == False:
                            picking_name = 'NULL'

                        if line.picking_code == 'incoming':
                            in_qty = line.product_uom_qty
                            out_qty = 0
                            type = 'MRCN'

                        elif line.picking_code == 'outgoing':
                            in_qty = 0
                            out_qty = line.product_uom_qty
                            type = 'DCLN'
                        else:
                            in_qty = line.product_uom_qty if line.location_id.usage == 'inventory' else 0
                            out_qty = line.product_uom_qty if line.location_id.usage != 'inventory' else 0
                            type = 'ADJT'

                        opening_product_move_ids = self.env['stock.move'].search(
                            [('state', '=', 'done'), ('product_tmpl_id', '=', line.product_tmpl_id.id),
                             ('boe_id', '=', line.boe_id.id),
                             ('date', '<', date_start)], order="boe_id desc")
                        opening_balance_qty = sum(each1.product_uom_qty for each1 in opening_product_move_ids)
                        opening_balance_amt = sum(
                            each1.product_tmpl_id.standard_price for each1 in opening_product_move_ids)
                        balance = balance + in_qty - out_qty

                        if opening_balance_qty != 0:
                            balance = opening_balance_qty + in_qty - out_qty
                            balance_amt = round(opening_balance_qty * opening_balance_amt, 2)

                            check_opening = True
                            sheet.write(row, col, str(date_start), style_specification_data_white)
                            sheet.write(row, col + 1, 'Opening Stock', style_specification_data_white)
                            sheet.write(row, col + 2, '', style_specification_data_white)
                            sheet.write(row, col + 3, '', style_specification_data_white)
                            sheet.write(row, col + 4, '', style_specification_data_white)
                            sheet.write(row, col + 5, f"{opening_balance_amt:.2f}", style_specification_data_white)
                            sheet.write(row, col + 6, '', style_specification_data_white)
                            sheet.write(row, col + 7, f"{opening_balance_qty:.2f}", style_specification_data_white)
                            sheet.write(row, col + 8, '', style_specification_data_white)
                            sheet.write(row, col + 9, f"{opening_balance_qty:.2f}", style_specification_data_white)
                            sheet.write(row, col + 10, f"{balance_amt:.2f}", style_specification_data_white)
                            row = row + 1
                            col = col

                        balance_amt = round(balance * line.product_tmpl_id.standard_price, 2)

                        sheet.write(row, col, str(line.date), style_specification_data_white)
                        sheet.write(row, col + 1, type, style_specification_data_white)
                        sheet.write(row, col + 2, picking_name, style_specification_data_white)
                        sheet.write(row, col + 3, line.partner_id.name or ' ', style_specification_data_white)
                        sheet.write(row, col + 4, line.location_id.name, style_specification_data_white)
                        sheet.write(row, col + 5, f"{line.product_tmpl_id.standard_price:.2f}",
                                    style_specification_data_white)
                        sheet.write(row, col + 6,
                                    f"{line.purchase_line_id.price_unit:.2f}" or f"{line.sale_line_id.price_unit:.2f}" or 0,
                                    style_specification_data_white)
                        sheet.write(row, col + 7, in_qty, style_specification_data_white)
                        sheet.write(row, col + 8, out_qty, style_specification_data_white)
                        sheet.write(row, col + 9, f"{balance:.2f}", style_specification_data_white)
                        sheet.write(row, col + 10, f"{balance_amt:.2f}", style_specification_data_white)
                        row = row + 1
                        col = col
                    sheet.write(row, col + 9, balance, style_specifications_yellow)
                    row = row + 1
                    col = col
        if type == 'both':
            existing_ids = []

            # Step 1: Determine the query for stock moves based on both filters
            if product_ids and stock_boe_ids:
                move_ids = self.env['stock.move'].search(
                    [('state', '=', 'done'),
                     ('date', '<=', date_end),
                     ('date', '>=', date_start),
                     ('product_id', 'in', product_ids),
                     ('boe_id', 'in', stock_boe_ids)],
                    order="boe_id desc, product_id")
            elif product_ids:
                move_ids = self.env['stock.move'].search(
                    [('state', '=', 'done'),
                     ('date', '<=', date_end),
                     ('date', '>=', date_start),
                     ('product_id', 'in', product_ids)],
                    order="boe_id desc, product_id")
            elif stock_boe_ids:
                move_ids = self.env['stock.move'].search(
                    [('state', '=', 'done'),
                     ('date', '<=', date_end),
                     ('date', '>=', date_start),
                     ('boe_id', 'in', stock_boe_ids)],
                    order="boe_id desc")
            else:
                move_ids = self.env['stock.move'].search(
                    [('state', '=', 'done'),
                     ('date', '<=', date_end),
                     ('date', '>=', date_start)],
                    order="boe_id desc")

            # Step 2: Prepare the worksheet
            sheet = workbook.add_worksheet()
            row = 1
            right_row = 3
            col = 0
            sheet.merge_range(row + 1, col, row, col + 10, 'IN OUT LEDGER (PRODUCT & BOE BASED)',
                              style_specifications_white_center)

            # Company and report info
            row = row + 2
            sheet.merge_range(row + 1, col, row, col + 4, self.env.user.company_id.name, style_specification_data_white)
            row = row + 2
            sheet.merge_range(row + 1, col, row, col + 4, "PO BOX : " + str(self.env.user.company_id.zip) + ", " + str(
                self.env.user.company_id.state_id.name) + ", " + str(self.env.user.company_id.country_id.name),
                              style_specification_data_white)
            row = row + 3
            sheet.merge_range(right_row + 1, col + 6, right_row, col + 10,
                              "Period From : " + date_start + " To " + date_end, style_specification_data_white)
            row = row + 2
            right_row = right_row + 2
            sheet.merge_range(right_row + 1, col + 6, right_row, col + 10, "Login ID : " + self.env.user.name,
                              style_specification_data_white)
            right_row = right_row + 2
            sheet.merge_range(right_row + 1, col + 6, right_row, col + 10,
                              "Date & Time : " + str(datetime.now().strftime(DEFAULT_SERVER_DATETIME_FORMAT)),
                              style_specification_data_white)

            check_product = []
            check_boe = []

            # Initialize balance and move_balance variables here before the loop
            balance = 0  # Overall balance
            move_balance = 0  # Initialize move_balance for each iteration

            # Step 3: Process moves by product and by BOE
            for each in move_ids:
                # Handling product-based group
                if each.product_id.id not in check_product:
                    check_product.append(each.product_id.id)
                    sheet.merge_range(row, col, row, col + 10, each.product_id.default_code, style_specifications_green)
                    row = row + 1
                    sheet.write(row, col, 'Doc.Date', style_specification_data_blue)
                    sheet.write(row, col + 1, 'Type', style_specification_data_blue)
                    sheet.write(row, col + 2, 'Doc.No.', style_specification_data_blue)
                    sheet.write(row, col + 3, 'Reference', style_specification_data_blue)
                    sheet.write(row, col + 4, 'Loc', style_specification_data_blue)
                    sheet.write(row, col + 5, 'Cost', style_specification_data_blue)
                    sheet.write(row, col + 6, 'Rate', style_specification_data_blue)
                    sheet.write(row, col + 7, 'In Qty', style_specification_data_blue)
                    sheet.write(row, col + 8, 'Out Qty', style_specification_data_blue)
                    sheet.write(row, col + 9, 'Balance', style_specification_data_blue)
                    sheet.write(row, col + 10, 'Balance(Amt)', style_specification_data_blue)
                    row = row + 1

                # Handling BOE-based group
                if each.boe_id.id not in check_boe:
                    check_boe.append(each.boe_id.id)
                    sheet.merge_range(row, col, row, col + 10, each.boe_id.name, style_maintenance_majenta)
                    row = row + 1

                # Step 4: Process each stock move for the product and BOE
                in_qty = 0
                out_qty = 0
                balance_amt = 0
                type = ''
                picking_name = each.picking_id.name if each.picking_id.name else 'NULL'

                if each.picking_code == 'incoming':
                    in_qty = each.product_uom_qty
                    out_qty = 0
                    type = 'MRCN'
                elif each.picking_code == 'outgoing':
                    in_qty = 0
                    out_qty = each.product_uom_qty
                    type = 'DCLN'
                else:
                    in_qty = each.product_uom_qty if each.location_id.usage == 'inventory' else 0
                    out_qty = each.product_uom_qty if each.location_id.usage != 'inventory' else 0
                    type = 'ADJT'

                opening_product_move_ids = self.env['stock.move'].search(
                    [('state', '=', 'done'),
                     ('product_tmpl_id', '=', each.product_tmpl_id.id),
                     ('boe_id', '=', each.boe_id.id),
                     ('date', '<', date_start)],
                    order="boe_id desc")

                opening_balance_qty = sum(each1.product_uom_qty for each1 in opening_product_move_ids)
                opening_balance_amt = sum(each1.product_tmpl_id.standard_price for each1 in opening_product_move_ids)

                move_balance = move_balance + in_qty - out_qty  # Update move_balance for each move

                if opening_balance_qty != 0:
                    move_balance = opening_balance_qty + in_qty - out_qty
                    balance_amt = round(opening_balance_qty * opening_balance_amt, 2)

                    sheet.write(row, col, str(date_start), style_specification_data_white)
                    sheet.write(row, col + 1, 'Opening Stock', style_specification_data_white)
                    sheet.write(row, col + 5, f"{opening_balance_amt:.2f}" if opening_balance_amt != 0 else '',
                                style_specification_data_white)
                    sheet.write(row, col + 7, f"{opening_balance_qty:.2f}" if opening_balance_qty != 0 else '',
                                style_specification_data_white)
                    sheet.write(row, col + 9, f"{opening_balance_qty:.2f}" if opening_balance_qty != 0 else '',
                                style_specification_data_white)
                    sheet.write(row, col + 10, f"{balance_amt:.2f}" if balance_amt != 0 else '',
                                style_specification_data_white)
                    row = row + 1

                balance_amt = round(move_balance * each.product_tmpl_id.standard_price, 2)

                # Write move details to sheet
                sheet.write(row, col, str(each.date), style_specification_data_white)
                sheet.write(row, col + 1, type, style_specification_data_white)
                sheet.write(row, col + 2, picking_name, style_specification_data_white)
                sheet.write(row, col + 3, each.partner_id.name or ' ', style_specification_data_white)
                sheet.write(row, col + 4, each.location_id.name, style_specification_data_white)
                sheet.write(row, col + 5,
                            f"{each.product_tmpl_id.standard_price:.2f}" if each.product_tmpl_id.standard_price != 0 else '',
                            style_specification_data_white)
                sheet.write(row, col + 6,
                            f"{each.purchase_line_id.price_unit:.2f}" or f"{each.sale_line_id.price_unit:.2f}" or 0,
                            style_specification_data_white)
                sheet.write(row, col + 7, f"{in_qty:.2f}" if in_qty != 0 else '', style_specification_data_white)
                sheet.write(row, col + 8, f"{out_qty:.2f}" if out_qty != 0 else '', style_specification_data_white)
                sheet.write(row, col + 9, f"{move_balance:.2f}" if move_balance != 0 else '',
                            style_specification_data_white)  # Use move_balance here
                sheet.write(row, col + 10, f"{balance_amt:.2f}" if balance_amt != 0 else '',
                            style_specification_data_white)
                row = row + 1

            sheet.write(row, col + 9, f"{move_balance:.2f}", style_specification_data_white
                        )
            if move_balance == 0:
                raise ValidationError(_("No matching records"))

            row = row + 1
            col = col

        workbook.close()
        output.seek(0)
        response.stream.write(output.read())
        output.close()

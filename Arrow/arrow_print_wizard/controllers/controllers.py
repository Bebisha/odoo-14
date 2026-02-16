# -*- coding: utf-8 -*-
# from odoo import http


# class ArrowPrintWizard(http.Controller):
#     @http.route('/arrow_print_wizard/arrow_print_wizard/', auth='public')
#     def index(self, **kw):
#         return "Hello, world"

#     @http.route('/arrow_print_wizard/arrow_print_wizard/objects/', auth='public')
#     def list(self, **kw):
#         return http.request.render('arrow_print_wizard.listing', {
#             'root': '/arrow_print_wizard/arrow_print_wizard',
#             'objects': http.request.env['arrow_print_wizard.arrow_print_wizard'].search([]),
#         })

#     @http.route('/arrow_print_wizard/arrow_print_wizard/objects/<model("arrow_print_wizard.arrow_print_wizard"):obj>/', auth='public')
#     def object(self, obj, **kw):
#         return http.request.render('arrow_print_wizard.object', {
#             'object': obj
#         })

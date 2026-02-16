# -*- coding: utf-8 -*-
# Part of Softhealer Technologies

{
    "name": "Sale Backdate | Sale Confirmation Backdate | Back Date In Sales | Sale Order Backdate",
    "author" : "Softhealer Technologies",
    "website": "https://www.softhealer.com",
    "support": "support@softhealer.com",
    "category": "Sales",
    "summary": "Backdate and Remarks Backdate Remarks in Odoo Force Date Sale Order Confirmation Backdate Mass Confirmation Backdate Mass Back Date Mass Backdate Sale confirm date confirm past date Sale Pastdate old date Sales backdate Quotation Backdate Odoo",
    "description": """In odoo, while you confirm the quotation it will take the current date as confirmation date and you can not change the date after confirming it so our module is useful for confirm sale orders with selected confirmation backdate. You can put a custom backdate and remarks in the sales. You can mass assign backdate in one click. When you mass assign backdate, it asks for remarks in the mass assign wizard. This selected date and remarks are also reflects in the delivery order, stock moves, product moves, invoice & journal entries.""",
    "version": "14.0.2",
    "depends": ["sale_management","stock"],
    "data": [
        
        'security/ir.model.access.csv',
        'security/backdate_security.xml',
        'wizard/mass_assign_backdate_wizard.xml',
        'views/sale_config_settings.xml',
        'views/sale_order.xml',
        'views/account_move.xml',
        'views/stock_picking.xml',
        # 'views/stock_move.xml',
        # 'views/stock_move_line.xml',
        'views/sale_backdate_multi_action.xml',
       
    ],
           
    "auto_install":False,
    "installable": True,
    "application" : True,
    "images": ["static/description/background.png",],     
    "license": "OPL-1",
    "price": 20,
    "currency": "EUR"   
} 

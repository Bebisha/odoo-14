# -*- coding: utf-8 -*-
{
    'name': "Arrow Print Wizard",

    'summary': """
    Arrow Print Wizard
        """,

    'description': """
        Arrow Print Wizard
    """,

    'author': "Mini K",
    'website': "http://www.klystronglobal.com",


    'category': 'Inventory',
    'version': '14.0.0.0',

    # any module necessary for this one to work correctly
    'depends': ['base','stock','arrow_sales'],

    # always loaded
    'data': [
        'security/ir.model.access.csv',
        'views/stock.xml',
        'wizard/print_wizard.xml',
    ],
    # only loaded in demonstration mode
    'demo': [
        'demo/demo.xml',
    ],
}

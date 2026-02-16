# -*- coding: utf-8 -*-
{
    'name': "arrow_check_payment",

    'summary': """
        Inbound Check Payment option""",

    'description': """
        Inbound Check Payment option
    """,

    'author': "Mini K",
    'website': "http://www.klystronglobal.com",

    'category': 'Account',
    'version': '0.1',

    # any module necessary for this one to work correctly
    'depends': ['base','account'],

    # always loaded
    'data': [
        'data/data.xml',
    ],
}

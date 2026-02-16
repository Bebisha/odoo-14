# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.

{
    'name': 'Aging Reports',
    'version': '14.0.5.1.0',
    'category': 'Invoicing Management',
    'description': 'Aging Reports',
    'summary': 'Aging Reports',
    'sequence': '10',
    'author': 'Christa',
    'license': 'LGPL-3',
    'depends': ['account'],
    'demo': [],
    'data': [
        'security/ir.model.access.csv',
        'views/menu.xml',
        'wizard/aged_partner.xml',
        'report/report.xml',
        'report/report_aged_partner.xml',
    ],
    'pre_init_hook': '_pre_init_clean_m2m_models',
    'installable': True,
    'application': False,
    'auto_install': False,
    'images': ['static/description/banner.gif'],
    'qweb': [],
}

# -*- coding: utf-8 -*-
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

{
    'name': 'Partner Statement',
    'version': '13.0.1.0.0',
    'category': 'Accounting',
    'summary': 'Customer- Vendor Statement',
    'sequence': '10',
    'description': 'Open any customer or vendor form and click on action--> Customer / Vendor Statement',
    "author": "Klystron, Ameen",
    'website': '',
    'depends': [
        'base',
        'account',
    ],
    'data': [
        'views/partner_statement.xml',
        'wizard/customer_vendor_statement_wizard.xml',
    ],
    'installable': True,
    'application': False,
}

# -*- coding: utf-8 -*-
{
    'name': 'SW - Manual Currency Exchange Rate',
    'license':  "Other proprietary",
    'summary': """Manually set currency exchange rate on records.""",
    'description': """Grants users ability to manually set exchange rate on the following records.
                   
                    Invoices
                  
                    """,
    'author': "Smart Way Business Solutions",
    'website': "https://www.smartway.co",
    'category': 'Accounting',
    'version': '13.0.1.1',
    "depends" : ['base','account'],
    'data': [
            "views/customer_invoice.xml",

             ],

}

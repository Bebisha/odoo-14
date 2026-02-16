from odoo import models, fields, api, _
from odoo.exceptions import UserError
from odoo.osv import expression
from odoo.tools import image_process
from ast import literal_eval
from dateutil.relativedelta import relativedelta
from collections import OrderedDict
import re
class DocumentFolder(models.Model):
    _inherit = 'documents.folder'
    mtc_folder = fields.Boolean(default=False)

    mtc = fields.Boolean(default=False)

class DocumentInh(models.Model):
    _inherit = 'documents.document'

    mtc = fields.Char()
    product_id = fields.Many2one('product.product')
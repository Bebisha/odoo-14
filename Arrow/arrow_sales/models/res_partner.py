from odoo import api, fields, models, _
from odoo.exceptions import UserError,ValidationError

class ResPartner(models.Model):
    _inherit='res.partner'

    approved = fields.Boolean('Approved')
    credit_insurance_value = fields.Float('Credit Insurance Value',company_dependent=True )
    credit_limit = fields.Float('Credit Limit',company_dependent=True)
    user_id = fields.Many2one('res.users', string='Salesperson',company_dependent=True )
    sales_cordinator = fields.Many2one('res.users', string='Sales Cordinator',company_dependent=True )
    transaction_type_id = fields.Many2one('transaction.type', 'Transaction Type')
    customer_type = fields.Selection([('end_user','End User'),('overseas_trader','Overseas Trader'),('trader','Trader')],default='end_user')



    @api.constrains('name')
    def _check_name_dupication(self):
        """name duplication checking"""
        if self.name:
            partner = self.env['res.partner'].search([('name','=',self.name),('id','!=',self.id)])
            if len(partner)>0:
                raise ValidationError(_('Customer with this name already exist.'))
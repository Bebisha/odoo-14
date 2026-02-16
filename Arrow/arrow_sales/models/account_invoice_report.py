from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


class AccountInvoiceReport(models.Model):
    _inherit = "account.invoice.report"

    hidden_charges = fields.Float('Hidden Charges')
    transport_charges = fields.Float('Transport Charges')
    galv_test_charges = fields.Float('Galv & Test Charges')
    duty_on_charges = fields.Float('Duty On Charges')
    purchase_type = fields.Selection([('local', 'Local Purchase Order'), ('import', 'Import Purchase Order'), ('back', 'B2B')],'Purchase Type')
    transaction_type_id = fields.Many2one('transaction.type', 'Transaction Type',store=True)
    cost_price_product = fields.Float(string='Cost of Sale', readonly=True)
    net_sales = fields.Float(string='Net Sales', readonly=True)
    cost_price_product_total = fields.Float(string='Cost of Sale Total', readonly=True)
    profit = fields.Float(string='Profit', readonly=True)
    profit_perc = fields.Float(string='Profit %', readonly=True,group_operator="avg")
    profit_extra_cost = fields.Float(string='Profit(With Extra Cost)', readonly=True)
    profit_perc_extra_cost = fields.Float(string='Profit %(With Extra Cost)', readonly=True,group_operator="avg")
    rate_usd_tonne = fields.Float(string='Rate (USD/Tonne)', readonly=True,group_operator="avg")

    _depends = {
        'account.move': [
            'name', 'state', 'move_type', 'partner_id', 'invoice_user_id', 'fiscal_position_id',
            'invoice_date', 'invoice_date_due', 'invoice_payment_term_id', 'partner_bank_id',
        ],
        'account.move.line': [
            'quantity', 'price_subtotal','cost_price_product', 'amount_residual', 'balance', 'amount_currency',
            'move_id', 'product_id', 'product_uom_id', 'account_id', 'analytic_account_id',
            'journal_id', 'company_id', 'currency_id', 'partner_id',
        ],
        'product.product': ['product_tmpl_id','standard_price','kg_weight'],
        'product.template': ['categ_id'],
        'uom.uom': ['category_id', 'factor', 'name', 'uom_type'],
        'res.currency.rate': ['currency_id', 'name'],
        'res.partner': ['country_id'],
    }

    @api.model
    def _select(self):
        return '''
             SELECT
                 line.id,
                 line.move_id,
                 line.product_id,
                 line.account_id,
                 line.analytic_account_id,
                 line.journal_id,
                 line.company_id,
                 line.company_currency_id,
                 line.partner_id AS commercial_partner_id,
                 move.state,
                 move.move_type,
                 move.partner_id,
                 move.invoice_user_id,
                 move.fiscal_position_id,
                 move.payment_state,
                 move.invoice_date,
                 move.purchase_type,
                 move.transaction_type_id,
                 move.hidden_charges,
                 move.transport_charges,
                 move.galv_test_charges,
                 move.duty_on_charges,
                 move.invoice_date_due,
                 line.cost_price_product                                                AS cost_price_product,
                 line.cost_price_product * line.quantity                                AS cost_price_product_total,
                 (-line.balance * currency_table.rate) - (line.cost_price_product * line.quantity)
                                                                                        AS profit,
                 (((-line.balance * currency_table.rate) - (line.cost_price_product * line.quantity))/NULLIF((-line.balance * currency_table.rate), 0.0))*100 
                                                                                        AS profit_perc,
                 ((-line.balance * currency_table.rate) - (line.cost_price_product * line.quantity) -(move.hidden_charges +move.transport_charges + move.galv_test_charges +move.duty_on_charges))
                                                                                        AS profit_extra_cost,
                 (((-line.balance * currency_table.rate) - (line.cost_price_product * line.quantity) -(move.hidden_charges +move.transport_charges + move.galv_test_charges +move.duty_on_charges))/NULLIF((-line.balance * currency_table.rate), 0.0))*100 
                                                                                        AS profit_perc_extra_cost,
                 uom_template.id                                                        AS product_uom_id,
                 template.categ_id                                                      AS product_categ_id,
                 line.quantity / NULLIF(COALESCE(uom_line.factor, 1) / COALESCE(uom_template.factor, 1), 0.0) * (CASE WHEN move.move_type IN ('in_invoice','out_refund','in_receipt') THEN -1 ELSE 1 END)
                                                                                        AS quantity,
                 -line.balance * currency_table.rate                                    AS price_subtotal,
                (-line.balance * currency_table.rate) - line.discount                   AS net_sales,
                ((-line.balance- line.discount) / (NULLIF(line.quantity, 0.0) * (NULLIF(line.kg_weight, 0.0)/1000)) ) / 3.764                 AS rate_usd_tonne,           
                 -COALESCE(
                 -- Average line price
                 (line.balance / NULLIF(line.quantity, 0.0)) * (CASE WHEN move.move_type IN ('in_invoice','out_refund','in_receipt') THEN -1 ELSE 1 END)
                 -- convert to template uom
                 * (NULLIF(COALESCE(uom_line.factor, 1), 0.0) / NULLIF(COALESCE(uom_template.factor, 1), 0.0)),
                 0.0) * currency_table.rate                                             AS price_average,
                 COALESCE(partner.country_id, commercial_partner.country_id)            AS country_id
            '''

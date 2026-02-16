# -*- coding: utf-8 -*-

from odoo import models, fields, api,_


class arrow_print_wizard(models.Model):
	_inherit = 'stock.picking'
	_description = 'printout in a wizard'

	def button_print(self):
		for stock in self:
			created_popup = self.env['inventory.print'].create({'picking_type':self.picking_type_code}).id
			return {
				'name': _('Print..'),
				'type': 'ir.actions.act_window',
				'view_mode': 'form',
				'view_type': 'form',
				'res_model': 'inventory.print',
				'res_id': created_popup,
				'views':[(self.env.ref('arrow_print_wizard.view_print_wizard').id,'form')],
				'view_id': self.env.ref('arrow_print_wizard.view_print_wizard').id,
				'target': 'new'
				}







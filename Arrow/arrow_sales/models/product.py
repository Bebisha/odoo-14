from odoo import api, fields, models, _

from odoo.exceptions import UserError, ValidationError


class ProductProduct(models.Model):
    _inherit = 'product.product'

    pending_po_count = fields.Float(compute='get_pending_po')
    cpo_count = fields.Float(compute='get_pending_cpo')

    def action_open_cpo(self):
        po_line =self.env['client.purchase.line'].search([('product_id','=',self.id)])
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("arrow_sales.cpo_line_act_window")
        action['domain'] = [('id', 'in', po_line.ids)]
        return action

    def get_pending_cpo(self):
        self.cpo_count = 0
        if len(self) == 1:
            po_line = self.env['client.purchase.line'].search(
                [('product_id', '=', self.id)])
            pending = 0
            pending = sum(po_line.mapped('product_uom_qty'))
            self.cpo_count= pending

    def action_open_documents(self):
        doc_line = self.env['documents.document'].search([('product_id', '=', self.id)])
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("documents.document_action")
        action['domain'] = [('id', 'in', doc_line.ids)]
        return action

    @api.depends('default_code')
    def _compute_fieldvalue(self):
        for each in self:
            each.barcode = each.default_code

    def name_get(self):
        result = []
        for each in self:
            if each.default_code:
                name = each.default_code
            else:
                name = each.name
            result.append((each.id, name))
        return result

    def _compute_qty(self):
        for rec in self:
            balance_qty = rec.qty_available
            purchase_recordset = self.purchase_lines.filtered(
                lambda
                    x: x.state == 'purchase' and x.product_id.id == rec.id)
            if purchase_recordset:
                self.purchase_qty = sum(purchase_recordset.mapped('qty_received'))
            else:
                self.purchase_qty = 0.0

            sales_recordset = self.sale_lines.filtered(
                lambda
                    x: x.state == 'sale' and x.product_id.id == rec.id)
            if sales_recordset:
                self.sales_qty = sum(sales_recordset.mapped('qty_delivered'))
            else:
                self.sales_qty = 0.0

            draft_sales_recordset = self.draft_sale_lines.filtered(
                lambda
                    x: x.state in ('draft', 'waiting', 'waiting_second_approval') and x.product_id.id == rec.id)
            if draft_sales_recordset:
                self.draft_sales_qty = sum(draft_sales_recordset.mapped('product_uom_qty'))
                balance_qty -= sum(draft_sales_recordset.mapped('product_uom_qty'))
            else:
                self.draft_sales_qty = 0.0

            draft_purchase_recordset = self.draft_purchase_lines.filtered(
                lambda
                    x: x.state in ('draft', 'waiting', 'to approve') and x.product_id.id == rec.id)
            if draft_purchase_recordset:
                self.draft_purchase_qty = sum(draft_purchase_recordset.mapped('product_qty'))
            else:
                self.draft_purchase_qty = 0.0

            reservation_recordset = self.reservation_lines.filtered(
                lambda
                    x: x.picking_id.reservation_id != False and x.product_id.id == rec.id and x.picking_id.state != 'cancel')
            if reservation_recordset:
                self.reservation_qty = sum(reservation_recordset.mapped('product_uom_qty'))
                balance_qty -= sum(reservation_recordset.mapped('product_uom_qty'))
            else:
                self.reservation_qty = 0.0
            incoming_recordset = self.transfer_lines_incoming.filtered(
                lambda
                    x: x.picking_id.picking_type_id.code == 'incoming' and x.product_id.id == rec.id and x.picking_id.state == 'done')
            if incoming_recordset:
                self.incoming_qty = sum(incoming_recordset.mapped('qty_done'))
            else:
                self.incoming_qty = 0.0
            outgoing_recordset = self.transfer_lines_outgoing.filtered(
                lambda
                    x: x.picking_id.picking_type_id.code == 'outgoing' and x.product_id.id == rec.id and x.picking_id.state == 'done')
            if outgoing_recordset:
                self.outgoing_qty = sum(outgoing_recordset.mapped('qty_done'))
            else:
                self.outgoing_qty = 0.0
            cpo_recordset = self.cpo_lines.filtered(
                lambda
                    x: x.purchase_id.state == 'confirm' and x.product_id.id == rec.id)
            if cpo_recordset:
                self.cpo_qty = sum(cpo_recordset.mapped('product_uom_qty'))
            else:
                self.cpo_qty = 0.0
            sale_quot_recordset = self.sale_quot_lines.filtered(
                lambda x: x.product_id.id == rec.id)
            if sale_quot_recordset:
                self.sale_quot_qty = sum(sale_quot_recordset.mapped('product_uom_qty'))
            else:
                self.sale_quot_qty = 0.0
            rec.balance_qty = balance_qty

    def _compute_total(self):
        for rec in self:
            purchase_recordset = self.purchase_lines.filtered(
                lambda
                    x: x.state == 'purchase' and x.product_id.id == rec.id)
            if purchase_recordset:
                self.purchase_total = sum(purchase_recordset.mapped('price_subtotal'))
            else:
                self.purchase_total = 0.0
            sales_recordset = self.sale_lines.filtered(
                lambda
                    x: x.state == 'sale' and x.product_id.id == rec.id)
            if sales_recordset:
                self.sales_total = sum(sales_recordset.mapped('price_subtotal'))
            else:
                self.sales_total = 0.0

            draft_purchase_recordset = self.draft_purchase_lines.filtered(
                lambda
                    x: x.state == 'draft' and x.product_id.id == rec.id)
            if draft_purchase_recordset:
                self.draft_purchase_total = sum(draft_purchase_recordset.mapped('price_subtotal'))
            else:
                self.draft_purchase_total = 0.0

            draft_sales_recordset = self.draft_sale_lines.filtered(
                lambda
                    x: x.state == 'draft' and x.product_id.id == rec.id)
            if draft_sales_recordset:
                self.draft_sales_total = sum(draft_sales_recordset.mapped('price_subtotal'))
            else:
                self.draft_sales_total = 0.0

            # reservation_recordset = self.reservation_lines.filtered(
            #     lambda
            #         x: x.picking_id.reservation_id != False and x.product_id.id == rec.id)
            # if reservation_recordset:
            #     self.reservation_total = sum(reservation_recordset.mapped('price_total'))
            # else:
            #     self.reservation_total = 0.0
    def action_open_pending_po(self):
        po_line =self.env['purchase.order.line'].search([('product_id','=',self.id),('state','not in',['draft','cancel']),('qty_received','=',0)])
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("arrow_sales.po_line_act_window")
        action['domain'] = [('id', 'in', po_line.ids)]
        return action

    def get_pending_po(self):
        self.pending_po_count = 0
        if len(self) == 1:
            po_line = self.env['purchase.order.line'].search(
                [('product_id', '=', self.id), ('state', 'not in', ['draft', 'cancel']), ('qty_received', '=', 0)])
            pending = 0
            pending = sum(po_line.mapped('product_qty'))
            self.pending_po_count = pending


    # group_id = fields.Many2one('product.group', 'Group')
    # sub_group_id = fields.Many2one('product.sub.group', 'Sub Group')
    # brand_id = fields.Many2one('product.brand', 'Brand')
    # schedule_id = fields.Many2one('product.schedule', 'Schedule')
    # origin_id = fields.Many2one('res.country', 'Origin')
    # specification_id = fields.Many2one('product.specification', 'Specification')
    # size_id = fields.Many2one('product.size', 'Size')
    # type_id = fields.Many2one('product.type', 'Type')
    # grade_id = fields.Many2one('product.grade', 'Grade')
    # barcode = fields.Char('Barcode', compute='_compute_fieldvalue')
    # barcode = fields.Char('Barcode', related='default_code')


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    pending_po_count = fields.Float(compute='get_pending_po')
    cpo_count = fields.Float(compute='get_pending_cpo')

    def action_open_documents(self):
        prdct = self.env['product.product'].search([('product_tmpl_id', '=', self.id)])
        doc_line = self.env['documents.document'].search([('product_id', '=', prdct.id)])
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("documents.document_action")
        action['domain'] = [('id', 'in', doc_line.ids)]
        return action

    def get_pending_po(self):
        for rec in self:
            prdct = self.env['product.product'].search([('product_tmpl_id', '=', rec.id)])
            po_line = self.env['purchase.order.line'].search(
                [('product_id', '=', prdct.id), ('state', 'not in', ['draft', 'cancel']), ('qty_received', '=', 0)])
            pending = 0
            pending = sum(po_line.mapped('product_qty'))
            rec.pending_po_count= pending

    def get_pending_cpo(self):
        for rec in self:
            prdct = self.env['product.product'].search([('product_tmpl_id', '=', rec.id)])
            po_line = self.env['client.purchase.line'].search(
                [('product_id', '=', prdct.id)])
            pending = 0
            pending = sum(po_line.mapped('product_uom_qty'))
            rec.cpo_count= pending


    @api.depends('default_code')
    def _compute_fieldvalue(self):
        for each in self:
            each.barcode = each.default_code

    @api.constrains('default_code')
    def _check_default_code_dupication(self):
        """Item code duplication checking"""
        if self.default_code:
            product = self.env['product.template'].search(
                [('default_code', '=', self.default_code), ('id', '!=', self.id)])
            if len(product) > 0:
                raise ValidationError(_('Item code already exist.'))

    def _compute_qty(self):
        for rec in self:
            balance_qty = rec.qty_available
            purchase_recordset = self.purchase_lines.filtered(
                lambda
                    x: x.state == 'purchase' and x.product_id.id == rec.id)
            if purchase_recordset:
                self.purchase_qty = sum(purchase_recordset.mapped('qty_received'))
            else:
                self.purchase_qty = 0.0

            sales_recordset = self.sale_lines.filtered(
                lambda
                    x: x.state == 'sale' and x.product_id.id == rec.id)
            if sales_recordset:
                self.sales_qty = sum(sales_recordset.mapped('qty_delivered'))
            else:
                self.sales_qty = 0.0

            draft_sales_recordset = self.draft_sale_lines.filtered(
                lambda
                    x: x.state in ('draft', 'waiting', 'waiting_second_approval') and x.product_id.id == rec.id)

            if draft_sales_recordset:
                self.draft_sales_qty = sum(draft_sales_recordset.mapped('product_uom_qty'))
                balance_qty -= sum(draft_sales_recordset.mapped('product_uom_qty'))
            else:
                self.draft_sales_qty = 0.0

            draft_purchase_recordset = self.draft_purchase_lines.filtered(
                lambda
                    x: x.qty_received == 0.0 and x.product_id.id == rec.id)
            if draft_purchase_recordset:
                self.draft_purchase_qty = sum(draft_purchase_recordset.mapped('product_qty'))
            else:
                self.draft_purchase_qty = 0.0

            reservation_recordset = self.reservation_lines.filtered(
                lambda
                    x: x.picking_id.reservation_id != False and x.product_id.id == rec.id and x.picking_id.state != 'cancel')
            if reservation_recordset:
                self.reservation_qty = sum(reservation_recordset.mapped('product_uom_qty'))
                balance_qty -= sum(reservation_recordset.mapped('product_uom_qty'))

            else:
                self.reservation_qty = 0.0
            incoming_recordset = self.transfer_lines_incoming.filtered(
                lambda
                    x: x.picking_id.picking_type_id.code == 'incoming' and x.product_id.id == rec.id and x.picking_id.state == 'done')
            if incoming_recordset:
                self.incoming_qty = sum(incoming_recordset.mapped('qty_done'))
            else:
                self.incoming_qty = 0.0
            outgoing_recordset = self.transfer_lines_outgoing.filtered(
                lambda
                    x: x.picking_id.picking_type_id.code == 'outgoing' and x.product_id.id == rec.id and x.picking_id.state == 'done')
            if outgoing_recordset:
                self.outgoing_qty = sum(outgoing_recordset.mapped('qty_done'))
            else:
                self.outgoing_qty = 0.0

            cpo_recordset = self.cpo_lines.filtered(
                lambda
                    x: x.purchase_id.state == 'confirm' and x.product_id.id == rec.id)
            if cpo_recordset:
                self.cpo_qty = sum(cpo_recordset.mapped('product_uom_qty'))
            else:
                self.cpo_qty = 0.0

            sale_quot_recordset = self.sale_quot_lines.filtered(
                lambda x: x.product_id.id == rec.id)
            if sale_quot_recordset:
                self.sale_quot_qty = sum(sale_quot_recordset.mapped('product_uom_qty'))
            else:
                self.sale_quot_qty = 0.0
            self.balance_qty = balance_qty

    def _compute_total(self):
        for rec in self:
            purchase_recordset = self.purchase_lines.filtered(
                lambda
                    x: x.state == 'purchase' and x.product_id.id == rec.id)
            if purchase_recordset:
                self.purchase_total = sum(purchase_recordset.mapped('price_subtotal'))
            else:
                self.purchase_total = 0.0
            sales_recordset = self.sale_lines.filtered(
                lambda
                    x: x.state == 'sale' and x.product_id.id == rec.id)
            if sales_recordset:
                self.sales_total = sum(sales_recordset.mapped('price_subtotal'))
            else:
                self.sales_total = 0.0

            draft_purchase_recordset = self.draft_purchase_lines.filtered(
                lambda
                    x: x.state == 'draft' and x.product_id.id == rec.id)
            if draft_purchase_recordset:
                self.draft_purchase_total = sum(draft_purchase_recordset.mapped('price_subtotal'))
            else:
                self.draft_purchase_total = 0.0

            draft_sales_recordset = self.draft_sale_lines.filtered(
                lambda
                    x: x.state == 'draft' and x.product_id.id == rec.id)
            if draft_sales_recordset:
                self.draft_sales_total = sum(draft_sales_recordset.mapped('price_subtotal'))
            else:
                self.draft_sales_total = 0.0

            cpo_recordset = self.cpo_lines.filtered(
                lambda
                    x: x.purchase_id.state == 'confirm' and x.product_id.id == rec.id)
            if cpo_recordset:
                self.cpo_total = sum(cpo_recordset.mapped('price_subtotal'))
            else:
                self.cpo_total = 0.0

            sale_quot_recordset = self.sale_quot_lines.filtered(
                lambda x: x.product_id.id == rec.id)
            if sale_quot_recordset:
                self.sale_quot_total = sum(sale_quot_recordset.mapped('price_subtotal'))
            else:
                self.sale_quot_total = 0.0

    @api.depends('kg_weight', 'volume')
    def _compute_feet(self):
        for rec in self:
            if rec.volume:
                rec.kg_feet = rec.kg_weight / rec.volume / 3.28
            else:
                rec.kg_feet = 0

    def action_open_pending_po(self):
        prdct = self.env['product.product'].search([('product_tmpl_id','=',self.id)])
        po_line =self.env['purchase.order.line'].search([('product_id','=',prdct.id),('state','not in',['draft','cancel']),('qty_received','=',0)])
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("arrow_sales.po_line_act_window")
        action['domain'] = [('id', 'in', po_line.ids)]
        return action

    def action_open_cpo(self):
        prdct = self.env['product.product'].search([('product_tmpl_id','=',self.id)])
        po_line =self.env['client.purchase.line'].search([('product_id','=',prdct.id)])
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id("arrow_sales.cpo_line_act_window")
        action['domain'] = [('id', 'in', po_line.ids)]
        return action

    group_id = fields.Many2one('product.group', 'Group')
    sub_group_id = fields.Many2one('product.sub.group', 'Sub Group')
    brand_id = fields.Many2one('product.brand', 'Brand')
    schedule_id = fields.Many2one('product.schedule', 'Schedule')
    origin_id = fields.Many2one('res.country', 'Origin')
    specification_id = fields.Many2one('product.specification', 'Specification')
    size_id = fields.Many2one('product.size', 'Size')
    type_id = fields.Many2one('product.type', 'Type')
    grade_id = fields.Many2one('product.grade', 'Grade')
    item_id = fields.Many2one('product.name', 'Product')
    approval_status = fields.Selection([('approved', 'Approved'), ('not_approved', 'Non-Approved')], 'Approval Status')
    # barcode = fields.Char('Barcode', compute='_compute_fieldvalue')
    barcode = fields.Char('Barcode', related='default_code', readonly=True)
    kg_per_feet = fields.Float('KG Per Feet')
    kg_per_meter = fields.Float('KG Per Meter/PCS')

    purchase_lines = fields.One2many('purchase.order.line', 'product_id', 'Purchase Order',
                                     domain=[('order_id.state', '=', 'purchase'), ('qty_received', '>', 0)])
    purchase_qty = fields.Float('Purchase Qty', compute='_compute_qty')
    purchase_total = fields.Monetary('Amount', compute='_compute_total')

    sale_lines = fields.One2many('sale.order.line', 'product_id', 'Sale Order',
                                 domain=[('order_id.state', '=', 'sale'), ('qty_delivered', '>', 0)])
    sales_qty = fields.Float('Sale Qty', compute='_compute_qty')
    sales_total = fields.Monetary('Amount', compute='_compute_total')

    draft_purchase_lines = fields.One2many('purchase.order.line', 'product_id', 'Purchase Order',
                                           domain=[('qty_received', '=', 0)])
    draft_purchase_qty = fields.Float('Purchase Qty', compute='_compute_qty')
    draft_purchase_total = fields.Monetary('Amount', compute='_compute_total')

    draft_sale_lines = fields.One2many('sale.order.line', 'product_id', 'Sale Order',
                                       domain=[('qty_delivered', '=', 0)])
    draft_sales_qty = fields.Float('Sale Qty', compute='_compute_qty')
    draft_sales_total = fields.Monetary('Amount', compute='_compute_total')

    cpo_lines = fields.One2many('client.purchase.line', 'product_id', 'Client PO',
                                domain=[('purchase_id.state', '=', 'confirm')])
    cpo_qty = fields.Float('CPO Qty', compute='_compute_qty')
    cpo_total = fields.Monetary('Amount', compute='_compute_total')

    sale_quot_lines = fields.One2many('sale.quotation.line', 'product_id', 'Sale Quotation',
                                      )
    sale_quot_qty = fields.Float('Sale Quotation Qty', compute='_compute_qty')
    sale_quot_total = fields.Monetary('Amount', compute='_compute_total')

    reservation_lines = fields.One2many('stock.move.line', 'product_id', 'Reservation',
                                        domain=[('picking_id.reservation_id', '!=', False),
                                                ('picking_id.state', '!=', 'cancel')])
    reservation_qty = fields.Float('Reserve Qty', compute='_compute_qty')
    balance_qty = fields.Float('Balance Qty', compute='_compute_qty')
    transfer_lines_incoming = fields.One2many('stock.move.line', 'product_id', 'Incoming',
                                              domain=[('picking_id.picking_type_id.code', '=', 'incoming'),
                                                      ('picking_id.state', '=', 'done')])
    transfer_lines_outgoing = fields.One2many('stock.move.line', 'product_id', 'Outgoing',
                                              domain=[('picking_id.picking_type_id.code', '=', 'outgoing'),
                                                      ('picking_id.state', '=', 'done')])
    incoming_qty = fields.Float('Incoming Qty', compute='_compute_qty')
    outgoing_qty = fields.Float('Outgoing Qty', compute='_compute_qty')
    kg_feet = fields.Float('KG Per Feet', compute='_compute_feet')
    note = fields.Text()

    '''# added by ameen for data import'''

    kg_weight = fields.Float('Weight in Kg/MTR')
    kg_od_mm = fields.Float('OD/MM')
    kg_od_inch = fields.Float('OD/INCH')
    kg_th_mm = fields.Char('With TH/MM')
    kg_th_inch = fields.Float('With TH/INCH')
    kg_stock_unit = fields.Char('Stock Unit')


class ProductGroup(models.Model):
    _name = 'product.group'

    name = fields.Char('Name')
    code = fields.Char('Code')

    @api.constrains('name')
    def check_name(self):
        for x in self:
            if x.name:
                boe_rec = self.env['product.group'].search(
                    [('name', '=', x.name), ('id', '!=', x.id)])
                if boe_rec:
                    raise UserError(_('Exists ! Name must be unique !'))

    def name_get(self):
        result = []
        for each in self:
            if each.code:
                name = each.name + '[' + each.code + ']'
            else:
                name = each.name
            result.append((each.id, name))
        return result


class ProductSubGroup(models.Model):
    _name = 'product.sub.group'

    name = fields.Char('Name')
    code = fields.Char('Code')

    def name_get(self):
        result = []
        for each in self:
            if each.code:
                name = each.name + '[' + each.code + ']'
            else:
                name = each.name
            result.append((each.id, name))
        return result

    @api.constrains('name')
    def check_name(self):
        for x in self:
            if x.name:
                boe_rec = self.env['product.sub.group'].search(
                    [('name', '=', x.name), ('id', '!=', x.id)])
                if boe_rec:
                    raise UserError(_('Exists ! Name must be unique !'))


class ProductBrand(models.Model):
    _name = 'product.brand'

    name = fields.Char('Name')
    code = fields.Char('Code')

    def name_get(self):
        result = []
        for each in self:
            if each.code:
                name = each.name + '[' + each.code + ']'
            else:
                name = each.name
            result.append((each.id, name))
        return result

    @api.constrains('name')
    def check_name(self):
        for x in self:
            if x.name:
                boe_rec = self.env['product.brand'].search(
                    [('name', '=', x.name), ('id', '!=', x.id)])
                if boe_rec:
                    raise UserError(_('Exists ! Name must be unique !'))


class ProductSchedule(models.Model):
    _name = 'product.schedule'

    name = fields.Char('Name')
    code = fields.Char('Code')
    size_mm = fields.Float('MM')

    def name_get(self):
        result = []
        for each in self:
            if each.code:
                name = each.name + '[' + each.code + ']'
            else:
                name = each.name
            result.append((each.id, name))
        return result

    @api.constrains('name')
    def check_name(self):
        for x in self:
            if x.name:
                boe_rec = self.env['product.schedule'].search(
                    [('name', '=', x.name), ('id', '!=', x.id)])
                if boe_rec:
                    raise UserError(_('Exists ! Name must be unique !'))


class ProductOrigin(models.Model):
    _name = 'product.origin'

    name = fields.Char('Name')
    code = fields.Char('Code')

    def name_get(self):
        result = []
        for each in self:
            if each.code:
                name = each.name + '[' + each.code + ']'
            else:
                name = each.name
            result.append((each.id, name))
        return result

    @api.constrains('name')
    def check_name(self):
        for x in self:
            if x.name:
                boe_rec = self.env['product.origin'].search(
                    [('name', '=', x.name), ('id', '!=', x.id)])
                if boe_rec:
                    raise UserError(_('Exists ! Name must be unique !'))


class ProductSpecification(models.Model):
    _name = 'product.specification'

    name = fields.Char('Name')
    code = fields.Char('Code')

    def name_get(self):
        result = []
        for each in self:
            if each.code:
                name = each.name + '[' + each.code + ']'
            else:
                name = each.name
            result.append((each.id, name))
        return result

    @api.constrains('name')
    def check_name(self):
        for x in self:
            if x.name:
                boe_rec = self.env['product.specification'].search(
                    [('name', '=', x.name), ('id', '!=', x.id)])
                if boe_rec:
                    raise UserError(_('Exists ! Name must be unique !'))

    @api.model
    def name_search(self, name, args=None, operator='ilike', limit=100):
        args = args or []
        recs = self.browse()
        if name:
            recs = self.search([('code', operator, name)] + args, limit=limit)
        if not recs:
            recs = self.search([('name', operator, name)] + args, limit=limit)
        return recs.name_get()


class ProductSize(models.Model):
    _name = 'product.size'

    name = fields.Char('Name')
    code = fields.Char('Code')
    size_mm = fields.Float('MM')

    @api.constrains('name')
    def check_name(self):
        for x in self:
            if x.name:
                boe_rec = self.env['product.size'].search(
                    [('name', '=', x.name), ('id', '!=', x.id)])
                if boe_rec:
                    raise UserError(_('Exists ! Name must be unique !'))


class ProductType(models.Model):
    _name = 'product.type'

    name = fields.Char('Name')
    code = fields.Char('Code')

    @api.constrains('name')
    def check_name(self):
        for x in self:
            if x.name:
                boe_rec = self.env['product.type'].search(
                    [('name', '=', x.name), ('id', '!=', x.id)])
                if boe_rec:
                    raise UserError(_('Exists ! Name must be unique !'))


class ProductGrade(models.Model):
    _name = 'product.grade'

    name = fields.Char('Name')
    code = fields.Char('Code')

    def name_get(self):
        result = []
        for each in self:
            if each.code:
                name = each.name + '[' + each.code + ']'
            else:
                name = each.name
            result.append((each.id, name))
        return result

    @api.constrains('name')
    def check_name(self):
        for x in self:
            if x.name:
                boe_rec = self.env['product.grade'].search(
                    [('name', '=', x.name), ('id', '!=', x.id)])
                if boe_rec:
                    raise UserError(_('Exists ! Name must be unique !'))


class ProductName(models.Model):
    _name = 'product.name'

    name = fields.Char('Name')
    code = fields.Char('Code')

    @api.constrains('name')
    def check_name(self):
        for x in self:
            if x.name:
                boe_rec = self.env['product.name'].search(
                    [('name', '=', x.name), ('id', '!=', x.id)])
                if boe_rec:
                    raise UserError(_('Exists ! Name must be unique !'))

# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError


class AiProvider(models.Model):
    """AI provider configured by administrators in the ConceptStore portal (spec 001, FR-015..FR-019).

    The API key is encrypted by the portal (AES-256-GCM); Odoo only stores the ciphertext and the
    last 4 characters. The secret that decrypts it never reaches Odoo.
    """

    _name = 'method_minori.ai_provider'
    _description = 'Proveedor de IA (ConceptStore)'
    _order = 'company_id, provider'

    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, index=True,
        default=lambda self: self.env.company,
    )
    provider = fields.Selection(
        [('anthropic', 'Anthropic (Claude)'), ('openai', 'OpenAI'), ('google', 'Google (Gemini)'),
         ('deepseek', 'DeepSeek')],
        string='Proveedor', required=True,
    )
    model_name = fields.Char(string='Modelo')
    key_ciphertext = fields.Text(string='Clave cifrada', copy=False)
    key_last4 = fields.Char(string='Clave (últimos 4)', size=4, copy=False)
    # New providers start disabled: enabling requires a successful connection test.
    active = fields.Boolean(string='Activo', default=False)
    is_default = fields.Boolean(string='Por defecto', copy=False)
    last_test_at = fields.Datetime(string='Última prueba', copy=False)
    last_test_ok = fields.Boolean(string='Prueba exitosa', copy=False)
    last_test_message = fields.Char(string='Resultado de la prueba', copy=False)
    usage_month = fields.Char(string='Mes de uso', size=7, copy=False)
    usage_count = fields.Integer(string='Usos del mes', copy=False)

    _sql_constraints = [
        ('company_provider_unique', 'unique(company_id, provider)',
         'Cada proveedor de IA solo puede configurarse una vez por compañía.'),
    ]

    @api.constrains('is_default', 'company_id')
    def _check_single_default(self):
        for rec in self.filtered('is_default'):
            count = self.with_context(active_test=False).search_count([
                ('company_id', '=', rec.company_id.id),
                ('is_default', '=', True),
            ])
            if count > 1:
                raise ValidationError(_('Solo un proveedor de IA puede ser el predeterminado por compañía.'))

    @api.constrains('active', 'last_test_ok', 'model_name')
    def _check_enabled_requires_test(self):
        for rec in self:
            if rec.active and not rec.last_test_ok:
                raise ValidationError(
                    _('Prueba la conexión con éxito antes de activar el proveedor de IA.'))
            if rec.active and not rec.model_name:
                raise ValidationError(_('Elige un modelo antes de activar el proveedor de IA.'))

    def write(self, vals):
        # A disabled provider cannot stay as the company default.
        if 'active' in vals and not vals['active']:
            vals = dict(vals, is_default=False)
        return super().write(vals)

    @api.model
    def _current_month(self):
        return fields.Date.context_today(self).strftime('%Y-%m')

    @api.model
    def get_runtime_config(self):
        """Default enabled provider of the current company, readable by any portal user.

        Returns only ``id``, ``provider``, ``model_name`` and ``key_ciphertext`` (never plaintext), or
        False. The id is not secret: the portal needs it for ``register_usage``.
        """
        rec = self.sudo().search([
            ('company_id', '=', self.env.company.id),
            ('active', '=', True),
            ('is_default', '=', True),
        ], limit=1)
        if not rec:
            return False
        return {
            'id': rec.id,
            'provider': rec.provider,
            'model_name': rec.model_name or False,
            'key_ciphertext': rec.key_ciphertext or False,
        }

    @api.model
    def register_usage(self, provider_id):
        """Count one AI check for the provider, restarting the counter when the month changes."""
        rec = self.sudo().with_context(active_test=False).browse(int(provider_id)).exists()
        if not rec or rec.company_id not in self.env.companies:
            raise AccessError(_('Proveedor de IA no disponible para esta compañía.'))
        month = self._current_month()
        count = rec.usage_count + 1 if rec.usage_month == month else 1
        rec.write({'usage_month': month, 'usage_count': count})
        return count

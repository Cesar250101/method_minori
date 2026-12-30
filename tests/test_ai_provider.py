# -*- coding: utf-8 -*-
from psycopg2 import IntegrityError

from odoo import fields
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger

CIPHERTEXT = 'v1:aXY=:dGFn:ZGF0YQ=='


@tagged('post_install', '-at_install')
class TestAiProvider(TransactionCase):
    """AI provider configuration stored for the ConceptStore portal (spec 001, data-model.md)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Provider = cls.env['method_minori.ai_provider']
        cls.company = cls.env.company
        # Creating companies is unreliable with the localization addons of the test DB: reuse one.
        cls.other_company = cls.env['res.company'].search([('id', '!=', cls.company.id)], limit=1)
        cls.supplier = new_test_user(
            cls.env, login='ai_supplier_user',
            groups='base.group_user,method_minori.group_proveedores_marcas_user',
        )
        cls.sale_manager = new_test_user(
            cls.env, login='ai_sale_manager',
            groups='base.group_user,sales_team.group_sale_manager',
        )

    def _create(self, provider='anthropic', **vals):
        values = {
            'provider': provider,
            'model_name': 'model-x',
            'key_ciphertext': CIPHERTEXT,
            'key_last4': 'abcd',
        }
        values.update(vals)
        return self.Provider.create(values)

    def _require_other_company(self):
        if not self.other_company:
            self.skipTest('The test database has a single company.')

    def _enable(self, record, default=False):
        record.write({'last_test_ok': True, 'last_test_at': fields.Datetime.now()})
        record.write({'active': True, 'is_default': default})
        return record

    def test_created_inactive_and_untested(self):
        rec = self._create()
        self.assertFalse(rec.active)
        self.assertFalse(rec.last_test_ok)
        self.assertFalse(rec.is_default)
        self.assertEqual(rec.company_id, self.company)

    def test_unique_provider_per_company(self):
        self._create('openai')
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError), self.cr.savepoint():
            self._create('openai')

    def test_same_provider_in_another_company(self):
        self._require_other_company()
        self._create('openai')
        self._create('openai', company_id=self.other_company.id)

    def test_deepseek_can_be_the_default_provider(self):
        self._enable(self._create('deepseek'), default=True)
        config = self.Provider.with_user(self.supplier).get_runtime_config()
        self.assertEqual(config['provider'], 'deepseek')

    def test_single_default_per_company(self):
        self._enable(self._create('anthropic'), default=True)
        second = self._enable(self._create('openai'))
        with self.assertRaises(ValidationError):
            second.write({'is_default': True})

    def test_default_in_another_company_does_not_conflict(self):
        self._require_other_company()
        self._enable(self._create('anthropic'), default=True)
        self._enable(self._create('openai', company_id=self.other_company.id), default=True)

    def test_cannot_enable_without_successful_test(self):
        rec = self._create()
        with self.assertRaises(ValidationError):
            rec.write({'active': True})
        rec.write({'last_test_ok': False, 'last_test_message': 'Clave inválida'})
        with self.assertRaises(ValidationError):
            rec.write({'active': True})
        self._enable(rec)
        self.assertTrue(rec.active)

    def test_cannot_enable_without_model(self):
        rec = self._create(model_name=False)
        rec.write({'last_test_ok': True})
        with self.assertRaises(ValidationError):
            rec.write({'active': True})
        rec.write({'model_name': 'model-x', 'active': True})
        self.assertTrue(rec.active)
        with self.assertRaises(ValidationError):
            rec.write({'model_name': False})

    def test_disabling_clears_default(self):
        rec = self._enable(self._create(), default=True)
        rec.write({'active': False})
        self.assertFalse(rec.is_default)

    def test_supplier_has_no_access(self):
        rec = self._create()
        provider_as_supplier = self.Provider.with_user(self.supplier)
        with self.assertRaises(AccessError):
            provider_as_supplier.browse(rec.id).read(['key_ciphertext'])
        with self.assertRaises(AccessError):
            provider_as_supplier.search([])
        with self.assertRaises(AccessError):
            provider_as_supplier.create({'provider': 'google'})

    def test_sale_manager_can_create_and_write(self):
        provider_as_manager = self.Provider.with_user(self.sale_manager)
        rec = provider_as_manager.create({
            'provider': 'google', 'key_ciphertext': CIPHERTEXT, 'key_last4': 'wxyz',
        })
        rec.write({'model_name': 'gemini-x', 'last_test_ok': True})
        rec.write({'active': True, 'is_default': True})
        self.assertEqual(rec.read(['model_name'])[0]['model_name'], 'gemini-x')
        rec.unlink()

    def test_runtime_config_returns_only_default_of_current_company(self):
        self.assertFalse(self.Provider.with_user(self.supplier).get_runtime_config())
        self._enable(self._create('anthropic'))
        self._enable(self._create('openai', model_name='gpt-x'), default=True)
        if self.other_company:
            self._enable(self._create('google', company_id=self.other_company.id), default=True)
        default = self.Provider.search([('provider', '=', 'openai'), ('company_id', '=', self.company.id)])
        config = self.Provider.with_user(self.supplier).get_runtime_config()
        self.assertEqual(config, {
            'id': default.id, 'provider': 'openai', 'model_name': 'gpt-x', 'key_ciphertext': CIPHERTEXT,
        })

    def test_runtime_config_ignores_inactive_default(self):
        rec = self._enable(self._create(), default=True)
        rec.write({'active': False})
        self.assertFalse(self.Provider.get_runtime_config())

    def test_register_usage_rolls_month(self):
        rec = self._create()
        current = fields.Date.context_today(rec).strftime('%Y-%m')
        rec.write({'usage_month': '2000-01', 'usage_count': 5})
        self.Provider.with_user(self.supplier).register_usage(rec.id)
        self.assertEqual((rec.usage_month, rec.usage_count), (current, 1))
        self.Provider.with_user(self.supplier).register_usage(rec.id)
        self.assertEqual(rec.usage_count, 2)

    def test_register_usage_rejects_other_company(self):
        self._require_other_company()
        rec = self._create('google', company_id=self.other_company.id)
        with self.assertRaises(AccessError):
            self.Provider.with_user(self.supplier).register_usage(rec.id)
        self.assertEqual(rec.usage_count, 0)

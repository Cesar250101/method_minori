# -*- coding: utf-8 -*-
import json

from odoo import fields
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestProductQualityFields(TransactionCase):
    """Plain quality fields written by the ConceptStore portal (spec 001, data-model.md)."""

    def test_fields_are_plain_and_typed(self):
        tmpl_fields = self.env['product.template']._fields
        expected = {
            'cs_quality_level': 'selection',
            'cs_quality_findings': 'text',
            'cs_quality_checked_at': 'datetime',
            'cs_image_sha256': 'char',
            'cs_ai_image_result': 'text',
        }
        for name, ftype in expected.items():
            self.assertIn(name, tmpl_fields, name)
            field = tmpl_fields[name]
            self.assertEqual(field.type, ftype, name)
            # Constitution III: no computed fields, stored as plain columns.
            self.assertFalse(field.compute, name)
            self.assertTrue(field.store, name)
        self.assertEqual(tmpl_fields['cs_image_sha256'].size, 64)

    def test_selection_values(self):
        selection = dict(self.env['product.template']._fields['cs_quality_level'].selection)
        self.assertEqual(set(selection), {'good', 'improve', 'reject', 'unknown'})

    def test_defaults_on_new_product(self):
        product = self.env['product.template'].create({'name': 'Quality default'})
        self.assertEqual(product.cs_quality_level, 'unknown')
        self.assertFalse(product.cs_quality_findings)
        self.assertFalse(product.cs_quality_checked_at)
        self.assertFalse(product.cs_image_sha256)
        self.assertFalse(product.cs_ai_image_result)

    def test_portal_can_write_each_level(self):
        product = self.env['product.template'].create({'name': 'Quality write'})
        findings = json.dumps([{'ruleId': 'image.min_side', 'severity': 'reject'}])
        now = fields.Datetime.now()
        for level in ('good', 'improve', 'reject', 'unknown'):
            product.write({
                'cs_quality_level': level,
                'cs_quality_findings': findings,
                'cs_quality_checked_at': now,
                'cs_image_sha256': 'a' * 64,
                'cs_ai_image_result': '{"status": "ok", "findings": []}',
            })
            self.assertEqual(product.cs_quality_level, level)
        self.assertEqual(json.loads(product.cs_quality_findings)[0]['ruleId'], 'image.min_side')
        self.assertEqual(product.cs_quality_checked_at, now)

    def test_invalid_level_rejected(self):
        product = self.env['product.template'].create({'name': 'Quality invalid'})
        with self.assertRaises(ValueError):
            product.write({'cs_quality_level': 'excellent'})

# -*- coding: utf-8 -*-

from odoo import fields, models

CS_QUALITY_LEVELS = [
    ('good', 'Bien'),
    ('improve', 'Mejorable'),
    ('reject', 'No aceptable'),
    ('unknown', 'Sin evaluar'),
]


class ProductTemplateContentQuality(models.Model):
    """Content quality written by the ConceptStore portal on every product save (spec 001).

    Plain fields on purpose: the portal evaluates the rules and writes the result, so the product
    list can show it without downloading image data. Products edited only in the backend keep
    their last value.
    """

    _inherit = 'product.template'

    cs_quality_level = fields.Selection(
        CS_QUALITY_LEVELS,
        string='Calidad del contenido',
        default='unknown',
        copy=False,
        help='Worst of the main image and text levels, evaluated by the ConceptStore portal.',
    )
    cs_quality_findings = fields.Text(
        string='Hallazgos de calidad',
        copy=False,
        help='JSON array of quality findings from the last portal evaluation.',
    )
    cs_quality_checked_at = fields.Datetime(string='Calidad evaluada el', copy=False)
    cs_image_sha256 = fields.Char(
        string='Hash de imagen revisada por IA',
        size=64,
        copy=False,
        help='SHA-256 of the main image last reviewed by AI.',
    )
    cs_ai_image_result = fields.Text(
        string='Revisión de imagen con IA',
        copy=False,
        help='JSON of the last AI image review; reused while the image hash matches.',
    )

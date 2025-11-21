# app/data_model_rules.py
"""
Field-level rules for data model validation.
Defines which fields are critical and how they should be validated.
"""

from pydantic import BaseModel
from typing import Optional


class FieldRule(BaseModel):
    """Rule for validating a specific field in DocumentoLegal."""
    
    critical: bool = True
    """Whether this field is critical for legal equivalence"""
    
    must_exist_original: bool = True
    """Whether we expect this field to exist in the original document"""
    
    must_exist_simplified: bool = True
    """Whether this field must be preserved in the simplified version"""
    
    allow_change: bool = False
    """Whether the field value can change (if False, we expect equivalence)"""
    
    guia_hint: Optional[str] = None
    """Hint from the Guía de Redacción Jurídica Clara about this field"""


# Field rules for data model validation
# LAX configuration: only a few critical fields to avoid too many rejections
FIELD_RULES = {
    # Encabezado institucional - critical fields
    "encabezado_institucional.fecha_resolucion": FieldRule(
        critical=True,
        must_exist_original=True,
        must_exist_simplified=True,
        allow_change=False,
        guia_hint="La fecha debe mantenerse y expresarse de forma clara. Estilo: 'En [Ciudad], a 1 de febrero de 2023'."
    ),
    
    "encabezado_institucional.organo_judicial": FieldRule(
        critical=True,
        must_exist_original=True,
        must_exist_simplified=True,
        allow_change=False,
        guia_hint="El órgano judicial debe identificarse claramente sin mayúsculas expresivas innecesarias."
    ),
    
    # Identificación de partes - critical
    "identificacion_partes.nombre_demandante": FieldRule(
        critical=True,
        must_exist_original=True,
        must_exist_simplified=True,
        allow_change=False,
        guia_hint="El nombre del demandante debe mantenerse exactamente. Usar 'Sr./Sra.' para personas intervinientes."
    ),
    
    "identificacion_partes.nombre_demandado": FieldRule(
        critical=True,
        must_exist_original=True,
        must_exist_simplified=True,
        allow_change=False,
        guia_hint="El nombre del demandado debe mantenerse exactamente. Usar 'Sr./Sra.' para personas intervinientes."
    ),
    
    # Decisión/Fallo - most critical section
    "decision_fallo.declaracion_expresa": FieldRule(
        critical=True,
        must_exist_original=True,
        must_exist_simplified=True,
        allow_change=False,
        guia_hint="La declaración expresa del fallo debe conservarse íntegra. Es la parte más crítica del documento."
    ),
    
    "decision_fallo.consecuencias_juridicas": FieldRule(
        critical=True,
        must_exist_original=True,
        must_exist_simplified=True,
        allow_change=False,
        guia_hint="Las consecuencias jurídicas (nulidad, condena, restitución) deben expresarse claramente sin alteración."
    ),
    
    # Recursos - critical for citizen action
    "recursos.plazo_recurso": FieldRule(
        critical=True,
        must_exist_original=True,
        must_exist_simplified=True,
        allow_change=False,
        guia_hint="El plazo de recurso debe aparecer claro. La Guía recomienda expresar plazos en cifras (p. ej., '10 días')."
    ),
    
    # Non-critical but important fields (for reference)
    "encabezado_institucional.tipo_resolucion": FieldRule(
        critical=False,
        must_exist_original=True,
        must_exist_simplified=True,
        allow_change=False,
        guia_hint="El tipo de resolución (Sentencia/Auto) debe indicarse claramente."
    ),
    
    "costas_procesales.pronunciamiento_costas": FieldRule(
        critical=False,
        must_exist_original=True,
        must_exist_simplified=True,
        allow_change=False,
        guia_hint="El pronunciamiento sobre costas debe ser claro: quién paga y por qué."
    ),
}


def get_critical_fields() -> list[str]:
    """Return list of all critical field paths."""
    return [path for path, rule in FIELD_RULES.items() if rule.critical]


def get_all_field_paths() -> list[str]:
    """Return list of all field paths with rules."""
    return list(FIELD_RULES.keys())


def is_critical_field(field_path: str) -> bool:
    """Check if a field path is marked as critical."""
    rule = FIELD_RULES.get(field_path)
    return rule.critical if rule else False


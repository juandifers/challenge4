# app/data_model_checks.py
"""
Data model comparison and validation logic.
Compares original vs simplified DocumentoLegal objects based on field rules.
"""

import logging
from pydantic import BaseModel
from typing import List, Optional, Any
from datetime import date

from .schema import DocumentoLegal
from .data_model_rules import FIELD_RULES, FieldRule

logger = logging.getLogger(__name__)


class FieldDiff(BaseModel):
    """Represents a difference between original and simplified field values."""
    
    field: str
    """Dotted path to the field (e.g., 'encabezado_institucional.fecha_resolucion')"""
    
    original: Optional[str]
    """Value in original document (as string)"""
    
    simplified: Optional[str]
    """Value in simplified document (as string)"""
    
    severity: str
    """Severity: 'critical_missing', 'critical_changed', 'noncritical_changed'"""


class FieldMatch(BaseModel):
    """Represents a field that matches between original and simplified."""
    
    field: str
    """Dotted path to the field"""
    
    value: Optional[str]
    """The matching value (as string)"""
    
    is_critical: bool
    """Whether this is a critical field"""


class DataModelCheckResult(BaseModel):
    """Result of data model comparison between original and simplified documents."""
    
    ok: bool
    """Whether the data model check passed (no critical issues)"""
    
    # SIMILARITIES
    matched_fields: List[FieldMatch]
    """List of fields that match between original and simplified"""
    
    # DIFFERENCES
    missing_critical: List[str]
    """List of critical fields missing from simplified version"""
    
    changed_critical: List[FieldDiff]
    """List of critical fields that changed value"""
    
    changed_noncritical: List[FieldDiff]
    """List of non-critical fields that changed value"""
    
    missing_in_original: List[str]
    """List of fields present in simplified but missing in original"""
    
    missing_in_simplified: List[str]
    """List of fields present in original but missing in simplified (non-critical)"""
    
    # STATISTICS
    total_fields_checked: int
    """Total number of fields checked"""
    
    match_rate: float
    """Percentage of fields that match (0.0 to 1.0)"""
    
    notes: List[str]
    """Additional notes and guidance hints"""


def _get_field_value(doc: DocumentoLegal, path: str) -> Any:
    """
    Get value from a DocumentoLegal object using dotted path notation.
    
    Args:
        doc: DocumentoLegal object
        path: Dotted path like 'encabezado_institucional.fecha_resolucion'
    
    Returns:
        The value at that path, or None if not found
    """
    obj = doc
    for attr in path.split("."):
        obj = getattr(obj, attr, None)
        if obj is None:
            return None
    return obj


def _normalize_value(value: Any) -> str:
    """
    Normalize a field value for comparison.
    
    Handles dates, strings, lists, etc. and normalizes whitespace/case.
    """
    if value is None:
        return ""
    
    # Handle dates
    if isinstance(value, date):
        return value.isoformat()
    
    # Handle lists (e.g., list of lawyers, laws)
    if isinstance(value, list):
        # Sort and join for comparison
        normalized_items = [_normalize_value(item) for item in value]
        return ", ".join(sorted(normalized_items))
    
    # Convert to string, strip, lowercase
    return str(value).strip().lower()


def _values_equivalent(orig_val: Any, simp_val: Any) -> bool:
    """
    Check if two values are equivalent (after normalization).
    
    Uses lax comparison: normalizes whitespace, case, punctuation.
    """
    if orig_val is None and simp_val is None:
        return True
    
    if orig_val is None or simp_val is None:
        return False
    
    # Normalize and compare
    norm_orig = _normalize_value(orig_val)
    norm_simp = _normalize_value(simp_val)
    
    # Exact match
    if norm_orig == norm_simp:
        return True
    
    # LAX: If one is substring of the other (handles partial extraction)
    if norm_orig in norm_simp or norm_simp in norm_orig:
        return True
    
    # LAX: If they share significant overlap (e.g., date formatting differences)
    # Remove all non-alphanumeric for comparison
    import re
    clean_orig = re.sub(r'[^\w]', '', norm_orig)
    clean_simp = re.sub(r'[^\w]', '', norm_simp)
    
    if clean_orig and clean_simp and clean_orig == clean_simp:
        return True
    
    return False


def check_data_model(original: DocumentoLegal, simplified: DocumentoLegal) -> DataModelCheckResult:
    """
    Compare original and simplified DocumentoLegal objects based on field rules.
    
    Args:
        original: DocumentoLegal extracted from original text
        simplified: DocumentoLegal extracted from simplified text
    
    Returns:
        DataModelCheckResult with validation results including similarities and differences
    """
    # Results containers
    matched_fields: List[FieldMatch] = []
    missing_critical: List[str] = []
    changed_critical: List[FieldDiff] = []
    changed_noncritical: List[FieldDiff] = []
    missing_in_original: List[str] = []
    missing_in_simplified: List[str] = []
    notes: List[str] = []
    
    total_fields = len(FIELD_RULES)
    matched_count = 0
    
    # Iterate through all field rules
    for path, rule in FIELD_RULES.items():
        orig_val = _get_field_value(original, path)
        simp_val = _get_field_value(simplified, path)
        
        # Case 1: Both missing
        if orig_val is None and simp_val is None:
            notes.append(f"Campo {path} ausente en ambos documentos.")
            continue
        
        # Case 2: Only in simplified (not in original)
        if orig_val is None and simp_val is not None:
            missing_in_original.append(path)
            notes.append(f"Campo {path} no encontrado en el documento original, pero presente en simplificado: {str(simp_val)[:80]}")
            continue
        
        # Case 3: Only in original (missing in simplified) → PROBLEM if critical
        if orig_val is not None and simp_val is None:
            if rule.critical:
                missing_critical.append(path)
                logger.warning(f"Critical field missing in simplified: {path}")
            else:
                missing_in_simplified.append(path)
                notes.append(f"Campo no crítico {path} ausente en simplificado.")
            continue
        
        # Case 4: Both exist → Compare values
        if orig_val is not None and simp_val is not None:
            if _values_equivalent(orig_val, simp_val):
                # VALUES MATCH! ✅
                matched_count += 1
                matched_fields.append(FieldMatch(
                    field=path,
                    value=str(orig_val)[:100],  # Truncate for display
                    is_critical=rule.critical
                ))
                logger.debug(f"Field matched: {path}")
            else:
                # VALUES DIFFER ⚠️
                diff = FieldDiff(
                    field=path,
                    original=str(orig_val)[:200],
                    simplified=str(simp_val)[:200],
                    severity="critical_changed" if rule.critical else "noncritical_changed",
                )
                
                if rule.critical:
                    changed_critical.append(diff)
                    logger.warning(f"Critical field changed: {path}")
                    logger.debug(f"  Original: {orig_val}")
                    logger.debug(f"  Simplified: {simp_val}")
                else:
                    changed_noncritical.append(diff)
        
        # Add guidance hint if this field has issues
        if rule.guia_hint and (path in missing_critical or any(d.field == path for d in changed_critical)):
            notes.append(f"[Guía] {path}: {rule.guia_hint}")
    
    # Calculate match rate
    match_rate = matched_count / total_fields if total_fields > 0 else 0.0
    
    # LAX behavior: only fail if we clearly lost or changed a critical field
    ok = not missing_critical and not changed_critical
    
    # Logging
    logger.info(f"Data model check: {'PASSED' if ok else 'FAILED'}")
    logger.info(f"  Matched: {matched_count}/{total_fields} ({match_rate*100:.1f}%)")
    logger.info(f"  Missing critical: {len(missing_critical)}")
    logger.info(f"  Changed critical: {len(changed_critical)}")
    logger.info(f"  Changed non-critical: {len(changed_noncritical)}")
    
    return DataModelCheckResult(
        ok=ok,
        matched_fields=matched_fields,
        missing_critical=missing_critical,
        changed_critical=changed_critical,
        changed_noncritical=changed_noncritical,
        missing_in_original=missing_in_original,
        missing_in_simplified=missing_in_simplified,
        total_fields_checked=total_fields,
        match_rate=match_rate,
        notes=notes,
    )


def format_check_result_for_display(result: DataModelCheckResult) -> str:
    """
    Format DataModelCheckResult for human-readable display.
    
    Returns:
        Formatted string with check results including similarities and differences
    """
    lines = []
    
    # Header
    if result.ok:
        lines.append("✅ Validación de modelo de datos: APROBADA")
    else:
        lines.append("❌ Validación de modelo de datos: RECHAZADA")
    
    # Statistics
    lines.append(f"\n📊 Estadísticas:")
    lines.append(f"  - Tasa de coincidencia: {result.match_rate*100:.1f}%")
    lines.append(f"  - Campos coincidentes: {len(result.matched_fields)}/{result.total_fields_checked}")
    
    # Matched fields (brief)
    if result.matched_fields:
        critical_matches = [f for f in result.matched_fields if f.is_critical]
        lines.append(f"\n✅ Campos preservados correctamente: {len(result.matched_fields)}")
        if critical_matches:
            lines.append(f"  - Críticos: {len(critical_matches)}")
    
    # Critical issues
    if result.missing_critical:
        lines.append("\n🔴 Campos críticos ausentes:")
        for field in result.missing_critical:
            lines.append(f"  - {field}")
    
    if result.changed_critical:
        lines.append("\n⚠️ Campos críticos modificados:")
        for diff in result.changed_critical:
            lines.append(f"  - {diff.field}:")
            lines.append(f"    Original: {diff.original[:100]}")
            lines.append(f"    Simplificado: {diff.simplified[:100]}")
    
    # Other differences
    if result.changed_noncritical:
        lines.append(f"\nℹ️ Campos no críticos modificados: {len(result.changed_noncritical)}")
    
    if result.missing_in_original:
        lines.append(f"\n📝 Solo en simplificado: {len(result.missing_in_original)} campos")
    
    if result.missing_in_simplified:
        lines.append(f"\n📝 Solo en original: {len(result.missing_in_simplified)} campos")
    
    # Notes (brief)
    if result.notes:
        lines.append("\n📝 Notas:")
        for note in result.notes[:3]:  # Show first 3 notes
            lines.append(f"  - {note}")
        if len(result.notes) > 3:
            lines.append(f"  ... y {len(result.notes) - 3} notas más")
    
    return "\n".join(lines)


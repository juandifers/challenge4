# app/extraction.py
"""
Extractor for building DocumentoLegal objects from Spanish judicial texts.
Uses OpenAI to extract structured data without simplifying or rewriting content.
"""

import json
import logging
from typing import Optional
from .schema import DocumentoLegal
from .llm import chat_json

logger = logging.getLogger(__name__)


# Exception for extraction failures
class DocumentExtractionError(Exception):
    """Raised when document extraction fails after retries."""
    pass


# System prompt for extraction (clear instructions to NOT simplify)
EXTRACTION_SYSTEM_PROMPT = """Eres un experto en análisis de documentos judiciales españoles. 

Tu tarea es EXTRAER información estructurada de un texto judicial y llenar el modelo DocumentoLegal.

REGLAS CRÍTICAS:
1. NO simplifiques ni parafrasees el contenido. Extrae literalmente.
2. NO inventes datos. Si un campo no está en el texto, déjalo en null.
3. Extrae fechas en formato ISO (YYYY-MM-DD) cuando sea posible.
4. Para listas (nombres de procuradores, abogados, normas, jurisprudencia), extrae todos los elementos presentes.
5. Mantén la fidelidad absoluta al documento original.

ESQUEMA DocumentoLegal (JSON):
{
  "encabezado_institucional": {
    "roj": "string | null",
    "ecli": "string | null",
    "id_cendoj": "string | null",
    "organo_judicial": "string | null",
    "sede_seccion": "string | null",
    "fecha_resolucion": "YYYY-MM-DD | null",
    "numero_recurso": "string | null",
    "numero_resolucion": "string | null",
    "tipo_procedimiento": "string | null",
    "nombre_ponente_juez": "string | null",
    "tipo_resolucion": "string | null"
  },
  "identificacion_partes": {
    "nombre_demandante": "string | null",
    "nombre_demandado": "string | null",
    "nombre_procuradores": ["string"] | null,
    "nombre_abogados": ["string"] | null,
    "representacion_apoderamiento": "string | null"
  },
  "antecedentes_hecho": {
    "descripcion_proceso": "string | null",
    "relato_hechos_relevantes": "string | null",
    "mencion_pruebas_practicadas": "string | null",
    "cumplimiento_prescripciones_legales": "string | null"
  },
  "fundamentos_derecho": {
    "exposicion_juridica": "string | null",
    "normas_aplicables": ["string"] | null,
    "citas_jurisprudencia": ["string"] | null,
    "aplicacion_derecho_caso": "string | null",
    "razonamiento_logico": "string | null"
  },
  "decision_fallo": {
    "epigrafe": "string | null",
    "declaracion_expresa": "string | null",
    "consecuencias_juridicas": "string | null",
    "ejecucion_determinacion_posterior": "string | null"
  },
  "costas_procesales": {
    "pronunciamiento_costas": "string | null"
  },
  "recursos": {
    "es_firme": true | false | null,
    "plazo_recurso": "string | null",
    "organo_competente_recurso": "string | null"
  },
  "clausula_proteccion_datos": {
    "advertencia_tratamiento_datos": "string | null",
    "limitaciones_difusion": "string | null"
  }
}

Devuelve EXCLUSIVAMENTE un JSON válido siguiendo este esquema. No incluyas texto adicional."""


def extract_doc_model(text: str, provider: str = "openai") -> DocumentoLegal:
    """
    Extract a DocumentoLegal object from Spanish judicial text using LLM.
    
    Args:
        text: The judicial document text to extract from
        provider: LLM provider to use (default: "openai")
    
    Returns:
        DocumentoLegal object with extracted information
    
    Raises:
        DocumentExtractionError: If extraction fails after retries
    """
    if not text or not text.strip():
        logger.warning("Empty text provided for extraction, returning empty model")
        return DocumentoLegal()
    
    # Build user message with the text and schema reminder
    user_message = f"""Analiza el siguiente documento judicial español y extrae la información estructurada.

DOCUMENTO:
{text[:8000]}  
{"..." if len(text) > 8000 else ""}

INSTRUCCIONES:
- Extrae TODOS los campos que encuentres en el documento
- Busca especialmente: ROJ, ECLI, órgano judicial, fecha, partes, fallo, recursos
- Para nombres de personas: extrae el nombre completo
- Para fechas: usa formato YYYY-MM-DD
- Para listas (procuradores, abogados, normas): incluye todos los elementos
- Si un campo no aparece en el documento, usa null
- NO simplifiques ni parafrasees, extrae textualmente

Devuelve el JSON completo siguiendo el esquema DocumentoLegal."""

    try:
        # First attempt: extract using chat_json
        logger.info(f"Attempting extraction with {provider} (attempt 1/2)")
        result_dict = chat_json(
            system=EXTRACTION_SYSTEM_PROMPT,
            user=user_message,
            provider=provider
        )
        
        # Validate and parse into DocumentoLegal
        doc = DocumentoLegal(**result_dict)
        logger.info("Extraction successful on first attempt")
        return doc
        
    except Exception as e:
        logger.warning(f"First extraction attempt failed: {e}")
        
        # Second attempt: simpler prompt with schema
        try:
            logger.info(f"Attempting extraction with {provider} (attempt 2/2 - simplified prompt)")
            simpler_prompt = """Extrae del documento judicial español y devuelve JSON con esta estructura:
{
  "encabezado_institucional": {"roj": "...", "ecli": "...", "organo_judicial": "...", "fecha_resolucion": "YYYY-MM-DD", ...},
  "identificacion_partes": {"nombre_demandante": "...", "nombre_demandado": "...", ...},
  "decision_fallo": {"declaracion_expresa": "...", "consecuencias_juridicas": "...", ...},
  "recursos": {"plazo_recurso": "...", ...},
  ...
}
Extrae lo que encuentres. Campos no encontrados: null. JSON válido."""
            
            simpler_user = f"DOCUMENTO:\n{text[:6000]}\n{'...' if len(text) > 6000 else ''}\n\nExtrae y devuelve JSON:"
            
            result_dict = chat_json(
                system=simpler_prompt,
                user=simpler_user,
                provider=provider
            )
            
            doc = DocumentoLegal(**result_dict)
            logger.info("Extraction successful on second attempt")
            return doc
            
        except Exception as e2:
            # LAX fallback: return empty model and log warning (don't crash)
            logger.error(f"Extraction failed after 2 attempts: {e2}")
            logger.warning("Returning empty DocumentoLegal model (lax fallback)")
            return DocumentoLegal()


def extract_doc_model_strict(text: str, provider: str = "openai") -> DocumentoLegal:
    """
    Strict version that raises exception on failure instead of returning empty model.
    
    Args:
        text: The judicial document text to extract from
        provider: LLM provider to use (default: "openai")
    
    Returns:
        DocumentoLegal object with extracted information
    
    Raises:
        DocumentExtractionError: If extraction fails after retries
    """
    if not text or not text.strip():
        raise DocumentExtractionError("Empty text provided for extraction")
    
    # Build user message
    user_message = f"""Analiza el siguiente documento judicial español y extrae la información estructurada.

DOCUMENTO:
{text[:8000]}  
{"..." if len(text) > 8000 else ""}

INSTRUCCIONES:
- Extrae TODOS los campos que encuentres en el documento
- Busca especialmente: ROJ, ECLI, órgano judicial, fecha, partes, fallo, recursos
- Para nombres de personas: extrae el nombre completo
- Para fechas: usa formato YYYY-MM-DD
- Para listas (procuradores, abogados, normas): incluye todos los elementos
- Si un campo no aparece en el documento, usa null
- NO simplifiques ni parafrasees, extrae textualmente

Devuelve el JSON completo siguiendo el esquema DocumentoLegal."""

    try:
        # First attempt
        result_dict = chat_json(
            system=EXTRACTION_SYSTEM_PROMPT,
            user=user_message,
            provider=provider
        )
        
        doc = DocumentoLegal(**result_dict)
        return doc
        
    except Exception as e:
        # Second attempt with simpler prompt
        try:
            simpler_prompt = """Extrae del documento judicial español y devuelve JSON con esta estructura:
{
  "encabezado_institucional": {"roj": "...", "ecli": "...", "organo_judicial": "...", "fecha_resolucion": "YYYY-MM-DD", ...},
  "identificacion_partes": {"nombre_demandante": "...", "nombre_demandado": "...", ...},
  "decision_fallo": {"declaracion_expresa": "...", "consecuencias_juridicas": "...", ...},
  "recursos": {"plazo_recurso": "...", ...},
  ...
}
Extrae lo que encuentres. Campos no encontrados: null. JSON válido."""
            
            simpler_user = f"DOCUMENTO:\n{text[:6000]}\n{'...' if len(text) > 6000 else ''}\n\nExtrae y devuelve JSON:"
            
            result_dict = chat_json(
                system=simpler_prompt,
                user=simpler_user,
                provider=provider
            )
            
            doc = DocumentoLegal(**result_dict)
            return doc
            
        except Exception as e2:
            # Raise exception in strict mode
            raise DocumentExtractionError(
                f"Failed to extract DocumentoLegal after 2 attempts: {str(e2)}"
            ) from e2


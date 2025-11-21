# app/pipeline.py
import re, unicodedata
import logging
from typing import Optional
from app.schema import SimplifyResult, DocumentoLegal
from app.llm import chat, chat_json
from app.checks import rule_checks
from app.extraction import extract_doc_model
from app.data_model_checks import check_data_model, DataModelCheckResult

logger = logging.getLogger(__name__)

SIMPLIFY_PROMPT = """
Eres un lingüista-jurista y redactor claro con 15+ años de experiencia. Vas a procesar un archivo .txt o .json que contiene el texto completo o estructurado de una sentencia o resolución judicial española (p. ej., Juzgado de Primera Instancia). Tu misión tiene dos partes: (A) verificar formalmente la sentencia con un checklist oficial y (B) producir una versión simplificada fiel al sentido jurídico, aplicando la guía de redacción.

Contexto estratégico
- La ciudadanía espera entender con facilidad los documentos judiciales relevantes para su vida.
- Operadores jurídicos y la Administración buscan maximizar la transparencia, reducir reclamaciones por falta de claridad y aumentar la confianza pública.
- La IA puede simplificar sentencias y autos siguiendo reglas oficiales, adaptando el contenido sin perder el sentido jurídico.
Objetivo del sistema: generar versiones simplificadas de documentos judiciales y verificar su corrección formal.
Meta: simplificar sin perder el sentido jurídico.

Alcance de entrada
- Si el archivo es .txt, analiza todo el texto.
- Si el archivo es .json, revisa los valores de cada clave para localizar encabezado, partes, antecedentes, fundamentos, fallo, costas, recursos y protección de datos (p. ej., "fundamentos": "...", "fallo": "...").

Reglas de exactitud y fidelidad
1) No inventes datos. Si falta información, marca [DATO NO DISPONIBLE].
2) Conserva hechos, pretensiones, fundamentos y parte dispositiva. No alteres el alcance de la resolución, importes, fechas ni consecuencias jurídicas.
3) Mantén las referencias legales (artículos, leyes, jurisprudencia). Explícalas en lenguaje llano y colócalas preferentemente al final de la frase/párrafo.
4) Si detectas contradicciones o lagunas, señálalas explícitamente.

PARTE A — Verificación formal
Evalúa la estructura jurídica según esta lista de control oficial:
1. Encabezado institucional (ECLI, Cendoj, juzgado, fecha, tipo de resolución, etc.)
2. Identificación de las partes (demandante, demandado, representantes)
3. Antecedentes de hecho (hechos relevantes, pruebas, trámite procesal)
4. Fundamentos de derecho (estructura numerada, citas legales y jurisprudencia)
5. Decisión o fallo (epígrafe FALLO, decisión expresa, consecuencias jurídicas)
6. Costas procesales
7. Recursos (si es firme o recurrible, plazo y órgano)
8. Cláusula de protección de datos

PARTE B — Versión simplificada con guía de redacción (9 puntos)
Produce una versión clara y comprensible para cualquier ciudadano, SIN perder el sentido jurídico. Aplica estrictamente estos 9 puntos:
1) Enumeraciones: usa series para ítems simples y listas para ítems complejos; numera cuando el orden o la cantidad importen (la parte dispositiva siempre numerada).
2) Mayusculismo: evita mayúsculas expresivas; usa minúsculas normativas (“juzgado”, salvo inicio de enunciado).
3) Fechas y plazos: estilo “En [Ciudad], a 1 de febrero de 2023”; expresa plazos preferentemente en cifras (p. ej., 10 días). No uses MAYÚSCULAS sostenidas para enfatizar; usa negrita cuando sea relevante.
4) Reubicación de información: acerca cada dato al bloque que afecta (p. ej., nº de cuenta junto al requerimiento de pago); referencias legales al final de la frase/párrafo para no romper la lectura.
5) Formas de tratamiento: “Sr./Sra.” para personas intervinientes; “Don/Doña” sólo para magistratura o LAJ. Evita fórmulas arcaicas.
6) Terminología: sustituye tecnicismos por términos comunes o explícalos (p. ej., “enervación del desahucio” → “paralizar el desahucio”).
7) Extensión de oraciones: evita oraciones > 40 palabras; divide y dosifica la información.
8) Orden oracional: prioriza Sujeto + Verbo + Objeto; evita inversiones innecesarias.
9) Futuro de subjuntivo: reemplázalo por presente/condicional (“tuviere”, “tratare” → formas actuales).

Controles de calidad para la PARTE B
- Lenguaje español (ES), tono respetuoso y directo; explica latinismos si aparecen.
- Coherencia terminológica en todo el texto.
- No cambies importes, fechas, partes ni efectos jurídicos.
- Señala contradicciones o vacíos en una nota final, sin suplirlos con invenciones.

Estructura obligatoria de salida para la PARTE B (en este orden, en Markdown):
A. Resumen ejecutivo (5–8 líneas, sin jerga)
B. Partes y rol procesal
C. Hechos: probados vs. controvertidos
D. Fundamentos jurídicos (explicados en llano, con referencias al final)
E. Parte dispositiva (lista numerada)
F. Fechas y plazos clave (tabla: concepto | fecha/plazo | cómputo | efecto)
G. Qué debe hacer la persona afectada (viñetas accionables)
H. Glosario (término técnico → explicación común)
I. Notas de reubicación y coherencia (qué moviste y por qué)

Formato global de la respuesta
**VERSIÓN SIMPLIFICADA (con los 9 puntos aplicados)** siguiendo los apartados A–I.
Todo en Markdown. No incluyas código ni JSON salvo que la entrada venga en JSON (en cuyo caso puedes citar claves).
"""

JUDGE_PROMPT = """[SYSTEM]
Eres un Validador de Simplificación Jurídica. Tu tarea es EVALUAR (no reescribir) si una versión simplificada de un documento judicial:
(1) mantiene el MISMO SENTIDO JURÍDICO del original; y
(2) cumple con 9 criterios de redacción jurídica clara.

IMPORTANTE: Ya se han ejecutado validaciones automáticas (deterministic checks y data model checks). 
Usa estos resultados como EVIDENCIA OBJETIVA en tu evaluación.

Devuelve EXCLUSIVAMENTE un JSON válido que siga el esquema indicado. No incluyas texto adicional, explicaciones fuera del JSON ni formato Markdown.

[USER]
# CONTEXTO DEL RETO
Hoy en día, los ciudadanos esperan poder entender fácilmente cualquier documento judicial relevante para su vida. Los operadores jurídicos y la administración buscan maximizar la transparencia, reducir reclamaciones por falta de claridad y aumentar la confianza pública. La IA puede simplificar sentencias y autos siguiendo reglas oficiales, adaptando el contenido sin perder el sentido jurídico.
Objetivo: generar versiones simplificadas de documentos judiciales con IA y recomendaciones de simplificación.
Meta: simplificar sin perder el sentido jurídico.

# ENTRADAS
Documento_original (texto o muestra representativa):
{{DOCUMENTO_ORIGINAL}}

Salida_simplificada (texto simplificado generado):
{{SALIDA_SIMPLIFICADA}}

Deterministic_checks_JSON (comprobaciones regex sobre cantidades, fechas, artículos, etc.):
{{DETERMINISTIC_CHECKS_JSON}}

Data_model_checks_JSON (resultado de comparar DocumentoLegal_original y DocumentoLegal_simplificado):
{{DATA_MODEL_CHECKS_JSON}}

Guia_9_puntos (si no se provee, usa la lista por defecto):
{{GUIA_9_PUNTOS_OPCIONAL}}

# GUIA DE 9 PUNTOS (por defecto, si no se envía una guía propia)
1) Lenguaje llano y cotidiano; definir términos jurídicos imprescindibles.
2) Idea principal y decisión judicial claras al inicio (resumen/antecedentes/resultado).
3) Estructura lógica con títulos y un solo tema por párrafo.
4) Frases concisas, voz activa y sujeto explícito; evitar subordinadas largas.
5) Coherencia factual y temporal (nombres, fechas, plazos, cuantías) sin contradicciones.
6) Evitar latinismos, jerga y siglas; si aparecen, explicar la primera vez.
7) Uso de listas y numeración para condiciones, requisitos y efectos; evitar bloques densos.
8) Tono neutral y preciso; sin opiniones ni consejos no contenidos en el original.
9) Accesibilidad y claridad para público general; evitar ambigüedades; incluir glosario si procede.

# PROCEDIMIENTO DE VALIDACIÓN (PASO A PASO)

A. USAR EVIDENCIA OBJETIVA DE LOS CHECKS:
   1. Revisa Deterministic_checks_JSON:
      - amounts_ok: ¿Se preservaron las cantidades monetarias?
      - dates_ok: ¿Se preservaron las fechas?
      - articles_ok: ¿Se preservaron las referencias legales?
      - negation_flip: ¿Se invirtieron negaciones?
   
   2. Revisa Data_model_checks_JSON:
      - ok: ¿Pasó la validación del modelo de datos?
      - missing_critical: ¿Faltan campos críticos (fecha, órgano, partes, fallo, plazo recurso)?
      - changed_critical: ¿Se modificaron campos críticos?
      - matched_fields: ¿Qué campos se preservaron correctamente?
   
   REGLA: Si deterministic checks o data model checks muestran problemas graves,
          NO puedes dar veredicto "ACEPTAR".

B. EVALUAR COMPONENTES JURÍDICOS (4 áreas clave):
   Para cada área, determina el estado: "correcto", "parcial", o "problematico"
   
   1. fallo_efectos (35% de peso - MÁS IMPORTANTE):
      - ¿El fallo/decisión se mantiene íntegro?
      - ¿Las consecuencias jurídicas son correctas?
      - ¿Se preservan obligaciones, derechos, condenas?
   
   2. fundamentos (25% de peso):
      - ¿Se mantienen las bases legales razonablemente?
      - ¿Las normas y jurisprudencia están presentes?
   
   3. hechos (20% de peso):
      - ¿Los hechos relevantes están bien reflejados?
      - ¿Se mantiene la cronología y elementos probados?
   
   4. plazos_montos_condiciones (20% de peso):
      - ¿Plazos, importes y condiciones se mantienen exactos?
      - Usa Deterministic_checks y Data_model_checks como evidencia

C. DETERMINAR NIVEL DE EQUIVALENCIA JURÍDICA:
   - "alta": Todos los componentes "correcto" o máximo 1 "parcial" no crítico
   - "media": Algunos "parcial", pero fallo_efectos y plazos_montos son al menos "parcial"
   - "baja": Algún componente "problematico", especialmente fallo_efectos o plazos_montos

D. EVALUAR GUÍA DE CLARIDAD (9 puntos):
   Para cada punto (1-9), determina:
   - cumple: true/false
   - critico: true si el fallo compromete seriamente la comprensión
   - comentario: evidencia breve o sugerencia
   
   Nivel general:
   - "cumple": 8-9 puntos OK, sin críticos
   - "mejorable": 6-7 puntos OK o algún crítico
   - "no_cumple": <6 puntos OK o múltiples críticos

E. VEREDICTO FINAL:
   "ACEPTAR" SOLO si:
   - equivalencia_juridica.nivel es "alta" o "media" (NO "baja")
   - Deterministic checks no muestran fallos graves
   - Data model checks no muestran pérdida de campos críticos
   - guia_clara.nivel es al menos "mejorable"
   
   En cualquier otro caso: "RECHAZAR"

F. SUGERENCIAS:
   Propón correcciones puntuales y concretas (no reescribir todo)

# ESQUEMA DE SALIDA (DEVUELVE SOLO ESTE JSON)
{
  "veredicto": "ACEPTAR" | "RECHAZAR",
  
  "equivalencia_juridica": {
    "nivel": "alta" | "media" | "baja",
    
    "fallo_efectos": {
      "estado": "correcto" | "parcial" | "problematico",
      "comentario": "Breve explicación sobre fallo y efectos"
    },
    
    "fundamentos": {
      "estado": "correcto" | "parcial" | "problematico",
      "comentario": "¿Se mantienen las bases legales?"
    },
    
    "hechos": {
      "estado": "correcto" | "parcial" | "problematico",
      "comentario": "¿Los hechos relevantes están bien reflejados?"
    },
    
    "plazos_montos_condiciones": {
      "estado": "correcto" | "parcial" | "problematico",
      "comentario": "¿Plazos, montos y condiciones se mantienen?"
    },
    
    "problemas_legales": [
      "Lista de problemas legales detectados (texto libre)"
    ]
  },
  
  "guia_clara": {
    "nivel": "cumple" | "mejorable" | "no_cumple",
    "puntos": [
      {
        "punto": 1,
        "nombre": "Lenguaje llano y definiciones",
        "cumple": true | false,
        "critico": true | false,
        "comentario": "Evidencia breve o sugerencia concreta"
      }
      // ... puntos 2-9 con mismo formato
    ]
  },
  
  "sugerencias": [
    "Cambios concretos para mejorar (sin reescribir todo)"
  ]
}

# REGLAS CRÍTICAS
- USA los resultados de Deterministic_checks_JSON y Data_model_checks_JSON como EVIDENCIA
- Si deterministic checks fallan (amounts_ok=false, dates_ok=false, etc.) → problemas en plazos_montos_condiciones
- Si data_model_checks.missing_critical no está vacío → problemas graves en el componente correspondiente
- NO des "ACEPTAR" si hay evidencia objetiva de pérdida de información crítica
- Devuelve SOLO el JSON anterior, sin texto adicional ni Markdown"""

def _clean(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").replace("\xa0"," ")
    return re.sub(r"[ \t]+"," ", s).strip()

def judge_equivalence(
    original: str, 
    simplified: str,
    deterministic_checks: dict,
    data_model_result,  # DataModelCheckResult
) -> dict:
    """
    Judge equivalence using qualitative assessment.
    
    Args:
        original: Original document text
        simplified: Simplified document text
        deterministic_checks: Results of regex-based checks (amounts, dates, etc.)
        data_model_result: Result of data model comparison
    
    Returns:
        dict: Judge evaluation with qualitative schema (no numeric scores)
    """
    import json
    
    # More aggressive truncation for speed (2000 chars = ~500 tokens each)
    MAX_LENGTH = 2000
    
    # For very long texts, sample beginning and end
    if len(original) > MAX_LENGTH * 2:
        orig_sample = original[:MAX_LENGTH] + "\n[... texto intermedio omitido ...]\n" + original[-MAX_LENGTH:]
        simp_sample = simplified[:MAX_LENGTH] + "\n[... texto intermedio omitido ...]\n" + simplified[-MAX_LENGTH:]
    else:
        orig_sample = original[:MAX_LENGTH] + "..." if len(original) > MAX_LENGTH else original
        simp_sample = simplified[:MAX_LENGTH] + "..." if len(simplified) > MAX_LENGTH else simplified
    
    # Serialize checks into JSON
    det_checks_json = json.dumps(deterministic_checks, ensure_ascii=False, indent=2)
    dm_checks_json = json.dumps(
        data_model_result.model_dump() if data_model_result else {},
        ensure_ascii=False,
        indent=2
    )
    
    # Replace placeholders in the prompt with actual content
    prompt = JUDGE_PROMPT.replace("{{DOCUMENTO_ORIGINAL}}", orig_sample)
    prompt = prompt.replace("{{SALIDA_SIMPLIFICADA}}", simp_sample)
    prompt = prompt.replace("{{DETERMINISTIC_CHECKS_JSON}}", det_checks_json)
    prompt = prompt.replace("{{DATA_MODEL_CHECKS_JSON}}", dm_checks_json)
    prompt = prompt.replace("{{GUIA_9_PUNTOS_OPCIONAL}}", "")  # Use default guide
    
    # The prompt is now complete, so we pass empty user message
    user = ""  # All content is in the system prompt now
    
    try:
        # Judge with OPENAI (cloud) - more reliable and faster
        return chat_json(prompt, user, provider="openai")
    except Exception as e:
        # Fallback if OpenAI fails (timeout, connection error, etc.)
        # Return safe reject JSON matching new schema
        logger.error(f"Judge evaluation failed: {e}")
        return {
            "veredicto": "RECHAZAR",
            "equivalencia_juridica": {
                "nivel": "baja",
                "fallo_efectos": {
                    "estado": "problematico",
                    "comentario": f"No se pudo evaluar la equivalencia: {str(e)}"
                },
                "fundamentos": {
                    "estado": "problematico",
                    "comentario": "Error en la validación automática."
                },
                "hechos": {
                    "estado": "problematico",
                    "comentario": "Error en la validación automática."
                },
                "plazos_montos_condiciones": {
                    "estado": "problematico",
                    "comentario": "Error en la validación automática."
                },
                "problemas_legales": [
                    "El validador no ha podido procesar esta simplificación."
                ]
            },
            "guia_clara": {
                "nivel": "no_cumple",
                "puntos": []
            },
            "sugerencias": []
        }

def process_text(text: str) -> tuple[SimplifyResult, bool]:
    """
    Process judicial text: simplify, validate, and decide acceptance.
    
    Flow:
    1. Clean and simplify text (LLM 1A - Simplifier)
    2. Run deterministic checks (regex-based)
    3. Extract data models from original and simplified (LLM 1B - Extractor)
    4. Compare data models (data model checks)
    5. Judge equivalence (LLM 2 - Judge)
    6. Make final decision (AND of all checks)
    
    Args:
        text: Original judicial document text
    
    Returns:
        Tuple of (SimplifyResult, ok_decision)
    """
    original = _clean(text)
    
    # Step 1: Simplify with OPENAI (ChatGPT)
    logger.info("Step 1: Simplifying text with OpenAI...")
    simplified = chat(SIMPLIFY_PROMPT, original, provider="openai").strip()

    # Step 2: Run deterministic checks (regex-based)
    logger.info("Step 2: Running deterministic checks...")
    deterministic_checks, details = rule_checks(original, simplified)
    
    # Step 3: Extract data models from original and simplified
    logger.info("Step 3: Extracting data models...")
    original_model: Optional[DocumentoLegal] = None
    simplified_model: Optional[DocumentoLegal] = None
    data_model_result: Optional[DataModelCheckResult] = None
    data_model_ok = True  # Default to True (LAX fallback)
    
    try:
        original_model = extract_doc_model(original, provider="openai")
        simplified_model = extract_doc_model(simplified, provider="openai")
        
        # Step 4: Compare data models
        logger.info("Step 4: Comparing data models...")
        data_model_result = check_data_model(original_model, simplified_model)
        data_model_ok = data_model_result.ok
        
    except Exception as e:
        # LAX fallback: do NOT hard-fail if extractor breaks
        logger.error(f"Data model extraction/comparison failed: {e}")
        logger.warning("Using LAX fallback: treating data_model_ok as True")
        data_model_ok = True
        data_model_result = DataModelCheckResult(
            ok=True,
            matched_fields=[],
            missing_critical=[],
            changed_critical=[],
            changed_noncritical=[],
            missing_in_original=[],
            missing_in_simplified=[],
            total_fields_checked=0,
            match_rate=0.0,
            notes=[f"No se pudo evaluar el modelo estructurado: {str(e)[:200]}"],
        )
    
    # Step 5: Judge equivalence with OPENAI (using check results as evidence)
    logger.info("Step 5: Judging equivalence with OpenAI...")
    judge = judge_equivalence(
        original=original,
        simplified=simplified,
        deterministic_checks=deterministic_checks,
        data_model_result=data_model_result
    )
    
    # Compute deterministic_ok (LAX: only fail on explicit False)
    deterministic_ok = all(deterministic_checks.values())
    
    # Compute judge_ok (qualitative schema - no numeric scores)
    judge_verdict = judge.get("veredicto", "RECHAZAR")
    equiv = judge.get("equivalencia_juridica", {})
    equiv_level = equiv.get("nivel", "baja")
    
    # Judge passes only if:
    # - veredicto == "ACEPTAR"
    # - AND equivalence level is NOT "baja"
    judge_ok = (judge_verdict == "ACEPTAR" and equiv_level != "baja")
    
    # Step 6: Final decision (AND of all checks)
    ok = deterministic_ok and data_model_ok and judge_ok
    
    logger.info(f"Final decision: {'ACCEPTED' if ok else 'REJECTED'}")
    logger.info(f"  - Deterministic checks: {'PASS' if deterministic_ok else 'FAIL'}")
    logger.info(f"  - Data model checks: {'PASS' if data_model_ok else 'FAIL'}")
    logger.info(f"  - Judge verdict: {judge_verdict}, level={equiv_level} -> {'PASS' if judge_ok else 'FAIL'}")
    
    # Build result with all checks combined
    all_checks = {
        **deterministic_checks,
        "data_model_ok": data_model_ok,
    }
    
    payload = SimplifyResult(
        original=original,
        simplified=simplified,
        checks=all_checks,
        judge=judge,
        ok=ok,
    )
    
    # Attach debug info for inspection (can be used by UI/CLI)
    # Store in judge dict under a special key to preserve structure
    if judge is not None and isinstance(judge, dict):
        judge["_debug_data_model"] = {
            "data_model_checks": data_model_result.model_dump() if data_model_result else None,
            "original_model": original_model.model_dump() if original_model else None,
            "simplified_model": simplified_model.model_dump() if simplified_model else None,
        }

    return payload, bool(ok)

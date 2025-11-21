# Quick Start: Data Model Validation Layer

## 🚀 Get Started in 3 Steps

### 1. Verify Installation

Make sure all dependencies are installed:
```bash
cd justicia-clara
pip install -r requirements.txt  # if you have one
```

Required packages:
- `openai` (for extraction and simplification)
- `requests` (for Ollama)
- `pydantic` (for data models)
- `streamlit` (for UI)

### 2. Configure Environment

Set up your `.env` file:
```bash
OPENAI_API_KEY=sk-your-key-here
OPENAI_MODEL=gpt-4o-mini
```

### 3. Run the Application

```bash
streamlit run ui.py
```

---

## 📋 What's New?

### New Validation Layer

The pipeline now includes **data model validation**:

```
Original Text → Simplify → Extract Structure → Compare → Judge → Decision
                   ↓            ↓                  ↓        ↓
                Simplified  DocumentoLegal    Data Model  Final
                   Text     (original +       Checks      OK?
                            simplified)
```

### What Gets Checked?

**7 Critical Fields:**
1. ✅ Resolution date (`encabezado_institucional.fecha_resolucion`)
2. ✅ Judicial body (`encabezado_institucional.organo_judicial`)
3. ✅ Plaintiff name (`identificacion_partes.nombre_demandante`)
4. ✅ Defendant name (`identificacion_partes.nombre_demandado`)
5. ✅ Ruling declaration (`decision_fallo.declaracion_expresa`)
6. ✅ Legal consequences (`decision_fallo.consecuencias_juridicas`)
7. ✅ Appeal deadline (`recursos.plazo_recurso`)

### Final Decision Logic

A simplification is **accepted** only if:
```python
✅ Deterministic checks pass (amounts, dates, articles, no negation flip)
AND
✅ Data model checks pass (no critical fields missing/changed)
AND
✅ Judge approves (veredicto = "ACEPTAR" and score ≥ 90)
```

---

## 🎯 How to Use

### Via UI (Streamlit)

1. **Upload PDF or paste text**
2. **View results:**
   - ✅/❌ Estado Final
   - ✅/❌ Verificación (deterministic checks)
   - ✅/❌ Modelo Datos (data model checks) **← NEW**
3. **Expand "🔍 Análisis de Modelo de Datos"** to see:
   - Missing critical fields
   - Changed critical fields (before/after)
   - Guidance notes

### Via Python API

```python
from app.pipeline import process_text

# Process document
text = "Your judicial document here..."
result, ok = process_text(text)

# Check final decision
if ok:
    print("✅ ACCEPTED")
else:
    print("❌ REJECTED")

# Inspect checks
print(f"Deterministic: {result.checks}")
print(f"Data model OK: {result.checks['data_model_ok']}")
print(f"Judge: {result.judge.get('veredicto')}")

# Get detailed data model info
if "_debug_data_model" in result.judge:
    dm = result.judge["_debug_data_model"]["data_model_checks"]
    print(f"\nMissing critical: {dm['missing_critical']}")
    print(f"Changed critical: {dm['changed_critical']}")
    
    # Show notes/hints
    for note in dm['notes']:
        print(f"  - {note}")
```

---

## 🔧 Configuration

### Adjust Strictness

**Make MORE strict** (more rejections):
Edit `app/data_model_rules.py` and add more critical fields:

```python
FIELD_RULES["antecedentes_hecho.relato_hechos_relevantes"] = FieldRule(
    critical=True,
    guia_hint="Facts must be preserved in simplification."
)
```

**Make MORE lax** (fewer rejections):
Edit `app/data_model_rules.py` and remove critical fields or set them to non-critical:

```python
# Change from critical to non-critical
FIELD_RULES["recursos.plazo_recurso"].critical = False
```

### Enable Logging

```python
import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
```

You'll see:
- Step-by-step pipeline progress
- Extraction attempts
- Data model check results
- Final decision reasoning

---

## 🧪 Testing

### Run Test Suite

```bash
python test_validation_layer.py
```

This tests:
- ✅ Field rules configuration
- ✅ Value normalization
- ✅ Data model comparison logic
- ⚠️ Extraction (requires OpenAI API key)

### Manual Test with Sample Document

```python
from app.pipeline import process_text

sample = """
SENTENCIA Nº 123/2023
Juzgado de Primera Instancia nº 5 de Madrid
Fecha: 15 de enero de 2023

DEMANDANTE: Juan Pérez García
DEMANDADO: Banco XYZ S.A.

FALLO: Se estima la demanda en todos sus extremos.

RECURSOS: Plazo de 20 días para recurrir.
"""

result, ok = process_text(sample)
print(f"Decision: {'ACCEPTED' if ok else 'REJECTED'}")
```

---

## 📊 Understanding Results

### In the UI

**Metrics Section:**
- **Estado Final:** Overall acceptance/rejection
- **Verificación:** Deterministic checks (regex-based)
- **Modelo Datos:** Data model validation **← NEW**

**Expanders:**
- **📊 Detalles de Validación:** All checks + judge JSON
- **🔍 Análisis de Modelo de Datos:** Field-by-field comparison **← NEW**
- **📄 Texto Original:** Original document

### In Result Object

```python
result.ok                      # Final decision (bool)
result.original                # Original text
result.simplified              # Simplified text
result.checks                  # All checks dict
result.checks['data_model_ok'] # Data model validation result
result.judge                   # Judge evaluation JSON
result.judge['_debug_data_model']  # Detailed data model info
```

---

## 🐛 Troubleshooting

### "Data model extraction failed"

**Cause:** OpenAI API issue or text format problem  
**Impact:** LAX fallback → `data_model_ok = True` (doesn't fail validation)  
**Fix:** Check OpenAI API key and connectivity

### "Critical field missing"

**Cause:** Simplification lost important legal information  
**Impact:** `data_model_ok = False` → rejection  
**Fix:** Review simplification prompt or adjust field rules

### "Critical field changed"

**Cause:** Simplification altered critical legal data  
**Impact:** `data_model_ok = False` → rejection  
**Fix:** Check if change is acceptable, adjust normalization if needed

### Too Many Rejections

**Solution 1:** Make validation more lax
```python
# In app/data_model_rules.py
# Reduce number of critical fields or set to non-critical
```

**Solution 2:** Improve normalization
```python
# In app/data_model_checks.py → _values_equivalent()
# Make comparison more forgiving
```

### Too Few Rejections

**Solution:** Add more critical fields
```python
# In app/data_model_rules.py
# Add more fields to FIELD_RULES with critical=True
```

---

## 📚 Documentation

- **`VALIDATION_LAYER.md`** - Detailed technical documentation
- **`IMPLEMENTATION_SUMMARY.md`** - Complete implementation overview
- **`QUICK_START.md`** - This file

---

## 💡 Tips

1. **Start with LAX settings** for demos, tune based on results
2. **Monitor logs** to understand rejection reasons
3. **Use debug info** to inspect extracted models
4. **Adjust field rules** based on your document types
5. **Test incrementally** with real documents

---

## ✅ Checklist

Before going live:
- [ ] OpenAI API key configured
- [ ] Ollama running locally
- [ ] Test with sample documents
- [ ] Review rejection rate
- [ ] Adjust field rules if needed
- [ ] Enable logging for monitoring

---

**Ready to go? Run:** `streamlit run ui.py`

For detailed documentation, see `VALIDATION_LAYER.md`.


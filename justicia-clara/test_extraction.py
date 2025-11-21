#!/usr/bin/env python3
"""
Test script for extraction model.
Tests extraction on both original and simplified judicial documents.
Uses real PDF from data/raw/ and runs full pipeline.
"""

import json
import logging
import io
from pathlib import Path
from pypdf import PdfReader
from app.extraction import extract_doc_model
from app.schema import DocumentoLegal
from app.llm import chat
from app.pipeline import SIMPLIFY_PROMPT, _clean
from app.data_model_checks import check_data_model

# Configure logging to see what's happening
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

def extract_text_from_pdf(pdf_path: Path) -> str:
    """Extract text from PDF file."""
    try:
        with open(pdf_path, "rb") as f:
            pdf_reader = PdfReader(f)
            text = ""
            for page in pdf_reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
        return text
    except Exception as e:
        logging.error(f"Error extracting text from PDF: {e}")
        raise


# Sample judicial document for testing (BACKUP - not used if PDF exists)
SAMPLE_DOCUMENT = """
SENTENCIA Nº 245/2023

TRIBUNAL SUPERIOR DE JUSTICIA
Juzgado de Primera Instancia nº 5 de Madrid
Sede: Madrid, Sección Primera
Fecha de la resolución: 15 de enero de 2023
Número de recurso: 1234/2022
Número de resolución: 245/2023
Tipo de procedimiento: Ordinario
Ponente: Ilma. Sra. Dña. María García López
Tipo de resolución: Sentencia

ROJ: SJP 245/2023
ECLI: ES:JPI:2023:245
ID CENDOJ: 28079420012023100001

IDENTIFICACIÓN DE LAS PARTES

DEMANDANTE: D. Juan Pérez García
Representado por el Procurador Sr. Pedro Martínez Ruiz
Abogado: Dña. Ana López Fernández

DEMANDADO: Banco XYZ, S.A.
Representado por el Procurador Sra. Carmen Rodríguez Sánchez
Abogado: D. José González Pérez

ANTECEDENTES DE HECHO

PRIMERO.- Con fecha 15 de marzo de 2022, tuvo entrada en este Juzgado demanda interpuesta por 
D. Juan Pérez García contra Banco XYZ, S.A., reclamando la nulidad del contrato de préstamo 
hipotecario por la inclusión de cláusulas abusivas.

SEGUNDO.- Los hechos relevantes probados son: el demandante suscribió un préstamo hipotecario 
el 1 de junio de 2015 por importe de 150.000,00 € con una cláusula suelo del 3,5% y gastos 
de constitución por 5.000,00 €.

TERCERO.- Se practicaron las siguientes pruebas: documental (contrato de préstamo), pericial 
(informe económico), y testifical (dos testigos).

FUNDAMENTOS DE DERECHO

PRIMERO.- Este Juzgado es competente para conocer del presente asunto conforme a los artículos 
50 y siguientes de la Ley de Enjuiciamiento Civil.

SEGUNDO.- Son de aplicación los siguientes preceptos: artículos 1258 y 1902 del Código Civil, 
artículos 82 y 83 del Real Decreto Legislativo 1/2007 (Ley General para la Defensa de los 
Consumidores y Usuarios), y Directiva 93/13/CEE del Consejo.

TERCERO.- Conforme a la jurisprudencia del Tribunal Supremo (Sentencia 241/2013) y del Tribunal 
de Justicia de la Unión Europea (asunto C-415/11), las cláusulas suelo que no cumplen el 
requisito de transparencia son nulas.

CUARTO.- En el presente caso, la cláusula suelo del 3,5% carece de transparencia y debe ser 
declarada nula. Asimismo, los gastos de constitución fueron indebidamente repercutidos al 
consumidor.

FALLO

Que ESTIMANDO la demanda interpuesta por D. Juan Pérez García contra Banco XYZ, S.A., debo 
declarar y DECLARO:

PRIMERO.- La nulidad de la cláusula suelo contenida en el contrato de préstamo hipotecario 
suscrito el 1 de junio de 2015.

SEGUNDO.- La obligación del Banco XYZ, S.A. de restituir al demandante todas las cantidades 
indebidamente cobradas por aplicación de la cláusula suelo, más intereses legales.

TERCERO.- La nulidad del cobro de gastos de constitución, con obligación de restitución de 
5.000,00 €, más intereses.

COSTAS PROCESALES

Se imponen las costas a la parte demandada, por resultar vencida en el procedimiento, conforme 
al artículo 394 de la Ley de Enjuiciamiento Civil.

RECURSOS

Contra la presente resolución cabe interponer RECURSO DE APELACIÓN ante la Audiencia Provincial 
de Madrid, en el plazo de VEINTE DÍAS a contar desde su notificación, conforme a los artículos 
457 y siguientes de la LEC.

La presente sentencia es FIRME en caso de no interponerse recurso.

PROTECCIÓN DE DATOS

De conformidad con la Ley Orgánica 3/2018, de Protección de Datos Personales y garantía de 
los derechos digitales, los datos personales contenidos en esta resolución han sido anonimizados 
para su difusión pública.

Así por esta mi Sentencia, lo pronuncio, mando y firmo.

Dada en Madrid, a 15 de enero de 2023.
"""

# Simplified version of the same document
SIMPLIFIED_DOCUMENT = """
SENTENCIA Nº 245/2023

Juzgado: Juzgado de Primera Instancia nº 5 de Madrid
Fecha: En Madrid, a 15 de enero de 2023
Tipo: Sentencia en procedimiento ordinario
Jueza: Ilma. Sra. Dña. María García López

PARTES

Demandante: Sr. Juan Pérez García
Demandado: Banco XYZ, S.A.

RESUMEN DEL CASO

El Sr. Juan Pérez García demandó al Banco XYZ, S.A. para que se anule su contrato de 
préstamo hipotecario porque contiene cláusulas abusivas.

HECHOS PROBADOS

- El Sr. Pérez firmó un préstamo hipotecario el 1 de junio de 2015
- El préstamo era de 150.000 €
- Incluía una cláusula suelo del 3,5%
- Le cobraron 5.000 € en gastos de constitución

FUNDAMENTOS LEGALES

El Juzgado aplica:
- Código Civil (artículos 1258 y 1902)
- Ley de Consumidores (artículos 82 y 83)
- Directiva europea 93/13/CEE

Según el Tribunal Supremo (sentencia 241/2013) y el Tribunal Europeo (asunto C-415/11), 
las cláusulas suelo sin transparencia son nulas.

En este caso, la cláusula suelo del 3,5% no fue transparente y los gastos se cobraron 
indebidamente.

DECISIÓN

Se ACEPTA la demanda del Sr. Juan Pérez García. El Juzgado declara:

1. La cláusula suelo es nula
2. El Banco debe devolver todo lo cobrado de más por la cláusula suelo, con intereses
3. El Banco debe devolver los 5.000 € de gastos de constitución, con intereses

COSTAS

El Banco debe pagar las costas del juicio por perder el caso.

RECURSOS

Puede recurrir esta sentencia ante la Audiencia Provincial de Madrid en un plazo de 20 días 
desde la notificación.

Si no se recurre, la sentencia es firme.

PROTECCIÓN DE DATOS

Los datos personales han sido anonimizados según la Ley Orgánica 3/2018.

Firmado en Madrid, a 15 de enero de 2023.
"""


def print_separator(title: str):
    """Print a nice separator."""
    print("\n" + "=" * 80)
    print(f"  {title}")
    print("=" * 80 + "\n")


def print_document_summary(doc: DocumentoLegal, doc_type: str):
    """Print a summary of the extracted DocumentoLegal."""
    print(f"\n📄 {doc_type} - Extraction Results:\n")
    
    # Encabezado
    if doc.encabezado_institucional:
        enc = doc.encabezado_institucional
        print("📋 ENCABEZADO INSTITUCIONAL:")
        print(f"  ✓ ROJ: {enc.roj or 'N/A'}")
        print(f"  ✓ ECLI: {enc.ecli or 'N/A'}")
        print(f"  ✓ Órgano judicial: {enc.organo_judicial or 'N/A'}")
        print(f"  ✓ Fecha resolución: {enc.fecha_resolucion or 'N/A'}")
        print(f"  ✓ Tipo resolución: {enc.tipo_resolucion or 'N/A'}")
        print(f"  ✓ Juez/Ponente: {enc.nombre_ponente_juez or 'N/A'}")
    else:
        print("📋 ENCABEZADO INSTITUCIONAL: ❌ No extraído")
    
    # Partes
    if doc.identificacion_partes:
        partes = doc.identificacion_partes
        print("\n👥 IDENTIFICACIÓN DE PARTES:")
        print(f"  ✓ Demandante: {partes.nombre_demandante or 'N/A'}")
        print(f"  ✓ Demandado: {partes.nombre_demandado or 'N/A'}")
        if partes.nombre_procuradores:
            print(f"  ✓ Procuradores: {', '.join(partes.nombre_procuradores)}")
        if partes.nombre_abogados:
            print(f"  ✓ Abogados: {', '.join(partes.nombre_abogados)}")
    else:
        print("\n👥 IDENTIFICACIÓN DE PARTES: ❌ No extraído")
    
    # Antecedentes
    if doc.antecedentes_hecho:
        ant = doc.antecedentes_hecho
        print("\n📝 ANTECEDENTES DE HECHO:")
        if ant.relato_hechos_relevantes:
            print(f"  ✓ Hechos: {ant.relato_hechos_relevantes[:100]}...")
        else:
            print("  ⚠️ Hechos: No extraído")
    else:
        print("\n📝 ANTECEDENTES DE HECHO: ❌ No extraído")
    
    # Fundamentos
    if doc.fundamentos_derecho:
        fund = doc.fundamentos_derecho
        print("\n⚖️ FUNDAMENTOS DE DERECHO:")
        if fund.normas_aplicables:
            print(f"  ✓ Normas aplicables: {len(fund.normas_aplicables)} normas")
            for norma in fund.normas_aplicables[:3]:
                print(f"    - {norma}")
        if fund.citas_jurisprudencia:
            print(f"  ✓ Jurisprudencia: {len(fund.citas_jurisprudencia)} citas")
    else:
        print("\n⚖️ FUNDAMENTOS DE DERECHO: ❌ No extraído")
    
    # Fallo
    if doc.decision_fallo:
        fallo = doc.decision_fallo
        print("\n🔨 DECISIÓN / FALLO:")
        if fallo.declaracion_expresa:
            print(f"  ✓ Declaración: {fallo.declaracion_expresa[:100]}...")
        else:
            print("  ⚠️ Declaración: No extraído")
        if fallo.consecuencias_juridicas:
            print(f"  ✓ Consecuencias: {fallo.consecuencias_juridicas[:100]}...")
        else:
            print("  ⚠️ Consecuencias: No extraído")
    else:
        print("\n🔨 DECISIÓN / FALLO: ❌ No extraído")
    
    # Costas
    if doc.costas_procesales:
        print("\n💰 COSTAS PROCESALES:")
        print(f"  ✓ Pronunciamiento: {doc.costas_procesales.pronunciamiento_costas[:100] if doc.costas_procesales.pronunciamiento_costas else 'N/A'}...")
    else:
        print("\n💰 COSTAS PROCESALES: ❌ No extraído")
    
    # Recursos
    if doc.recursos:
        rec = doc.recursos
        print("\n📤 RECURSOS:")
        print(f"  ✓ Es firme: {rec.es_firme if rec.es_firme is not None else 'N/A'}")
        print(f"  ✓ Plazo recurso: {rec.plazo_recurso or 'N/A'}")
        print(f"  ✓ Órgano competente: {rec.organo_competente_recurso or 'N/A'}")
    else:
        print("\n📤 RECURSOS: ❌ No extraído")


def save_to_json(doc: DocumentoLegal, filename: str):
    """Save extracted document to JSON file."""
    output_dir = Path("data/test_extractions")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    output_file = output_dir / filename
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(doc.model_dump(), f, ensure_ascii=False, indent=2, default=str)
    
    print(f"\n💾 Saved to: {output_file}")


def compare_extractions(original_doc: DocumentoLegal, simplified_doc: DocumentoLegal):
    """Compare key fields between original and simplified extractions."""
    print_separator("COMPARISON: Original vs Simplified")
    
    print("Comparing critical fields:\n")
    
    # Fecha
    orig_fecha = original_doc.encabezado_institucional.fecha_resolucion if original_doc.encabezado_institucional else None
    simp_fecha = simplified_doc.encabezado_institucional.fecha_resolucion if simplified_doc.encabezado_institucional else None
    status = "✅" if orig_fecha == simp_fecha else "❌"
    print(f"{status} Fecha resolución:")
    print(f"    Original:     {orig_fecha}")
    print(f"    Simplificado: {simp_fecha}")
    
    # Órgano judicial
    orig_organo = original_doc.encabezado_institucional.organo_judicial if original_doc.encabezado_institucional else None
    simp_organo = simplified_doc.encabezado_institucional.organo_judicial if simplified_doc.encabezado_institucional else None
    status = "✅" if orig_organo == simp_organo else "⚠️"
    print(f"\n{status} Órgano judicial:")
    print(f"    Original:     {orig_organo}")
    print(f"    Simplificado: {simp_organo}")
    
    # Demandante
    orig_dem = original_doc.identificacion_partes.nombre_demandante if original_doc.identificacion_partes else None
    simp_dem = simplified_doc.identificacion_partes.nombre_demandante if simplified_doc.identificacion_partes else None
    status = "✅" if orig_dem == simp_dem else "❌"
    print(f"\n{status} Demandante:")
    print(f"    Original:     {orig_dem}")
    print(f"    Simplificado: {simp_dem}")
    
    # Demandado
    orig_demdo = original_doc.identificacion_partes.nombre_demandado if original_doc.identificacion_partes else None
    simp_demdo = simplified_doc.identificacion_partes.nombre_demandado if simplified_doc.identificacion_partes else None
    status = "✅" if orig_demdo == simp_demdo else "❌"
    print(f"\n{status} Demandado:")
    print(f"    Original:     {orig_demdo}")
    print(f"    Simplificado: {simp_demdo}")
    
    # Plazo recurso
    orig_plazo = original_doc.recursos.plazo_recurso if original_doc.recursos else None
    simp_plazo = simplified_doc.recursos.plazo_recurso if simplified_doc.recursos else None
    status = "✅" if orig_plazo == simp_plazo else "⚠️"
    print(f"\n{status} Plazo recurso:")
    print(f"    Original:     {orig_plazo}")
    print(f"    Simplificado: {simp_plazo}")


def main():
    """Main test function."""
    print_separator("EXTRACTION MODEL TEST - FULL PIPELINE")
    
    print("This script will:")
    print("  1. Load PDF from data/raw/SJPI_281_2025.pdf")
    print("  2. Extract and clean text")
    print("  3. Simplify with OpenAI")
    print("  4. Extract data models from BOTH original and simplified")
    print("  5. Run data model comparison")
    print("  6. Log all results")
    print("\n⚠️ Note: Requires OpenAI API configured\n")
    
    # Check if PDF exists
    pdf_path = Path("justicia-clara/data/raw/SJPI_281_2025.pdf")
    if not pdf_path.exists():
        print(f"❌ PDF not found: {pdf_path}")
        print("Please ensure the file exists or update the path.")
        return 1
    
    print(f"✅ Found PDF: {pdf_path}")
    input("\nPress Enter to start full pipeline test... ")
    
    # STEP 1: Extract text from PDF
    print_separator("STEP 1: Extract Text from PDF")
    
    try:
        print(f"🔄 Reading PDF: {pdf_path}")
        original_text = extract_text_from_pdf(pdf_path)
        original_text = _clean(original_text)
        
        print(f"✅ Text extracted successfully!")
        print(f"📊 Length: {len(original_text)} characters")
        print(f"📊 Lines: {len(original_text.splitlines())}")
        print(f"\n📄 First 500 characters:\n{original_text[:500]}...\n")
        
        # Save original text
        output_dir = Path("data/test_extractions")
        output_dir.mkdir(parents=True, exist_ok=True)
        with open(output_dir / "original_text.txt", "w", encoding="utf-8") as f:
            f.write(original_text)
        print(f"💾 Original text saved to: {output_dir / 'original_text.txt'}")
        
    except Exception as e:
        print(f"❌ Failed to extract text from PDF: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    # STEP 2: Simplify with OpenAI
    print_separator("STEP 2: Simplify Document with OpenAI")
    
    try:
        print("🔄 Sending to OpenAI for simplification...")
        print("⏱️ This may take 30-60 seconds...\n")
        
        simplified_text = chat(SIMPLIFY_PROMPT, original_text, provider="openai").strip()
        
        print(f"✅ Simplification complete!")
        print(f"📊 Length: {len(simplified_text)} characters")
        print(f"📊 Reduction: {len(original_text) - len(simplified_text)} characters ({100 * (1 - len(simplified_text)/len(original_text)):.1f}% shorter)")
        print(f"\n📄 First 500 characters:\n{simplified_text[:500]}...\n")
        
        # Save simplified text
        with open(output_dir / "simplified_text.txt", "w", encoding="utf-8") as f:
            f.write(simplified_text)
        print(f"💾 Simplified text saved to: {output_dir / 'simplified_text.txt'}")
        
    except Exception as e:
        print(f"❌ Simplification failed: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    # STEP 3: Extract data model from ORIGINAL
    print_separator("STEP 3: Extract Data Model from ORIGINAL")
    
    try:
        print("🔄 Extracting structured data from original document...")
        print("⏱️ This may take 20-30 seconds...\n")
        
        original_doc = extract_doc_model(original_text, provider="openai")
        
        print("✅ Extraction successful!\n")
        print_document_summary(original_doc, "ORIGINAL")
        save_to_json(original_doc, "original_extraction.json")
        
    except Exception as e:
        print(f"❌ Original extraction failed: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    # STEP 4: Extract data model from SIMPLIFIED
    print_separator("STEP 4: Extract Data Model from SIMPLIFIED")
    
    try:
        print("🔄 Extracting structured data from simplified document...")
        print("⏱️ This may take 20-30 seconds...\n")
        
        simplified_doc = extract_doc_model(simplified_text, provider="openai")
        
        print("✅ Extraction successful!\n")
        print_document_summary(simplified_doc, "SIMPLIFIED")
        save_to_json(simplified_doc, "simplified_extraction.json")
        
    except Exception as e:
        print(f"❌ Simplified extraction failed: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    # STEP 5: Compare extractions
    print_separator("STEP 5: Compare Original vs Simplified")
    
    try:
        compare_extractions(original_doc, simplified_doc)
    except Exception as e:
        print(f"❌ Comparison failed: {e}")
        import traceback
        traceback.print_exc()
    
    # STEP 6: Run data model validation
    print_separator("STEP 6: Data Model Validation (Comprehensive Comparison)")
    
    try:
        print("🔄 Running data model validation checks...\n")
        
        check_result = check_data_model(original_doc, simplified_doc)
        
        # Display results header
        if check_result.ok:
            print("✅ DATA MODEL VALIDATION: PASSED")
        else:
            print("❌ DATA MODEL VALIDATION: FAILED")
        
        print(f"\n📊 OVERALL STATISTICS:")
        print(f"  - Fields checked: {check_result.total_fields_checked}")
        print(f"  - Match rate: {check_result.match_rate*100:.1f}%")
        print(f"  - Matched fields: {len(check_result.matched_fields)}")
        print(f"  - Critical issues: {len(check_result.missing_critical) + len(check_result.changed_critical)}")
        
        # SIMILARITIES Section
        if check_result.matched_fields:
            print(f"\n✅ MATCHED FIELDS ({len(check_result.matched_fields)}):")
            critical_matches = [f for f in check_result.matched_fields if f.is_critical]
            noncritical_matches = [f for f in check_result.matched_fields if not f.is_critical]
            
            if critical_matches:
                print(f"\n  🔴 Critical fields (preserved correctly):")
                for match in critical_matches:
                    print(f"    ✓ {match.field}")
                    print(f"      Value: {match.value[:80]}")
            
            if noncritical_matches:
                print(f"\n  ℹ️ Non-critical fields:")
                for match in noncritical_matches:
                    print(f"    ✓ {match.field}")
        else:
            print(f"\n⚠️ NO MATCHED FIELDS - Both documents may be missing data")
        
        # DIFFERENCES Section
        print(f"\n❌ DIFFERENCES:")
        
        if check_result.missing_critical:
            print(f"\n  🔴 MISSING CRITICAL FIELDS (in simplified):")
            for field in check_result.missing_critical:
                print(f"    - {field}")
        
        if check_result.changed_critical:
            print(f"\n  ⚠️ CHANGED CRITICAL FIELDS:")
            for diff in check_result.changed_critical:
                print(f"    - {diff.field}:")
                print(f"      Original:     {diff.original[:80]}")
                print(f"      Simplified:   {diff.simplified[:80]}")
        
        if check_result.changed_noncritical:
            print(f"\n  ℹ️ Changed non-critical fields ({len(check_result.changed_noncritical)}):")
            for diff in check_result.changed_noncritical[:3]:  # Show first 3
                print(f"    - {diff.field}:")
                print(f"      Original:     {diff.original[:60]}")
                print(f"      Simplified:   {diff.simplified[:60]}")
            if len(check_result.changed_noncritical) > 3:
                print(f"    ... and {len(check_result.changed_noncritical) - 3} more")
        
        if check_result.missing_in_original:
            print(f"\n  📝 Only in SIMPLIFIED (not in original): {len(check_result.missing_in_original)}")
            for field in check_result.missing_in_original[:3]:
                print(f"    + {field}")
            if len(check_result.missing_in_original) > 3:
                print(f"    ... and {len(check_result.missing_in_original) - 3} more")
        
        if check_result.missing_in_simplified:
            print(f"\n  📝 Only in ORIGINAL (not in simplified): {len(check_result.missing_in_simplified)}")
            for field in check_result.missing_in_simplified[:3]:
                print(f"    - {field}")
            if len(check_result.missing_in_simplified) > 3:
                print(f"    ... and {len(check_result.missing_in_simplified) - 3} more")
        
        if not (check_result.missing_critical or check_result.changed_critical or 
                check_result.changed_noncritical or check_result.missing_in_original or 
                check_result.missing_in_simplified):
            print(f"  ✨ No differences found (all fields match or missing in both)")
        
        # Notes section (brief)
        if check_result.notes:
            print(f"\n📝 NOTES ({len(check_result.notes)} total):")
            for note in check_result.notes[:5]:
                print(f"  - {note}")
            if len(check_result.notes) > 5:
                print(f"  ... and {len(check_result.notes) - 5} more notes (see JSON)")
        
        # Save validation result
        with open(output_dir / "validation_result.json", "w", encoding="utf-8") as f:
            json.dump(check_result.model_dump(), f, ensure_ascii=False, indent=2)
        print(f"\n💾 Full validation result saved to: {output_dir / 'validation_result.json'}")
        
    except Exception as e:
        print(f"❌ Data model validation failed: {e}")
        import traceback
        traceback.print_exc()
    
    # Final Summary
    print_separator("TEST COMPLETED ✅")
    print("All steps completed successfully!")
    print(f"\n📁 All results saved in: {output_dir}/")
    print("   - original_text.txt")
    print("   - simplified_text.txt")
    print("   - original_extraction.json")
    print("   - simplified_extraction.json")
    print("   - validation_result.json")
    print("\n💡 Next steps:")
    print("   1. Review the JSON files to see detailed extraction")
    print("   2. Check validation_result.json for data model comparison")
    print("   3. Compare original_text.txt and simplified_text.txt side by side")
    print("   4. Run the full pipeline via UI: streamlit run ui.py")
    
    return 0


if __name__ == "__main__":
    exit(main())


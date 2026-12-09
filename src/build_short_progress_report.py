"""
build_short_progress_report.py
------------------------------
Generates a clean, plain-language, classic academic PhD Progress Report (.docx):
  - Pure white background, strictly black text (#000000)
  - Times New Roman, 12 pt throughout (ONLY Bold and Italic styling)
  - Zero colored banners, zero shaded boxes, zero charts
  - Measured pacing: focuses on ongoing Aim 1 progress & cohort harmonization
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

OUT_DIR = Path("manuscripts")
DOCX_PATH = OUT_DIR / "PhD_Progress_Report_Baizak_Kudaibergenov_Dec2026.docx"
PREVIEW_PDF = OUT_DIR / "_preview_report_check.pdf"
BLACK = RGBColor(0x00, 0x00, 0x00)


def set_run(run, bold: bool = False, italic: bool = False):
    run.font.name = "Times New Roman"
    run.font.size = Pt(12)
    run.font.color.rgb = BLACK
    run.bold = bold
    run.italic = italic


def build_academic_report():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    doc = Document()

    for sec in doc.sections:
        sec.top_margin = Inches(1.0)
        sec.bottom_margin = Inches(1.0)
        sec.left_margin = Inches(1.0)
        sec.right_margin = Inches(1.0)

    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)
    style.font.color.rgb = BLACK
    style.paragraph_format.line_spacing = 1.15
    style.paragraph_format.space_after = Pt(6)

    # --- Title ---
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_after = Pt(2)
    set_run(p_title.add_run("PhD Research Progress Report"), bold=True)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(12)
    set_run(
        p_sub.add_run(
            "AI-Driven Digital Twin Framework for Longitudinal Prediction of "
            "Hypertension-Related Multi-Organ Damage Across Global Cohorts"
        ),
        italic=True,
    )

    # --- Metadata Lines (Plain Academic Block) ---
    meta_lines = [
        ("PhD Candidate: ", "Baizak Kudaibergenov, MD"),
        ("Supervisor: ", "Prof. Ahsan Habib Khandoker, PhD"),
        ("Department: ", "Department of Biomedical Engineering and Biotechnology, Khalifa University"),
        ("Date: ", "December 8, 2026"),
    ]
    for label, value in meta_lines:
        pm = doc.add_paragraph()
        pm.paragraph_format.space_after = Pt(2)
        set_run(pm.add_run(label), bold=True)
        set_run(pm.add_run(value))

    # Helper for section headings
    def add_heading(text: str):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(10)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        set_run(p.add_run(text), bold=True)

    def add_body(parts: list[tuple[str, bool, bool]], space_after: float = 6):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(space_after)
        for text, b, it in parts:
            set_run(p.add_run(text), bold=b, italic=it)

    def add_bullet(lead: str, parts: list[tuple[str, bool, bool]]):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.35)
        p.paragraph_format.first_line_indent = Inches(-0.18)
        p.paragraph_format.space_after = Pt(4)
        set_run(p.add_run("• "), bold=False)
        set_run(p.add_run(lead), bold=True)
        for text, b, it in parts:
            set_run(p.add_run(text), bold=b, italic=it)

    # --- 1. Overview ---
    add_heading("1. Overview of Current Progress")
    add_body([
        ("During the current reporting period, my research has focused on building a reliable, leak-free data foundation and advancing ", False, False),
        ("Aim 1", True, False),
        (" of the dissertation: evaluating how longitudinal blood pressure variability and kidney function trajectories improve multi-organ risk prediction in hypertension compared with standard single-visit clinical scores. All analyses are being conducted across two complementary U.S. cohorts: the NIH ", False, False),
        ("All of Us", False, True),
        (" Research Program (Registered Tier) and the prospective NHLBI Atherosclerosis Risk in Communities (ARIC) Study, in full compliance with data governance and privacy policies.", False, False),
    ])

    # --- 2. Data Curation & Harmonization ---
    add_heading("2. Cohort Construction and Data Quality Control")
    add_body([
        ("A major milestone completed in this phase was auditing and rebuilding the electronic health record (EHR) extraction pipeline inside the ", False, False),
        ("All of Us", False, True),
        (" Researcher Workbench to eliminate temporal leakage, unit inconsistencies, and outcome overlap. Key completed steps include:", False, False),
    ], space_after=4)

    add_bullet("Strict Landmark Study Design: ", [
        ("We assembled a harmonized cohort of 70,134 hypertensive adults in ", False, False),
        ("All of Us", False, True),
        (" anchored at a 2-year post-diagnosis landmark, paired with 6,597 hypertensive participants from the ARIC Study anchored at Visit 4. All laboratory values, blood pressure histories, comorbidities, and active antihypertensive medications are strictly restricted to the pre-landmark period so that no future clinical information enters the predictors.", False, False),
    ])
    add_bullet("Laboratory Unit Verification and Feature Standardization: ", [
        ("Pre-modeling audits identified and corrected major EHR unit discrepancies (including mislabeled hemoglobin units), removed implausible measurements, and standardized renal function across both cohorts using the race-free 2021 CKD-EPI estimated glomerular filtration rate (eGFR) equation. Visit-to-visit systolic blood pressure average real variability (ARV) and pre-landmark eGFR slopes were derived consistently across both datasets.", False, False),
    ])
    add_bullet("Separated Target-Organ Outcomes: ", [
        ("Rather than relying only on broad composite outcomes, post-landmark follow-up was separated into distinct cardiovascular and renal endpoints—composite cardiovascular disease, heart failure, acute myocardial infarction, ischemic stroke, hemorrhagic stroke, chronic kidney disease (Stage 3+), and end-stage renal disease—while excluding patients with prevalent disease for each respective endpoint.", False, False),
    ])

    # --- 3. Ongoing Work in Aim 1 ---
    add_heading("3. Ongoing Progress on Aim 1 (Longitudinal Risk Modeling)")
    add_body([
        ("Building on the cleaned datasets, current work is centered on completing the statistical and machine learning benchmarks for ", False, False),
        ("Aim 1", True, False),
        (". Using a strict patient-level train, validation, and held-out test split in ", False, False),
        ("All of Us", False, True),
        (", we implemented the sex-specific 2024 American Heart Association (AHA) PREVENT equations as the clinical baseline and compared them against longitudinal survival and gradient-boosted models.", False, False),
    ])
    add_body([
        ("Preliminary results are encouraging and clinically consistent across both cohorts. Higher pre-landmark systolic blood pressure variability and faster baseline-adjusted eGFR decline are independently associated with elevated risk across multiple organ systems, even after accounting for mean blood pressure, pulse pressure, comorbidities, and active therapy. Furthermore, incorporating longitudinal trajectory features with validation-based probability recalibration substantially improves both risk discrimination and calibration over the single-visit AHA PREVENT baseline, with consistent performance across demographic subgroups and supportive replication in the ARIC cohort.", False, False),
    ])

    # --- 4. Next Steps ---
    add_heading("4. Immediate Next Steps")
    add_bullet("Finalize Aim 1 Validation and Manuscript Preparation: ", [
        ("Complete remaining sensitivity checks, calibration diagnostics, and reclassification analyses (NRI/IDI) across ", False, False),
        ("All of Us", False, True),
        (" and ARIC, and prepare the first manuscript draft for supervisor review.", False, False),
    ])
    add_bullet("Transition to Aim 2: ", [
        ("Following completion of Aim 1, extend the harmonized longitudinal sequences to continuous-time multi-organ neural modeling and evaluate the added value of wearable physiological features (Fitbit heart rate, activity, and sleep metrics) available for a subset of ", False, False),
        ("All of Us", False, True),
        (" participants.", False, False),
    ])
    add_bullet("Preparation for Aim 3: ", [
        ("Design the observational causal evaluation (target trial emulation) framework to examine blood pressure control strategies and antihypertensive therapy patterns across cardiorenal patient subgroups.", False, False),
    ])

    doc.save(DOCX_PATH)
    print(f"Wrote plain academic DOCX: {DOCX_PATH}")

    # Temporary PDF preview to visually verify clean page layout (deleted after check if needed)
    ps_cmd = (
        f"$word = New-Object -ComObject Word.Application; "
        f"$word.Visible = $false; "
        f"$doc = $word.Documents.Open('{(Path.cwd() / DOCX_PATH).resolve()}'); "
        f"$doc.SaveAs([ref]'{(Path.cwd() / PREVIEW_PDF).resolve()}', [ref]17); "
        f"$doc.Close(); $word.Quit()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, timeout=30)


if __name__ == "__main__":
    build_academic_report()

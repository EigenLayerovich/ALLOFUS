"""
build_paper1_ku_presentation.py
-------------------------------
Builds a thorough, defense/conference-grade 14-slide presentation based strictly
on Paper 1 (Longitudinal BP Volatility, 2021 CKD-EPI eGFR Trajectories & Multi-Organ
Target Damage Beyond AHA PREVENT 2024 in NIH All of Us & NHLBI ARIC), cloning the
exact official Khalifa University / Ahsan Khandoker Lab PowerPoint template.

Outputs:
  - manuscripts/paper1_ku_charts/fig1..fig6.png (6 custom 300-DPI charts in KU palette)
  - manuscripts/Paper1_KU_Presentation_Baizak.pptx (14-slide 10x5.625 KU-branded deck)
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

TEMPLATE_PATH = Path(os.environ.get("KU_PPTX_TEMPLATE", "templates/ku_lab_template.pptx"))
OUT_DIR = Path("manuscripts")
CHART_DIR = OUT_DIR / "paper1_ku_charts"
OUT_PPTX = OUT_DIR / "Paper1_KU_Presentation_Baizak.pptx"
PREVIEW_PDF = Path(os.environ.get("KU_PREVIEW_PDF", "manuscripts/_paper1_ku_deck_preview.pdf"))

# Official Khalifa University + clean scientific palette
KU_BLUE_HEX = "#0044B8"
NAVY_HEX = "#0B2545"
TEAL_HEX = "#0F766E"
RED_HEX = "#C83E37"
GOLD_HEX = "#D97706"
SLATE_HEX = "#475569"
GRAY_HEX = "#94A3B8"

KU_BLUE = RGBColor(0x00, 0x44, 0xB8)
NAVY = RGBColor(0x0B, 0x25, 0x45)
TEAL = RGBColor(0x0F, 0x76, 0x6E)
RED = RGBColor(0xC8, 0x3E, 0x37)
CHARCOAL = RGBColor(0x1E, 0x29, 0x3B)
MUTED = RGBColor(0x64, 0x74, 0x8B)
LIGHT_BG = RGBColor(0xF4, 0xF7, 0xFB)
BORDER = RGBColor(0xCB, 0xD5, 0xE1)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


# =============================================================================
# 1. GENERATE 6 HIGH-DPI PAPER 1 CHARTS (CALIBRATED FOR 10.0 x 5.625 SLIDES)
# =============================================================================
def generate_paper1_charts():
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({
        "font.family": "sans-serif",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    })

    # --- FIG 1: Dual-Cohort Leak-Free Landmarking Timeline Diagram ---
    fig, ax = plt.subplots(figsize=(9.2, 3.35))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 5.2)
    ax.axis("off")

    # Landmark vertical barrier
    ax.plot([4.6, 4.6], [0.45, 4.75], color=RED_HEX, lw=2.5, linestyle="--", zorder=5)
    ax.text(4.6, 4.88, "STRICT LANDMARK BARRIER (t = 0)\nZero Future Data Allowed Left of Line", ha="center", va="bottom", fontsize=9.0, fontweight="bold", color=RED_HEX)

    # Row 1: All of Us
    ax.text(0.15, 3.85, "NIH All of Us (EHR)\nN = 70,134", fontsize=9.5, fontweight="bold", color=KU_BLUE_HEX, va="center")
    r1_pre = mpatches.FancyBboxPatch((2.0, 3.45), 2.52, 0.80, boxstyle="round,pad=0.05", facecolor="#DBEAFE", edgecolor=KU_BLUE_HEX, lw=1.6)
    r1_post = mpatches.FancyBboxPatch((4.68, 3.45), 4.95, 0.80, boxstyle="round,pad=0.05", facecolor="#CCFBF1", edgecolor=TEAL_HEX, lw=1.6)
    ax.add_patch(r1_pre); ax.add_patch(r1_post)
    ax.text(3.26, 3.85, "Pre-Landmark Window\n[-365d to +730d post-HTN Dx]\n>=2 BP days & >=2 Cr days", ha="center", va="center", fontsize=8.0, fontweight="bold", color=NAVY_HEX)
    ax.text(7.15, 3.85, "Post-Landmark Follow-Up (Median 5.8 yrs [2.9-9.9])\n7 Separated Endpoints (Prevalent Excluded Per Endpoint)\nStrict Patient Split: 70% Train (49k) | 15% Val (10.5k) | 15% Test (10.5k)", ha="center", va="center", fontsize=8.0, fontweight="bold", color=NAVY_HEX)

    # Row 2: NHLBI ARIC
    ax.text(0.15, 2.25, "NHLBI ARIC (Prospective)\nN = 6,597", fontsize=9.5, fontweight="bold", color=TEAL_HEX, va="center")
    r2_pre = mpatches.FancyBboxPatch((2.0, 1.85), 2.52, 0.80, boxstyle="round,pad=0.05", facecolor="#DBEAFE", edgecolor=KU_BLUE_HEX, lw=1.6)
    r2_post = mpatches.FancyBboxPatch((4.68, 1.85), 4.95, 0.80, boxstyle="round,pad=0.05", facecolor="#FEF3C7", edgecolor=GOLD_HEX, lw=1.6)
    ax.add_patch(r2_pre); ax.add_patch(r2_post)
    ax.text(3.26, 2.25, "Visits 1 to 4 (1987-1998)\n4 Triennial Exams -> Landmark V4\nSBP ARV + 2021 CKD-EPI Slope", ha="center", va="center", fontsize=8.0, fontweight="bold", color=NAVY_HEX)
    ax.text(7.15, 2.25, "Post-Visit 4 Adjudicated Follow-Up (Median 18.8 yrs [11.8-20.9])\nAdjudicated CVD, Heart Failure, Acute MI, Ischemic Stroke\n5-Fold Cross-Validation on 10-Year PREVENT Native Horizon", ha="center", va="center", fontsize=8.0, fontweight="bold", color=NAVY_HEX)

    # Bottom Audit Banner
    r_aud = mpatches.FancyBboxPatch((0.2, 0.55), 9.43, 0.72, boxstyle="round,pad=0.05", facecolor="#F8FAFC", edgecolor="#94A3B8", lw=1.2)
    ax.add_patch(r_aud)
    ax.text(4.92, 0.91, "6 / 6 Automated Leakage & Hygiene Assertions PASSED:  max(meas_day) = 0  |  max(drug_day) = 0  |  min(time_to_event) > 0  |  Zero Constant Cols  |  Distinct Endpoints  |  Zero Split Overlap", ha="center", va="center", fontsize=8.0, fontweight="bold", color=NAVY_HEX)

    plt.tight_layout(pad=0.2)
    plt.savefig(CHART_DIR / "fig1_study_design.png", dpi=300)
    plt.close()

    # --- FIG 2: Pre-Landmark SBP ARV Quartiles (Q2, Q3, Q4 vs Q1 Ref) in All of Us + ARIC ---
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.65), gridspec_kw={"width_ratios": [1.38, 1.0]})

    eps = ["Composite\nCVD", "CKD\nStage 3+", "ESRD", "Heart\nFailure", "Acute\nMI", "Ischemic\nStroke"]
    q2 = [1.111, 1.135, 0.921, 1.093, 1.019, 1.040]
    q3 = [1.175, 1.156, 1.028, 1.116, 1.129, 1.138]
    q4 = [1.214, 1.191, 1.211, 1.177, 1.222, 1.111]
    x = np.arange(len(eps))
    w = 0.25
    axes[0].bar(x - w, q2, w, label="Q2 (9.8-12.5)", color="#93C5FD")
    axes[0].bar(x, q3, w, label="Q3 (12.5-16.0)", color=KU_BLUE_HEX)
    b4 = axes[0].bar(x + w, q4, w, label="Q4 (>=16.0 mmHg)", color=RED_HEX)
    for bar in b4:
        h = bar.get_height()
        axes[0].text(bar.get_x() + bar.get_width()/2, h + 0.009, f"{h:.2f}", ha="center", va="bottom", fontsize=7.5, fontweight="bold", color=RED_HEX)
    axes[0].axhline(1.0, color=SLATE_HEX, linestyle="--", lw=1.1)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(eps, fontsize=8.0, fontweight="bold")
    axes[0].set_ylim(0.85, 1.36)
    axes[0].set_ylabel("Adjusted Hazard Ratio (vs Q1 <9.8)", fontsize=8.5, fontweight="bold")
    axes[0].set_title("A. Monotonic Dose-Response Across SBP ARV Quartiles (All of Us)", fontsize=8.8, fontweight="bold", color=KU_BLUE_HEX)
    axes[0].legend(frameon=False, fontsize=7.3, loc="upper center", ncol=3)
    axes[0].grid(axis="y", linestyle="--", alpha=0.32)

    # Panel B: Q4 vs Q1 Forest Plot (All of Us + ARIC HF Replication)
    f_lbls = [
        "AoU: Acute MI",
        "AoU: Composite CVD",
        "AoU: ESRD",
        "AoU: CKD Stage 3+",
        "AoU: Heart Failure",
        "AoU: Ischemic Stroke",
        "ARIC: Heart Failure (Q4)",
    ]
    f_hrs = [1.222, 1.214, 1.211, 1.191, 1.177, 1.111, 1.137]
    f_los = [1.140, 1.152, 1.102, 1.128, 1.110, 1.031, 1.010]
    f_his = [1.310, 1.279, 1.331, 1.258, 1.249, 1.198, 1.279]
    f_cols = [RED_HEX]*6 + [TEAL_HEX]
    yf = np.arange(len(f_lbls))[::-1]
    for yi, hr, lo, hi, c in zip(yf, f_hrs, f_los, f_his, f_cols):
        axes[1].errorbar(hr, yi, xerr=[[hr - lo], [hi - hr]], fmt="o", color=c, ecolor=c, capsize=3, lw=2.0, ms=5.5)
        axes[1].text(hi + 0.012, yi, f"{hr:.2f}", va="center", fontsize=7.8, fontweight="bold", color=c)
    axes[1].axvline(1.0, color=SLATE_HEX, linestyle="--", lw=1.1)
    axes[1].set_yticks(yf)
    axes[1].set_yticklabels(f_lbls, fontsize=8.0, fontweight="bold")
    axes[1].set_xlim(0.97, 1.40)
    axes[1].set_xlabel("Q4 vs Q1 Adjusted HR (95% CI)", fontsize=8.5, fontweight="bold")
    axes[1].set_title("B. Highest Quartile Volatility (All p <= 0.034)", fontsize=9.0, fontweight="bold", color=KU_BLUE_HEX)
    axes[1].grid(axis="x", linestyle="--", alpha=0.32)

    plt.tight_layout()
    plt.savefig(CHART_DIR / "fig2_sbp_arv_quartiles.png", dpi=300)
    plt.close()

    # --- FIG 3: Piecewise Pre-Landmark eGFR Slope (AoU + ARIC Dual-Cohort) ---
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.65))

    cats = ["Rapid\n(<-5)", "Mod.\n(-5 to -1)", "Stable\n(Ref)", "Mild Rise\n(+1 to +5)", "Steep Rise\n(>+5)"]
    ckd_p = [1.553, 1.175, 1.000, 0.973, 0.798]
    esrd_p = [1.476, 1.096, 1.000, 0.905, 0.814]
    hf_p = [1.160, 1.115, 1.000, 0.986, 0.973]
    cvd_p = [1.150, 1.127, 1.000, 1.022, 0.971]
    xc = np.arange(len(cats))
    axes[0].plot(xc, ckd_p, marker="o", lw=2.2, ms=6, color=RED_HEX, label="CKD Stage 3+ (p=3.7e-55)")
    axes[0].plot(xc, esrd_p, marker="s", lw=2.2, ms=5.5, color=KU_BLUE_HEX, label="ESRD (p=1.2e-16)")
    axes[0].plot(xc, hf_p, marker="^", lw=2.0, ms=5.5, color=TEAL_HEX, label="Heart Failure (p=1.1e-6)")
    axes[0].plot(xc, cvd_p, marker="D", lw=1.8, ms=5.0, color=GOLD_HEX, label="Composite CVD (p=2.8e-7)")
    axes[0].axhline(1.0, color=SLATE_HEX, linestyle="--", lw=1.0)
    axes[0].set_xticks(xc)
    axes[0].set_xticklabels(cats, fontsize=7.8, fontweight="bold")
    axes[0].set_ylim(0.72, 1.66)
    axes[0].set_ylabel("Adjusted HR (vs Stable Slope)", fontsize=8.5, fontweight="bold")
    axes[0].set_title("A. All of Us Piecewise eGFR Slope (Adj. for First eGFR)", fontsize=8.8, fontweight="bold", color=KU_BLUE_HEX)
    axes[0].legend(frameon=False, fontsize=7.3, loc="upper right")
    axes[0].grid(axis="y", linestyle="--", alpha=0.32)

    # Panel B: Dual-Cohort Rapid eGFR Decline Comparison (AoU <-5 vs ARIC <-3)
    ep_b = ["Composite CVD", "Heart Failure", "Acute MI", "Ischemic Stroke"]
    aou_r = [1.150, 1.160, 1.093, 1.092]
    aric_r = [1.347, 1.435, 1.217, 1.242]
    yb = np.arange(len(ep_b))
    b1 = axes[1].barh(yb - 0.18, aou_r, 0.34, label="All of Us (<-5 mL/min/yr)", color=KU_BLUE_HEX)
    b2 = axes[1].barh(yb + 0.18, aric_r, 0.34, label="ARIC (<-3 mL/min/yr)", color=TEAL_HEX)
    for bars, col in [(b1, KU_BLUE_HEX), (b2, TEAL_HEX)]:
        for rect in bars:
            wv = rect.get_width()
            axes[1].text(wv + 0.015, rect.get_y() + rect.get_height()/2, f"{wv:.2f}", va="center", fontsize=8.0, fontweight="bold", color=col)
    axes[1].axvline(1.0, color=SLATE_HEX, linestyle="--", lw=1.1)
    axes[1].set_yticks(yb)
    axes[1].set_yticklabels(ep_b, fontsize=8.3, fontweight="bold")
    axes[1].set_xlim(0.85, 1.58)
    axes[1].set_ylim(-0.55, 4.2)
    axes[1].set_xlabel("Adjusted HR: Rapid Decline vs Stable", fontsize=8.5, fontweight="bold")
    axes[1].set_title("B. Dual-Cohort Rapid eGFR Decline (All p <= 0.028)", fontsize=8.8, fontweight="bold", color=KU_BLUE_HEX)
    axes[1].legend(frameon=False, fontsize=7.8, loc="upper right", ncol=2)
    axes[1].grid(axis="x", linestyle="--", alpha=0.32)

    plt.tight_layout()
    plt.savefig(CHART_DIR / "fig3_egfr_slope_dual.png", dpi=300)
    plt.close()

    # --- FIG 4: Locked Test AUROC & Continuous NRI Beyond AHA PREVENT (All of Us N=10,521) ---
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.65), gridspec_kw={"width_ratios": [1.45, 1.0]})
    ep7 = ["CVD", "CKD3+", "ESRD", "HF", "MI", "Isc.\nStroke", "Hem.\nStroke"]
    prev7 = [0.6501, 0.6758, 0.7661, 0.6731, 0.6269, 0.6486, 0.6145]
    stat7 = [0.7200, 0.8205, 0.8800, 0.7516, 0.7307, 0.6551, 0.6994]
    long7 = [0.7249, 0.8391, 0.8961, 0.7597, 0.7480, 0.6772, 0.6754]
    x7 = np.arange(len(ep7))
    w7 = 0.26
    axes[0].bar(x7 - w7, prev7, w7, label="AHA PREVENT (2024)", color=GRAY_HEX)
    axes[0].bar(x7, stat7, w7, label="Static LightGBM (Platt)", color="#60A5FA")
    bl = axes[0].bar(x7 + w7, long7, w7, label="Longitudinal LightGBM (Platt)", color=KU_BLUE_HEX)
    stars = ["*", "*", "*", "*", "*", "", ""]
    for idx, bar in enumerate(bl):
        h = bar.get_height()
        dx = 0.08 if idx == 6 else 0.0
        axes[0].text(bar.get_x() + bar.get_width()/2 + dx, h + 0.008, f"{h:.3f}{stars[idx]}", ha="center", va="bottom", fontsize=7.0, fontweight="bold", color=KU_BLUE_HEX)
    axes[0].set_xticks(x7)
    axes[0].set_xticklabels(ep7, fontsize=8.0, fontweight="bold")
    axes[0].set_ylim(0.55, 0.97)
    axes[0].set_ylabel("3-Year Locked Test AUROC", fontsize=8.5, fontweight="bold")
    axes[0].set_title("A. Held-Out Discrimination (*p = 0.002 vs PREVENT)", fontsize=8.8, fontweight="bold", color=KU_BLUE_HEX)
    axes[0].legend(frameon=False, fontsize=7.3, loc="upper right")
    axes[0].grid(axis="y", linestyle="--", alpha=0.32)

    # Panel B: Continuous NRI vs PREVENT
    nri_eps = ["CKD Stage 3+", "ESRD", "Heart Failure", "Acute MI", "Composite CVD", "Ischemic Stroke", "Hem. Stroke"]
    nri_vals = [0.836, 0.728, 0.549, 0.524, 0.398, 0.269, 0.266]
    yn = np.arange(len(nri_eps))[::-1]
    bn = axes[1].barh(yn, nri_vals, height=0.58, color=TEAL_HEX)
    for rect, v in zip(bn, nri_vals):
        axes[1].text(v + 0.02, rect.get_y() + rect.get_height()/2, f"+{v:.3f}", va="center", fontsize=8.0, fontweight="bold", color=TEAL_HEX)
    axes[1].set_yticks(yn)
    axes[1].set_yticklabels(nri_eps, fontsize=8.0, fontweight="bold")
    axes[1].set_xlim(0, 1.02)
    axes[1].set_xlabel("Continuous NRI vs AHA PREVENT", fontsize=8.5, fontweight="bold")
    axes[1].set_title("B. Reclassification Gain (All Positive)", fontsize=8.8, fontweight="bold", color=KU_BLUE_HEX)
    axes[1].grid(axis="x", linestyle="--", alpha=0.32)

    plt.tight_layout()
    plt.savefig(CHART_DIR / "fig4_benchmark_auroc_nri.png", dpi=300)
    plt.close()

    # --- FIG 5: Subgroup Fairness Audit (All of Us Locked Test Composite CVD) ---
    fig, ax = plt.subplots(figsize=(9.2, 3.55))
    strata = [
        "Age >= 65 yrs (N=1,814)",
        "Male (N=3,090)",
        "Age < 65 yrs (N=5,075)",
        "White (N=4,075)",
        "Hispanic / Latino (N=911)",
        "Female (N=3,720)",
        "Black / African Am. (N=1,276)",
    ]
    p_auc = [0.6065, 0.6384, 0.6445, 0.6473, 0.6536, 0.6648, 0.6699]
    c_auc = [0.6963, 0.6933, 0.6779, 0.6924, 0.7048, 0.6922, 0.6769]
    l_auc = [0.7087, 0.7412, 0.7205, 0.7229, 0.7255, 0.7106, 0.6996]
    ys = np.arange(len(strata))[::-1]
    for yi, p, c, l in zip(ys, p_auc, c_auc, l_auc):
        ax.plot([p, l], [yi, yi], color="#CBD5E1", lw=3.0, zorder=1)
        ax.text(l + 0.005, yi, f"+{l - p:.4f}", va="center", fontsize=8.2, fontweight="bold", color=TEAL_HEX)
    ax.scatter(p_auc, ys, s=75, color=GRAY_HEX, label="AHA PREVENT (2024)", zorder=3)
    ax.scatter(c_auc, ys, s=75, color=TEAL_HEX, marker="^", label="Longitudinal Cox PH", zorder=3)
    ax.scatter(l_auc, ys, s=85, color=KU_BLUE_HEX, marker="s", label="Longitudinal LightGBM (Platt)", zorder=4)
    ax.set_yticks(ys)
    ax.set_yticklabels(strata, fontsize=8.6, fontweight="bold")
    ax.set_xlim(0.585, 0.785)
    ax.set_xlabel("3-Year Composite Total CVD AUROC (Locked Test Split)", fontsize=9.0, fontweight="bold")
    ax.set_title("Consistent Discrimination Gain Across Every Sex, Age, and Racial/Ethnic Stratum", fontsize=9.5, fontweight="bold", color=KU_BLUE_HEX)
    ax.legend(frameon=True, facecolor="white", edgecolor="#E2E8F0", loc="lower left", fontsize=8.0)
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    plt.tight_layout()
    plt.savefig(CHART_DIR / "fig5_subgroup_fairness.png", dpi=300)
    plt.close()

    # --- FIG 6: ARIC 10-Year Adjudicated External Replication ---
    fig, ax = plt.subplots(figsize=(9.2, 3.55))
    a_eps = ["Heart Failure\n(731 Events)", "Acute MI\n(344 Events)", "Ischemic Stroke\n(280 Events)", "Composite Total CVD\n(851 Events)"]
    a_prev = [0.7277, 0.6874, 0.7036, 0.7103]
    a_cox = [0.7621, 0.7014, 0.7168, 0.7158]
    a_notes = ["+0.0345\n(IDI +0.0185)", "+0.0140", "+0.0132", "+0.0055"]
    xa = np.arange(len(a_eps))
    wa = 0.30
    b_ap = ax.bar(xa - wa/2, a_prev, wa, label="AHA PREVENT (2024) [ARIC = Derivation Cohort]", color=GRAY_HEX)
    b_ac = ax.bar(xa + wa/2, a_cox, wa, label="Longitudinal Cox PH (Pre-V4 ARV + eGFR Slope)", color=KU_BLUE_HEX)
    for bar in b_ap:
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.004, f"{bar.get_height():.4f}", ha="center", va="bottom", fontsize=8.0, color=SLATE_HEX, fontweight="bold")
    for idx, bar in enumerate(b_ac):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.004, f"{bar.get_height():.4f}\n{a_notes[idx]}", ha="center", va="bottom", fontsize=7.8, color=TEAL_HEX if idx == 0 else KU_BLUE_HEX, fontweight="bold")
    ax.set_xticks(xa)
    ax.set_xticklabels(a_eps, fontsize=8.8, fontweight="bold")
    ax.set_ylim(0.62, 0.815)
    ax.set_ylabel("10-Year Adjudicated 5-Fold CV AUROC", fontsize=9.0, fontweight="bold")
    ax.set_title("ARIC 10-Year Replication: Longitudinal Cox Outperforms AHA PREVENT on All 4 Endpoints", fontsize=9.5, fontweight="bold", color=KU_BLUE_HEX)
    ax.legend(frameon=False, loc="upper right", fontsize=8.2)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    plt.tight_layout()
    plt.savefig(CHART_DIR / "fig6_aric_10yr.png", dpi=300)
    plt.close()

    print("Generated 6 custom 300-DPI Paper 1 charts in manuscripts/paper1_ku_charts/")


# =============================================================================
# 2. CLONE OFFICIAL KHALIFA UNIVERSITY TEMPLATE & BUILD 14-SLIDE PAPER 1 DECK
# =============================================================================
def delete_slide(prs: Presentation, slide_index: int):
    rId = prs.slides._sldIdLst[slide_index].rId
    prs.part.drop_rel(rId)
    del prs.slides._sldIdLst[slide_index]


def set_slide_title_and_num(slide, title_text: str, page_num: int):
    # Clean Master 1 TITLE_ONLY placeholders: idx=0 is Title, idx=12 is Slide Number
    # Reposition title cleanly to match Slides 2-4 of template (left=0.32, top=0.42, w=9.35, h=0.55)
    for ph in list(slide.placeholders):
        idx = ph.placeholder_format.idx
        if idx == 0:
            ph.left = Inches(0.32)
            ph.top = Inches(0.42)
            ph.width = Inches(9.35)
            ph.height = Inches(0.55)
            tf = ph.text_frame
            tf.clear()
            tf.word_wrap = True
            p = tf.paragraphs[0]
            r = p.add_run()
            r.text = title_text
            r.font.name = "Arial"
            r.font.size = Pt(20)
            r.font.bold = True
            r.font.color.rgb = KU_BLUE
        elif idx == 12:
            tf = ph.text_frame
            tf.clear()
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.RIGHT
            r = p.add_run()
            r.text = str(page_num)
            r.font.name = "Arial"
            r.font.size = Pt(9)
            r.font.color.rgb = MUTED
        elif idx in (10, 11):
            ph.text_frame.clear()


def add_bullets_box(slide, left: float, top: float, width: float, height: float, heading: str | None, items: list[tuple[str, str]], font_pt: float = 11.5, accent=KU_BLUE, bordered: bool = False):
    if bordered:
        bg = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
        bg.fill.solid()
        bg.fill.fore_color.rgb = LIGHT_BG
        bg.line.color.rgb = BORDER
        bg.line.width = Pt(0.8)
        bg.shadow.inherit = False
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(0.06), Inches(height))
        bar.fill.solid()
        bar.fill.fore_color.rgb = accent
        bar.line.fill.background()
        bar.shadow.inherit = False
        pad_l, pad_t = 0.14, 0.08
    else:
        pad_l, pad_t = 0.0, 0.0

    tb = slide.shapes.add_textbox(Inches(left + pad_l), Inches(top + pad_t), Inches(width - pad_l - 0.08), Inches(height - pad_t - 0.06))
    tf = tb.text_frame
    tf.word_wrap = True
    first = True
    if heading:
        p0 = tf.paragraphs[0]
        p0.space_after = Pt(4)
        r0 = p0.add_run()
        r0.text = heading
        r0.font.name = "Arial"
        r0.font.size = Pt(font_pt + 1.0)
        r0.font.bold = True
        r0.font.color.rgb = accent
        first = False

    for lead, body in items:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.space_after = Pt(4)
        r_b = p.add_run()
        r_b.text = "•  "
        r_b.font.name = "Arial"
        r_b.font.size = Pt(font_pt)
        r_b.font.bold = True
        r_b.font.color.rgb = accent
        if lead:
            rl = p.add_run()
            rl.text = lead + " "
            rl.font.name = "Arial"
            rl.font.size = Pt(font_pt)
            rl.font.bold = True
            rl.font.color.rgb = NAVY
        rb = p.add_run()
        rb.text = body
        rb.font.name = "Arial"
        rb.font.size = Pt(font_pt)
        rb.font.color.rgb = CHARCOAL


def add_centered_picture(slide, img_path: Path, top_in: float, height_in: float, max_w: float = 9.35):
    pic = slide.shapes.add_picture(str(img_path), Inches(0.32), Inches(top_in), height=Inches(height_in))
    if pic.width > Inches(max_w):
        ratio = Inches(max_w) / pic.width
        pic.width = Inches(max_w)
        pic.height = int(pic.height * ratio)
    pic.left = int((Inches(10.0) - pic.width) / 2)
    return pic


def add_takeaway_strip(slide, text: str, top_in: float = 4.90, height_in: float = 0.56, accent=TEAL):
    box = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.32), Inches(top_in), Inches(9.36), Inches(height_in))
    box.fill.solid()
    box.fill.fore_color.rgb = LIGHT_BG
    box.line.color.rgb = BORDER
    box.line.width = Pt(0.75)
    box.shadow.inherit = False

    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.32), Inches(top_in), Inches(0.07), Inches(height_in))
    bar.fill.solid()
    bar.fill.fore_color.rgb = accent
    bar.line.fill.background()
    bar.shadow.inherit = False

    tb = slide.shapes.add_textbox(Inches(0.46), Inches(top_in + 0.05), Inches(9.15), Inches(height_in - 0.08))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = text
    r.font.name = "Arial"
    r.font.size = Pt(9.5)
    r.font.bold = True
    r.font.color.rgb = NAVY


def add_styled_table(slide, left: float, top: float, width: float, height: float, headers: list[str], rows: list[list[str]], col_widths: list[float], font_pt: float = 8.5):
    tbl_shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(left), Inches(top), Inches(width), Inches(height))
    tbl = tbl_shape.table
    for j, cw in enumerate(col_widths):
        tbl.columns[j].width = Inches(cw)

    for j, h in enumerate(headers):
        c = tbl.cell(0, j)
        c.fill.solid()
        c.fill.fore_color.rgb = KU_BLUE
        c.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = c.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER
        p.text = h
        p.font.name = "Arial"
        p.font.size = Pt(font_pt)
        p.font.bold = True
        p.font.color.rgb = WHITE

    for i, rdata in enumerate(rows):
        for j, val in enumerate(rdata):
            c = tbl.cell(i + 1, j)
            c.fill.solid()
            c.fill.fore_color.rgb = WHITE if i % 2 == 0 else LIGHT_BG
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = c.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER
            p.text = val
            p.font.name = "Arial"
            p.font.size = Pt(font_pt)
            p.font.bold = (j == 0) or ("Long. LGBM" in val)
            p.font.color.rgb = NAVY if (j == 0 or "Long. LGBM" in val) else CHARCOAL


def build_paper1_presentation():
    prs = Presentation(str(TEMPLATE_PATH))
    ku_master = prs.slide_masters[1]
    layout_content = ku_master.slide_layouts[7]  # Master 1 'TITLE_ONLY' (KU header logo + rule + ku.ac.ae + slide num)
    layout_end = ku_master.slide_layouts[8]      # Master 1 'End' (Official KU blue Thank You slide)

    # 1. Edit existing Slide 1 (Official KU Title Slide Nega) cleanly in-place!
    s1 = list(prs.slides)[0]
    for sh in s1.shapes:
        if not sh.has_text_frame:
            continue
        txt_old = sh.text.strip()
        if "Atherosclerosis" in txt_old:
            sh.left = Inches(0.45)
            sh.top = Inches(1.75)
            sh.width = Inches(9.10)
            sh.height = Inches(1.85)
            tf = sh.text_frame
            tf.clear()
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            r = p.add_run()
            r.text = (
                "Longitudinal Blood Pressure Volatility & Renal Filtration Trajectories:\n"
                "Multi-Organ Target Damage Beyond AHA PREVENT (2024)"
            )
            r.font.name = "Arial"
            r.font.size = Pt(21)
            r.font.bold = True
            r.font.color.rgb = KU_BLUE
            p2 = tf.add_paragraph()
            p2.alignment = PP_ALIGN.CENTER
            p2.space_before = Pt(10)
            r2 = p2.add_run()
            r2.text = "A Dual-Cohort Study in NIH All of Us (N = 70,134) and NHLBI ARIC (N = 6,597)"
            r2.font.name = "Arial"
            r2.font.size = Pt(14)
            r2.font.bold = True
            r2.font.color.rgb = TEAL
        elif "Baizak" in txt_old:
            sh.left = Inches(1.50)
            sh.top = Inches(4.15)
            sh.width = Inches(7.00)
            sh.height = Inches(1.05)
            tf = sh.text_frame
            tf.clear()
            tf.word_wrap = True
            for line, sp in [
                ("Baizak Kudaibergenov, MD  |  ID: 100069385", 0),
                ("Supervisor: Prof. Ahsan Habib Khandoker, PhD", 4),
                ("09 December 2026  |  Paper 1 Manuscript Briefing (Hypertension / Circ: CQO)", 6),
            ]:
                p = tf.paragraphs[0] if sp == 0 else tf.add_paragraph()
                p.alignment = PP_ALIGN.CENTER
                p.space_before = Pt(sp)
                r = p.add_run()
                r.text = line
                r.font.name = "Arial"
                r.font.size = Pt(12 if sp < 6 else 10.5)
                r.font.bold = (sp == 0)
                r.font.color.rgb = MUTED
        elif "Khandoker Lab" in txt_old:
            tf = sh.text_frame
            tf.clear()
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.RIGHT
            r = p.add_run()
            r.text = "Ahsan Khandoker Lab (HEIG)"
            r.font.name = "Arial"
            r.font.size = Pt(14)
            r.font.bold = True
            r.font.color.rgb = MUTED

    # 2. Remove old template slides 2..10 (indices 9 down to 1); we will add our new Slide 2..13 + official End Slide 14!
    for idx in range(len(prs.slides) - 1, 0, -1):
        delete_slide(prs, idx)

    # --- SLIDE 2: CLINICAL BACKGROUND & RESEARCH GAP ---
    s2 = prs.slides.add_slide(layout_content)
    set_slide_title_and_num(s2, "Clinical Motivation & Research Gap", 2)
    add_bullets_box(s2, 0.32, 1.12, 4.55, 3.65, "Why Cross-Sectional Calculators Are Incomplete", [
        ("AHA PREVENT (2024):", "Modernized cardiovascular-kidney-metabolic (CKM) risk estimation by integrating race-free 2021 CKD-EPI eGFR into sex-specific equations."),
        ("Blind to Hemodynamic Volatility:", "Single-visit BP snapshots cannot distinguish stable blood pressure from volatile visit-to-visit SBP oscillations (Rothwell et al., Lancet 2010)."),
        ("Blind to Nephron Loss Velocity:", "Cross-sectional eGFR misses rapid pre-existing renal filtration decline that precedes overt CKD Stage 3+, ESRD, and Heart Failure (Coresh et al., JAMA 2014)."),
        ("Limitations of Prior EHR Studies:", "Frequently limited by single-cohort designs, conflated composite outcomes, or temporal look-ahead leakage."),
    ], font_pt=10.2, accent=KU_BLUE, bordered=True)

    add_bullets_box(s2, 5.10, 1.12, 4.58, 3.65, "Paper 1 Specific Objectives", [
        ("1. Leak-Free Dual-Cohort Harmonization:", "Build strictly pre-landmark longitudinal cohorts across NIH All of Us (N = 70,134 EHR) and NHLBI ARIC (N = 6,597 prospective adjudicated)."),
        ("2. Longitudinal Epidemiology:", "Quantify independent multi-organ hazards of pre-landmark SBP Average Real Variability (ARV) quartiles and baseline-adjusted piecewise 2021 eGFR slope."),
        ("3. Calibrated Clinical Benchmarking:", "Test whether longitudinal models improve discrimination (AUROC/AUPRC), Platt calibration, and reclassification (NRI/IDI) beyond AHA PREVENT (2024)."),
        ("4. Equity & External Replication:", "Verify demographic subgroup fairness across sex, age, and race/ethnicity and replicate externally on ARIC's 10-year adjudicated horizon."),
    ], font_pt=10.2, accent=TEAL, bordered=True)
    add_takeaway_strip(s2, "Core Hypothesis: Strictly pre-landmark BP volatility and 2021 CKD-EPI eGFR trajectories capture systemic vascular-renal injury missed by single-visit AHA PREVENT across EHR and prospective cohorts.", top_in=4.90)

    # --- SLIDE 3: DUAL-COHORT STUDY DESIGN & LEAK-FREE LANDMARKING (CRISP NATIVE VECTOR DIAGRAM) ---
    s3 = prs.slides.add_slide(layout_content)
    set_slide_title_and_num(s3, "Dual-Cohort Study Design & Leak-Free Landmarking", 3)

    def add_diag_box(sl, l, t, w, h, fill_rgb, border_rgb, heading, lines, h_col=NAVY):
        sh = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(l), Inches(t), Inches(w), Inches(h))
        sh.fill.solid(); sh.fill.fore_color.rgb = fill_rgb
        sh.line.color.rgb = border_rgb; sh.line.width = Pt(1.25)
        sh.shadow.inherit = False
        tb = sl.shapes.add_textbox(Inches(l + 0.08), Inches(t + 0.05), Inches(w - 0.16), Inches(h - 0.10))
        tf = tb.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p0 = tf.paragraphs[0]; p0.alignment = PP_ALIGN.CENTER; p0.space_after = Pt(2)
        r0 = p0.add_run(); r0.text = heading; r0.font.name = "Arial"; r0.font.size = Pt(9.5); r0.font.bold = True; r0.font.color.rgb = h_col
        for ln in lines:
            p = tf.add_paragraph(); p.alignment = PP_ALIGN.CENTER; p.space_after = Pt(1)
            r = p.add_run(); r.text = ln; r.font.name = "Arial"; r.font.size = Pt(8.6); r.font.color.rgb = CHARCOAL

    # Landmark Barrier Header & Vertical Divider Line
    tb_bar = s3.shapes.add_textbox(Inches(3.25), Inches(1.00), Inches(3.20), Inches(0.42))
    tf_b = tb_bar.text_frame; tf_b.word_wrap = True
    pb = tf_b.paragraphs[0]; pb.alignment = PP_ALIGN.CENTER
    rb = pb.add_run(); rb.text = "STRICT LANDMARK BARRIER (t = 0)\nZero Future Data Allowed Left of Line"
    rb.font.name = "Arial"; rb.font.size = Pt(8.8); rb.font.bold = True; rb.font.color.rgb = RED

    vline = s3.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(4.82), Inches(1.44), Inches(0.045), Inches(2.58))
    vline.fill.solid(); vline.fill.fore_color.rgb = RED; vline.line.fill.background(); vline.shadow.inherit = False

    # Row 1: NIH All of Us
    add_diag_box(s3, 0.32, 1.48, 1.65, 1.15, RGBColor(0xEF, 0xF6, 0xFF), KU_BLUE, "NIH All of Us\n(Registered Tier)", ["EHR Cohort", "N = 70,134 HTN"], h_col=KU_BLUE)
    add_diag_box(s3, 2.06, 1.48, 2.68, 1.15, RGBColor(0xDB, 0xEA, 0xFE), KU_BLUE, "Pre-Landmark Window (<= t0)", ["[-365d to +730d post-HTN Dx]", ">=2 BP days & >=2 Creatinine days", "SBP ARV, 2021 eGFR slope, ATC Rx"], h_col=NAVY)
    add_diag_box(s3, 4.95, 1.48, 4.73, 1.15, RGBColor(0xCC, 0xFB, 0xF1), TEAL, "Post-Landmark Follow-Up (Median 5.8 yrs [2.9-9.9])", ["7 Separated Endpoints (Prevalent Excluded Per Endpoint)", "Patient-Level Split: 70% Train (49,093) | 15% Val (10,520) | 15% Test (10,521)", "Natural Population Prevalence Preserved (Zero Oversampling)"], h_col=TEAL)

    # Row 2: NHLBI ARIC
    add_diag_box(s3, 0.32, 2.78, 1.65, 1.15, RGBColor(0xF0, 0xFD, 0xFA), TEAL, "NHLBI ARIC\n(Main Study)", ["Prospective Cohort", "N = 6,597 HTN"], h_col=TEAL)
    add_diag_box(s3, 2.06, 2.78, 2.68, 1.15, RGBColor(0xDB, 0xEA, 0xFE), KU_BLUE, "Visits 1 to 4 (1987-1998)", ["4 Triennial Exams -> Landmark V4", ">=2 BP exams & >=2 calibrated Cr", "Identical SBP ARV & 2021 eGFR slope"], h_col=NAVY)
    add_diag_box(s3, 4.95, 2.78, 4.73, 1.15, RGBColor(0xFE, 0xF3, 0xC7), RGBColor(0xD9, 0x77, 0x06), "Post-V4 Adjudicated Follow-Up (Median 18.8 yrs [11.8-20.9])", ["Committee-Adjudicated Composite CVD, HF, Acute MI & Ischemic Stroke", "5-Fold Cross-Validation on 10-Year AHA PREVENT Native Horizon", "Strict External Validation Across Era & Sampling Cadence"], h_col=NAVY)

    # Audit Bar
    add_diag_box(s3, 0.32, 4.08, 9.36, 0.66, LIGHT_BG, BORDER, "6 / 6 Automated Leakage & Data Hygiene Assertions PASSED", ["max(meas_day) = 0   |   max(drug_day) = 0   |   min(time_to_event) > 0   |   Zero Constant Cols   |   Distinct Endpoints   |   Zero Split Overlap"], h_col=KU_BLUE)

    add_takeaway_strip(s3, "Reporting & Governance Compliance: Adheres to RECORD (STROBE-EHR) & TRIPOD+AI; 100% NIH All of Us DUCC/DSD (<20 cell suppression) and NHLBI BioLINCC RMDA read-only compliant.", top_in=4.90, accent=KU_BLUE)

    # --- SLIDE 4: EHR DATA QUALITY AUDIT, UNIT HARMONIZATION & SEPARATED ENDPOINTS ---
    s4 = prs.slides.add_slide(layout_content)
    set_slide_title_and_num(s4, "EHR Data Quality Audit & Outcome Separation", 4)
    add_bullets_box(s4, 0.32, 1.12, 4.55, 3.65, "Real-World OMOP Traps Caught & Resolved", [
        ("Hemoglobin Unit Fix (LOINC 718-7):", "Live pre-extraction audit detected ~6.7M hemoglobin rows stored in g/L (40-220) despite 'g/dL' tags; dividing >=40 by 10 recovered 88.9% valid coverage."),
        ("Strict Lab Unit Whitelisting:", "Excluded mismapped units across creatinine, HbA1c, lipids, UACR, potassium, sodium, and heart rate (17.76M clean pre-landmark lab rows retained)."),
        ("Real ATC Drugs & PPI Smoking:", "Extracted 1.74M real ATC pharmacotherapy exposures strictly <= landmark; fixed PPI smoking source concepts (1585857/1585860) with skip-logic -> 96.6% coverage."),
        ("Uniform Trajectory Formulas:", "Computed race-free 2021 CKD-EPI eGFR and daily-averaged visit-to-visit SBP ARV identically across All of Us and ARIC."),
    ], font_pt=10.0, accent=RED, bordered=True)

    add_bullets_box(s4, 5.10, 1.12, 4.58, 3.65, "7 Strictly Separated Target-Organ Endpoints", [
        ("Composite Total CVD (PREVENT-Matched):", "First incident Heart Failure, Acute MI, Ischemic Stroke, or Hemorrhagic Stroke (excluding any prevalent CVD)."),
        ("CKD Stage 3+ (SNOMED 46271022):", "Separated from ESRD; prevalent CKD excluded."),
        ("ESRD (Corrected SNOMED 193782):", "Fixed prior concept bug (443614 was CKD Stage 1)."),
        ("Heart Failure (316139) & Acute MI (4329847):", "Independently adjudicated in ARIC; separated in AoU."),
        ("Ischemic (443454) vs Hemorrhagic Stroke (439847/376713):", "Separated cerebrovascular subtypes to avoid masking distinct hemodynamic risks."),
    ], font_pt=10.0, accent=KU_BLUE, bordered=True)
    add_takeaway_strip(s4, "Zero Synthetic Variables: Every covariate, lab, drug class, and endpoint is verified from real OMOP / ARIC clinical records with zero constant or duplicated columns.", top_in=4.90, accent=TEAL)

    # --- SLIDE 5: DUAL-COHORT BASELINE CHARACTERISTICS (TABLE 1) ---
    s5 = prs.slides.add_slide(layout_content)
    set_slide_title_and_num(s5, "Baseline Characteristics at Landmark (Table 1)", 5)
    t1_rows = [
        ["Age at landmark, years (mean +/- SD)", "56.7 +/- 12.8", "63.7 +/- 5.7"],
        ["Female sex / Black race / Hispanic ethnicity", "53.4% / 19.6% / 13.3%", "55.3% / 27.4% / --"],
        ["Post-landmark follow-up, years (median [IQR])", "5.8 [2.9, 9.9]", "18.8 [11.8, 20.9]"],
        ["Latest pre-landmark SBP / DBP / PP, mmHg", "130.9 / 78.1 / 52.7", "134.7 / 73.0 / 61.7"],
        ["Pre-landmark SBP ARV, mmHg (median [IQR])", "12.5 [9.8, 16.0] (12 BP days)", "12.0 [8.0, 17.3] (Visits 1-4)"],
        ["2021 CKD-EPI eGFR, mL/min/1.73m2 (mean +/- SD)", "85.2 +/- 21.5", "85.8 +/- 17.0"],
        ["Pre-landmark eGFR slope, mL/min/yr (median [IQR])", "-0.9 [-5.4, 2.8]", "-1.5 [-2.6, -0.8]"],
        ["Baseline CKD (eGFR < 60) / Diabetes mellitus", "10.9% / 30.2%", "8.3% / 22.4%"],
        ["Baseline CAD / Atrial Fibrillation / Current Smoker", "16.5% / 6.9% / 13.7%", "12.7% / 3.9% / 13.7%"],
        ["Active Anti-HTN (>=1 class) / Active Statin", "58.3% / 32.9%", "72.8% / 15.0%"],
    ]
    add_styled_table(s5, 0.32, 1.08, 9.36, 3.70, ["Characteristic at Landmark", "NIH All of Us (N = 70,134)", "NHLBI ARIC Visit 4 (N = 6,597)"], t1_rows, [4.06, 2.75, 2.55], font_pt=8.8)
    add_takeaway_strip(s5, "Cross-Cohort Alignment: Despite differing eras and sampling cadences, median SBP ARV (12.5 vs 12.0 mmHg) and baseline 2021 eGFR (85.2 vs 85.8) align remarkably across both cohorts.", top_in=4.90, accent=KU_BLUE)

    # --- SLIDE 6: SBP ARV QUARTILES DOSE-RESPONSE ---
    s6 = prs.slides.add_slide(layout_content)
    set_slide_title_and_num(s6, "Pre-Landmark SBP Volatility Predicts Every Target Organ", 6)
    add_centered_picture(s6, CHART_DIR / "fig2_sbp_arv_quartiles.png", top_in=1.08, height_in=3.70)
    add_takeaway_strip(s6, "Independent of Mean SBP & Pulse Pressure: Q4 SBP ARV (>=16.0 vs <9.8 mmHg) raises hazard +18% to +22% in AoU (CVD p=3.9e-13); replicates in ARIC for HF (Q4 aHR 1.137, p=0.034; continuous CVD p=0.010, HF p=0.00057).", top_in=4.90, accent=RED)

    # --- SLIDE 7: PIECEWISE eGFR SLOPE & BASELINE-CONDITIONING INSIGHT ---
    s7 = prs.slides.add_slide(layout_content)
    set_slide_title_and_num(s7, "Rapid Pre-Landmark eGFR Decline Across Both Cohorts", 7)
    add_centered_picture(s7, CHART_DIR / "fig3_egfr_slope_dual.png", top_in=1.08, height_in=3.70)
    add_takeaway_strip(s7, "Methodological Insight: Conditioning piecewise slope on STARTING baseline eGFR (first pre-landmark reading) resolves endpoint-conditioning bias — rapid decline independently drives CKD (1.553), ESRD (1.476), HF (1.160 AoU; 1.435 ARIC) & CVD (1.150 AoU; 1.347 ARIC).", top_in=4.90, accent=TEAL)

    # --- SLIDE 8: MODELING, PLATT CALIBRATION & TRIPOD+AI STRATEGY ---
    s8 = prs.slides.add_slide(layout_content)
    set_slide_title_and_num(s8, "Modeling, Platt Calibration & Validation Protocol", 8)
    add_bullets_box(s8, 0.32, 1.12, 4.55, 3.65, "Head-to-Head Model Hierarchy", [
        ("1. AHA PREVENT (2024) Baseline:", "Exact sex-specific Base Total CVD equations (Khan et al., Circulation 2024) using cross-sectional age, SBP, lipids, 2021 eGFR, diabetes, smoking, anti-HTN & statin Rx, recalibrated on train to the 3-yr / 10-yr horizon."),
        ("2. Static LightGBM (Platt-Calibrated):", "Single-timepoint latest pre-landmark labs, comorbidities, and active Rx — isolates ML nonlinearity without trajectory features."),
        ("3. Longitudinal LightGBM & Cox PH:", "Adds pre-landmark SBP/DBP ARV, SD, mean, pulse pressure, baseline-adjusted 2021 eGFR slope, eGFR nadir, and visit frequency."),
    ], font_pt=10.0, accent=KU_BLUE, bordered=True)

    add_bullets_box(s8, 5.10, 1.12, 4.58, 3.65, "Calibration Fix & TRIPOD+AI Metrics", [
        ("Platt Scaling Over Isotonic Regression:", "Isotonic regression collapsed calibration slopes to 0.42-0.75 on rare (<2%) outcomes (ESRD, Stroke). Validation-fit Platt (logit) scaling restored near-unity slopes (0.915-1.047) across all 7 endpoints."),
        ("Discrimination & Inference:", "500-resample paired bootstrap AUROC 95% CIs & p-values vs. AHA PREVENT, plus AUPRC and Brier score."),
        ("Clinical Utility & Reclassification:", "Continuous Net Reclassification Improvement (NRI), Integrated Discrimination Improvement (IDI; Pencina et al.), and Decision Curve Analysis (Vickers & Elkin)."),
    ], font_pt=10.0, accent=TEAL, bordered=True)
    add_takeaway_strip(s8, "Zero Data Leakage: All imputation medians, scalers, and Platt calibration parameters are fit strictly on Train (N=49,093) / Val (N=10,520); Test (N=10,521) remains completely untouched.", top_in=4.90, accent=KU_BLUE)

    # --- SLIDE 9: PRIMARY BENCHMARK RESULTS (AUROC + CONTINUOUS NRI) ---
    s9 = prs.slides.add_slide(layout_content)
    set_slide_title_and_num(s9, "Multi-Organ Risk Prediction Beyond AHA PREVENT (All of Us)", 9)
    add_centered_picture(s9, CHART_DIR / "fig4_benchmark_auroc_nri.png", top_in=1.08, height_in=3.70)
    add_takeaway_strip(s9, "Locked Test Split (N=10,521): Platt-calibrated Longitudinal LightGBM significantly beats AHA PREVENT on Composite CVD (+0.075), CKD (+0.163), ESRD (+0.130), HF (+0.087), and Acute MI (+0.121) [all p=0.002], with positive NRI on every endpoint.", top_in=4.90, accent=KU_BLUE)

    # --- SLIDE 10: COMPLETE CALIBRATION & RECLASSIFICATION TABLE (TABLE 2) ---
    s10 = prs.slides.add_slide(layout_content)
    set_slide_title_and_num(s10, "Discrimination, Calibration & Reclassification (Locked Test)", 10)
    t2_rows = [
        ["Composite CVD (6,889/584)", "AHA PREVENT", "0.6501 (0.627-0.673)", "Ref", "0.156", "0.0757", "1.117", "Ref", "Ref"],
        ["", "Long. LGBM (Platt)", "0.7249 (0.705-0.749)", "+0.0749 (0.002)", "0.219", "0.0727", "1.047", "+0.398", "+0.0369"],
        ["CKD Stage 3+ (7,232/475)", "AHA PREVENT", "0.6758 (0.651-0.700)", "Ref", "0.140", "0.0596", "0.958", "Ref", "Ref"],
        ["", "Long. LGBM (Platt)", "0.8391 (0.819-0.855)", "+0.1634 (0.002)", "0.323", "0.0517", "1.039", "+0.836", "+0.1294"],
        ["ESRD (7,782/69)", "AHA PREVENT", "0.7661 (0.707-0.823)", "Ref", "0.137", "0.0084", "1.011", "Ref", "Ref"],
        ["", "Long. LGBM (Platt)", "0.8961 (0.846-0.932)", "+0.1300 (0.002)", "0.270", "0.0073", "0.915", "+0.728", "+0.1342"],
        ["Heart Failure (7,396/401)", "AHA PREVENT", "0.6731 (0.648-0.699)", "Ref", "0.110", "0.0502", "1.105", "Ref", "Ref"],
        ["", "Long. LGBM (Platt)", "0.7597 (0.733-0.787)", "+0.0866 (0.002)", "0.185", "0.0479", "0.985", "+0.549", "+0.0450"],
        ["Acute MI (7,548/235)", "AHA PREVENT", "0.6269 (0.590-0.666)", "Ref", "0.063", "0.0299", "0.823", "Ref", "Ref"],
        ["", "Long. LGBM (Platt)", "0.7480 (0.714-0.783)", "+0.1211 (0.002)", "0.103", "0.0291", "1.030", "+0.524", "+0.0266"],
        ["Ischemic Stroke (7,673/153)", "LGBM vs PREV", "0.6772 vs 0.6486", "+0.0286 (0.268)", "0.045", "0.0194", "0.971", "+0.269", "+0.0065"],
        ["Hem. Stroke (7,822/69)", "LGBM vs PREV", "0.6754 vs 0.6145", "+0.0609 (0.092)", "0.046", "0.0087", "0.935", "+0.266", "+0.0043"],
    ]
    add_styled_table(
        s10, 0.25, 1.02, 9.50, 3.68,
        ["3-Yr Endpoint (N/Ev)", "Model", "AUROC (95% CI)", "dAUC (p)", "AUPRC", "Brier", "CalSlp", "NRI", "IDI"],
        t2_rows,
        [1.86, 1.24, 1.56, 1.15, 0.68, 0.72, 0.72, 0.77, 0.80],
        font_pt=7.4,
    )
    add_takeaway_strip(s10, "Calibration Highlight: Validation-fit Platt scaling kept calibration slopes tightly centered near 1.0 (0.915-1.047) while reducing Brier score across every major cardiovascular and renal endpoint.", top_in=4.95, height_in=0.50, accent=TEAL)

    # --- SLIDE 11: SUBGROUP FAIRNESS AUDIT ---
    s11 = prs.slides.add_slide(layout_content)
    set_slide_title_and_num(s11, "Subgroup Fairness Across Sex, Age & Race/Ethnicity", 11)
    add_centered_picture(s11, CHART_DIR / "fig5_subgroup_fairness.png", top_in=1.10, height_in=3.65)
    add_takeaway_strip(s11, "Equitable Gains (TRIPOD+AI): Longitudinal modeling improved AUROC in ALL 7 demographic strata — delivering the largest uplift in adults >=65 yrs (+0.1022) where static PREVENT degrades most.", top_in=4.90, accent=KU_BLUE)

    # --- SLIDE 12: PROSPECTIVE EXTERNAL REPLICATION IN NHLBI ARIC ---
    s12 = prs.slides.add_slide(layout_content)
    set_slide_title_and_num(s12, "External Replication in NHLBI ARIC (10-Year Adjudicated Horizon)", 12)
    add_centered_picture(s12, CHART_DIR / "fig6_aric_10yr.png", top_in=1.10, height_in=3.65)
    add_takeaway_strip(s12, "Strictest Possible External Test: Even though ARIC was one of AHA PREVENT's original derivation cohorts, adding pre-V4 BP volatility & eGFR slope outperformed PREVENT across all 4 adjudicated endpoints (led by HF +0.0345, IDI +0.0185).", top_in=4.90, accent=TEAL)

    # --- SLIDE 13: CLINICAL IMPLICATIONS, LIMITATIONS & SUBMISSION READINESS ---
    s13 = prs.slides.add_slide(layout_content)
    set_slide_title_and_num(s13, "Clinical Translation, Limitations & Submission Status", 13)
    add_bullets_box(s13, 0.32, 1.12, 4.55, 3.65, "Clinical Impact & Methodological Strengths", [
        ("Actionable EHR Biomarkers:", "Routine visit-to-visit SBP ARV and baseline-adjusted 2021 CKD-EPI eGFR slope are already present in standard EHRs at zero added assay cost."),
        ("Dual-Cohort Scale & Diversity:", "76,731 hypertensive adults spanning modern diverse EHRs (All of Us: 19.6% Black, 13.3% Hispanic) and 18.8-yr adjudicated ARIC follow-up."),
        ("Strict Leak-Free Rigor:", "6/6 automated leakage assertions passed; Platt calibration solved rare-event calibration collapse."),
        ("Full Reporting Compliance:", "Adheres to RECORD (STROBE-EHR) and TRIPOD+AI checklists; 12 DOI-verified citations."),
    ], font_pt=10.0, accent=TEAL, bordered=True)

    add_bullets_box(s13, 5.10, 1.12, 4.58, 3.65, "Transparent Limitations & Next Steps", [
        ("Registered Tier Constraints:", "Random 1-365 day date shifting and absence of ZIP3 social deprivation index (SDI) in AoU Registered Tier."),
        ("EHR Coding vs Adjudication:", "AoU relies on SNOMED/ICD coding rather than committee adjudication — mitigated directly by ARIC adjudicated replication."),
        ("Real-World UACR Under-Testing:", "UACR coverage was 16.0% pre-landmark, reflecting clinical guideline testing gaps."),
        ("Submission Readiness:", "Complete Paper 1 Word (.docx), LaTeX (.tex), verified BibTeX, Tables 1-4 + Table S1, and 300-DPI figures ready for target submission to Hypertension / Circulation: CQO."),
    ], font_pt=10.0, accent=KU_BLUE, bordered=True)
    add_takeaway_strip(s13, "Key Conclusion: Pre-landmark BP volatility and 2021 CKD-EPI eGFR decline capture systemic vascular-renal injury missed by single-timepoint calculators and significantly improve multi-organ risk stratification beyond AHA PREVENT (2024).", top_in=4.90, accent=KU_BLUE)

    # --- SLIDE 14: OFFICIAL KHALIFA UNIVERSITY CLOSING "THANK YOU" SLIDE ---
    prs.slides.add_slide(layout_end)

    prs.save(OUT_PPTX)
    print(f"Wrote 14-slide KU-branded Paper 1 presentation: {OUT_PPTX}")

    # Render to temporary PDF via PowerPoint COM for full visual QA
    ps = f"""
$ppt = New-Object -ComObject PowerPoint.Application
$pres = $ppt.Presentations.Open('{(Path.cwd() / OUT_PPTX).resolve()}', $true, $false, $false)
$pres.SaveAs('{PREVIEW_PDF}', 32)
$pres.Close()
$ppt.Quit()
"""
    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=40)
    print("Preview PDF export rc:", res.returncode, "exists:", PREVIEW_PDF.exists())


def main():
    generate_paper1_charts()
    build_paper1_presentation()


if __name__ == "__main__":
    main()

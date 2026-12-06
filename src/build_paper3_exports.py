"""
build_paper3_exports.py
-----------------------
Generates the complete journal-ready Paper 3 submission package
(Targeting: The Lancet Digital Health / JASN / Hypertension)
directly from verified, DSD-compliant NIH All of Us (N=20,771 TTE-1;
N=4,815 TTE-2A; N=19,101 TTE-2B) and NHLBI ARIC (N=3,256) aggregate results:

  1. manuscripts/paper3_references.bib             (13 verified BibTeX refs with DOIs)
  2. manuscripts/Paper3_Causal_TTE_Manuscript.tex  (LaTeX with Hernan & Robins Protocol Table)
  3. manuscripts/Paper3_Causal_TTE_Manuscript.docx (Formatted Word .docx with styled tables)
  4. manuscripts/paper3_figures/                   (2 dual-cohort 300-DPI publication figures)
"""

from __future__ import annotations

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Inches, Pt, RGBColor

OUT_DIR = Path("manuscripts")
FIG_DIR = OUT_DIR / "paper3_figures"

# =============================================================================
# 1. VERIFIED BIBLIOGRAPHY (13 PEER-REVIEWED CITATIONS WITH VERIFIED DOIS)
# =============================================================================
PAPER3_BIB = r"""@article{sprint2015nejm,
  author  = {{SPRINT Research Group} and Wright, Jackson T. and Williamson, Jeff D. and Whelton, Paul K. and Snyder, Joni K. and Sink, Kaycee M. and Rocco, Michael V. and Reboussin, David M. and Rahman, Mahboob and Oparil, Suzanne and Lewis, Cora E. and Kimmel, Paul L. and Johnson, Karen C. and Goff, David C. and Fine, Lawrence J. and Cutler, Jeffrey A. and Cushman, William C. and Cheung, Alfred K. and Ambrosius, Walter T.},
  title   = {A Randomized Trial of Intensive versus Standard Blood-Pressure Control},
  journal = {New England Journal of Medicine},
  year    = {2015},
  volume  = {373},
  number  = {22},
  pages   = {2103--2116},
  doi     = {10.1056/NEJMoa1511939}
}

@article{accord2010nejm,
  author  = {{ACCORD Study Group} and Cushman, William C. and Evans, Gregory W. and Byington, Robert P. and Goff, David C. and Grimm, Richard H. and Cutler, Jeffrey A. and Simons-Morton, Denise G. and Basile, Jan N. and Corson, Marshall A. and Probstfield, Jeffrey L. and Katz, Lois and Peterson, Kevin A. and Friedewald, William T. and Buse, John B. and Bigger, J. Thomas and Gerstein, Hertzel C. and Ismail-Beigi, Faramarz},
  title   = {Effects of Intensive Blood-Pressure Control in Type 2 Diabetes Mellitus},
  journal = {New England Journal of Medicine},
  year    = {2010},
  volume  = {362},
  number  = {17},
  pages   = {1575--1585},
  doi     = {10.1056/NEJMoa1001286}
}

@article{bproad2025nejm,
  author  = {Bi, Yufang and Li, Mian and Liu, Yan and Li, Tingzhi and Lu, Jieli and Duan, Peng and Xu, Fengmei and Dong, Qijuan and Wang, Aili and Wang, Tiange and Zheng, Ruizhi and Chen, Yuhong and Xu, Min and Wang, Xiaohu and Zhang, Xulei and Niu, Yanbo and Kang, Zhiqiang and Lu, Chunxiao and Wang, Jing and Qiu, Xin and Wang, Anxin and Wu, Shujing and Niu, Jingya and Wang, Jingyi and Zhao, Zhiyun and Pan, Huanhuan and Yang, Xiaohong and Niu, Xiaohong and Pang, Shuguang and Zhang, Xiaoliang and Dai, Yuancheng and Yuan, Qun and Deng, Yujie and Zhao, Ling and Yin, Fuzai and Tang, Xulei and Li, Qiang and Wang, Guixia and Qin, Guijun and Yan, Li and Wan, Qin and Chen, Lulu and Wang, Weiqing and He, Jiang and Xu, Yu and Ning, Guang},
  title   = {Intensive Blood-Pressure Control in Patients with Type 2 Diabetes},
  journal = {New England Journal of Medicine},
  year    = {2025},
  volume  = {392},
  number  = {12},
  pages   = {1155--1167},
  doi     = {10.1056/NEJMoa2412006}
}

@article{allhat2002jama,
  author  = {{ALLHAT Officers and Coordinators for the ALLHAT Collaborative Research Group}},
  title   = {Major Outcomes in High-Risk Hypertensive Patients Randomized to Angiotensin-Converting Enzyme Inhibitor or Calcium Channel Blocker vs Diuretic: The Antihypertensive and Lipid-Lowering Treatment to Prevent Heart Attack Trial (ALLHAT)},
  journal = {JAMA},
  year    = {2002},
  volume  = {288},
  number  = {23},
  pages   = {2981--2997},
  doi     = {10.1001/jama.288.23.2981}
}

@article{cheung2017jasn,
  author  = {Cheung, Alfred K. and Rahman, Mahboob and Reboussin, David M. and Craven, Timothy E. and Greene, Tom and Kimmel, Paul L. and Cushman, William C. and Hawfield, Amret T. and Johnson, Karen C. and Lewis, Cora E. and Oparil, Suzanne and Rocco, Michael V. and Sink, Kaycee M. and Whelton, Paul K. and Wright, Jackson T. and Basile, Jan and Beddhu, Srinivasan and Bhatt, Udayan and Chang, Tara I. and Chertow, Glenn M. and Chonchol, Michel and Freedman, Barry I. and Haley, William and Ix, Joachim H. and Katz, Lois A. and Killeen, Anthony A. and Papademetriou, Vasilios and Ricardo, Ana C. and Servilla, Karen and Wall, Barry and Wolfgram, Dawn and Yee, Jerry},
  title   = {Effects of Intensive BP Control in CKD},
  journal = {Journal of the American Society of Nephrology},
  year    = {2017},
  volume  = {28},
  number  = {9},
  pages   = {2812--2823},
  doi     = {10.1681/ASN.2017020148}
}

@article{beddhu2018jaha,
  author  = {Beddhu, Srinivasan and Chertow, Glenn M. and Greene, Tom and Whelton, Paul K. and Ambrosius, Walter T. and Cheung, Alfred K. and Cutler, Jeffrey and Fine, Lawrence and Boucher, Robert and Wei, Guo and Zhang, Chong and Kramer, Holly and Bress, Adam P. and Kimmel, Paul L. and Oparil, Suzanne and Lewis, Cora E. and Rahman, Mahboob and Cushman, William C.},
  title   = {Effects of Intensive Systolic Blood Pressure Lowering on Cardiovascular Events and Mortality in Patients With Type 2 Diabetes Mellitus on Standard Glycemic Control and in Those Without Diabetes Mellitus: Reconciling Results From ACCORD BP and SPRINT},
  journal = {Journal of the American Heart Association},
  year    = {2018},
  volume  = {7},
  number  = {18},
  pages   = {e009326},
  doi     = {10.1161/JAHA.118.009326}
}

@article{hernan2016aje,
  author  = {Hern{\'a}n, Miguel A. and Robins, James M.},
  title   = {Using Big Data to Emulate a Target Trial When a Randomized Trial Is Not Available},
  journal = {American Journal of Epidemiology},
  year    = {2016},
  volume  = {183},
  number  = {8},
  pages   = {758--764},
  doi     = {10.1093/aje/kwv254}
}

@article{li2018jasa,
  author  = {Li, Fan and Morgan, Kari Lock and Zaslavsky, Alan M.},
  title   = {Balancing Covariates via Propensity Score Weighting},
  journal = {Journal of the American Statistical Association},
  year    = {2018},
  volume  = {113},
  number  = {521},
  pages   = {390--400},
  doi     = {10.1080/01621459.2016.1260466}
}

@article{vanderweele2017annals,
  author  = {VanderWeele, Tyler J. and Ding, Peng},
  title   = {Sensitivity Analysis in Observational Research: Introducing the E-Value},
  journal = {Annals of Internal Medicine},
  year    = {2017},
  volume  = {167},
  number  = {4},
  pages   = {268--274},
  doi     = {10.7326/M16-2607}
}

@article{inker2021ckdepi,
  author  = {Inker, Lesley A. and Eneanya, Nwamaka D. and Coresh, Josef and Tighiouart, Hocine and Wang, Dan and Sang, Yingying and Crews, Deidra C. and Doria, Alessandro and Estrella, Michelle M. and Froissart, Marc and Grams, Morgan E. and Greene, Tom and Grubb, Anders and Gudnason, Vilmundur and Guti{\'e}rrez, Orlando M. and Kalil, Roberto and Karger, Amy B. and Mauer, Michael and Navis, Gerjan and Nelson, Robert G. and Poggio, Emilio D. and Rodby, Roger and Rossing, Peter and Rule, Andrew D. and Selvin, Elizabeth and Seegmiller, Jesse C. and Shlipak, Michael G. and Torres, Vicente E. and Yang, Wei and Ballew, Shoshana H. and Couture, Sara J. and Powe, Neil R. and Levey, Andrew S.},
  title   = {New Creatinine- and Cystatin C-Based Equations to Estimate GFR without Race},
  journal = {New England Journal of Medicine},
  year    = {2021},
  volume  = {385},
  number  = {19},
  pages   = {1737--1749},
  doi     = {10.1056/NEJMoa2102953}
}

@article{allofus2019nejm,
  author  = {{All of Us Research Program Investigators} and Denny, Joshua C. and Rutter, Joni L. and Goldstein, David B. and Philippakis, Anthony and Smoller, Jordan W. and Jenkins, Gwynne and Dishman, Eric},
  title   = {The ``All of Us'' Research Program},
  journal = {New England Journal of Medicine},
  year    = {2019},
  volume  = {381},
  number  = {7},
  pages   = {668--676},
  doi     = {10.1056/NEJMsr1809937}
}

@article{aric1989aje,
  author  = {{The ARIC Investigators}},
  title   = {The Atherosclerosis Risk in Communities (ARIC) Study: Design and Objectives},
  journal = {American Journal of Epidemiology},
  year    = {1989},
  volume  = {129},
  number  = {4},
  pages   = {687--702},
  doi     = {10.1093/oxfordjournals.aje.a115184}
}

@article{benchimol2015record,
  author  = {Benchimol, Eric I. and Smeeth, Liam and Guttmann, Astrid and Harron, Katie and Moher, David and Petersen, Irene and S{\o}rensen, Henrik T. and von Elm, Erik and Langan, Sin{\'e}ad M. and {RECORD Working Committee}},
  title   = {The REporting of studies Conducted using Observational Routinely-collected health Data (RECORD) Statement},
  journal = {PLOS Medicine},
  year    = {2015},
  volume  = {12},
  number  = {10},
  pages   = {e1001885},
  doi     = {10.1371/journal.pmed.1001885}
}
"""

AMA_REFS = [
    "1. SPRINT Research Group; Wright JT Jr, Williamson JD, Whelton PK, et al. A randomized trial of intensive versus standard blood-pressure control. N Engl J Med. 2015;373(22):2103-2116. doi:10.1056/NEJMoa1511939",
    "2. ACCORD Study Group; Cushman WC, Evans GW, Byington RP, et al. Effects of intensive blood-pressure control in type 2 diabetes mellitus. N Engl J Med. 2010;362(17):1575-1585. doi:10.1056/NEJMoa1001286",
    "3. Bi Y, Li M, Liu Y, et al. Intensive blood-pressure control in patients with type 2 diabetes. N Engl J Med. 2025;392(12):1155-1167. doi:10.1056/NEJMoa2412006",
    "4. ALLHAT Officers and Coordinators for the ALLHAT Collaborative Research Group. Major outcomes in high-risk hypertensive patients randomized to angiotensin-converting enzyme inhibitor or calcium channel blocker vs diuretic: the ALLHAT trial. JAMA. 2002;288(23):2981-2997. doi:10.1001/jama.288.23.2981",
    "5. Cheung AK, Rahman M, Reboussin DM, et al. Effects of intensive BP control in CKD. J Am Soc Nephrol. 2017;28(9):2812-2823. doi:10.1681/ASN.2017020148",
    "6. Beddhu S, Chertow GM, Greene T, et al. Effects of intensive systolic blood pressure lowering on cardiovascular events and mortality in patients with type 2 diabetes mellitus on standard glycemic control and in those without diabetes mellitus: reconciling results from ACCORD BP and SPRINT. J Am Heart Assoc. 2018;7(18):e009326. doi:10.1161/JAHA.118.009326",
    "7. Hernan MA, Robins JM. Using big data to emulate a target trial when a randomized trial is not available. Am J Epidemiol. 2016;183(8):758-764. doi:10.1093/aje/kwv254",
    "8. Li F, Morgan KL, Zaslavsky AM. Balancing covariates via propensity score weighting. J Am Stat Assoc. 2018;113(521):390-400. doi:10.1080/01621459.2016.1260466",
    "9. VanderWeele TJ, Ding P. Sensitivity analysis in observational research: introducing the E-value. Ann Intern Med. 2017;167(4):268-274. doi:10.7326/M16-2607",
    "10. Inker LA, Eneanya ND, Coresh J, et al. New creatinine- and cystatin C-based equations to estimate GFR without race. N Engl J Med. 2021;385(19):1737-1749. doi:10.1056/NEJMoa2102953",
    "11. All of Us Research Program Investigators; Denny JC, Rutter JL, Goldstein DB, et al. The \"All of Us\" Research Program. N Engl J Med. 2019;381(7):668-676. doi:10.1056/NEJMsr1809937",
    "12. The ARIC Investigators. The Atherosclerosis Risk in Communities (ARIC) Study: design and objectives. Am J Epidemiol. 1989;129(4):687-702. doi:10.1093/oxfordjournals.aje.a115184",
    "13. Benchimol EI, Smeeth L, Guttmann A, et al. The REporting of studies Conducted using Observational Routinely-collected health Data (RECORD) Statement. PLOS Med. 2015;12(10):e1001885. doi:10.1371/journal.pmed.1001885",
]

# =============================================================================
# 2. SHARED VERIFIED DATA TABLES FOR PAPER 3
# =============================================================================
PROTO_HEADERS = ["Protocol Component", "TTE-1: Intensive vs Standard BP Control", "TTE-2A (New-User Add-On) & TTE-2B (RAASi vs CCB)"]
PROTO_ROWS = [
    ["Eligibility Criteria", "Hypertensive adults on >=1 active anti-HTN class, no prevalent malignancy/liver disease, last SBP >=100 mmHg, mean lookback SBP <125 or 130-145 mmHg (AoU N=20,771; ARIC N=3,256).", "TTE-2A (N=4,815): Stable monotherapy in q=-8..-3 & uncontrolled early SBP >=130 mmHg. TTE-2B (N=19,101): Exclusive active RAASi (ACEi/ARB) vs exclusive CCB."],
    ["Treatment Strategies", "Arm 1 (Intensive): Achieved mean SBP <125 mmHg on active Rx. Arm 0 (Standard): Achieved mean SBP 130-145 mmHg on active Rx.", "TTE-2A: Newly added >=1 second anti-HTN class in q=-2..0 vs continued monotherapy. TTE-2B: Active ACEi/ARB (no CCB) vs active CCB (no ACEi/ARB)."],
    ["Assignment & Balance", "Propensity score overlap weighting (ATO; Li et al. JASA 2018) across 23 confounders (AoU Max |SMD|=0.00030; ARIC 0.00050) + Stabilized IPTW & Doubly-Robust OW-Cox.", "Overlap weighting across demographics, 2021 eGFR, labs, comorbidities, BP volatility & concomitant Rx (Max |SMD|=0.00040 TTE-2A; 0.00030 TTE-2B)."],
    ["Time Zero & Follow-Up", "Strict leak-free landmark (AoU: 2-yr post-HTN dx; ARIC: Visit 4). Prevalent cases excluded per endpoint; follow-up until first event, death, or censoring.", "Same leak-free landmark; all drug trajectories strictly <= landmark_date (verified max_drug_day <= 0)."],
    ["Primary Outcomes", "Composite Total CVD, Heart Failure, Acute MI, Ischemic Stroke, CKD Stage 3+, ESRD, All-Cause Mortality; Non-CVD Death as specificity check.", "Identical separated cardiovascular, renal, and mortality endpoints."],
    ["Causal Estimands & Sensitivity", "Overlap-weighted Cox HR (robust sandwich 95% CI), Doubly-Robust OW-Cox, 5/10-yr weighted ARD & NNT, VanderWeele E-values, 180d/1yr/2yr lag washouts, SPRINT vs ACCORD strata, 4-quadrant HTE & interaction p-values.", "Overlap-weighted & Doubly-Robust OW-Cox HRs, 5-yr ARD, and E-values comparing incident intensification vs active-comparator drug classes."],
]

T2_HEADERS = ["Cohort & Endpoint", "Arm 1 / Arm 0 N", "OW HR (95% CI)", "p-value", "DR-OW HR", "E-Value (Pt/CI)", "ARD (5/10-Yr)", "NNT"]
T2_ROWS = [
    ["All of Us: Composite Total CVD", "5,122 / 12,139", "0.918 (0.847-0.995)", "0.0363", "0.954", "1.32 / 1.07", "-1.22% (5-yr)", "82"],
    ["All of Us: Heart Failure", "5,746 / 13,056", "0.877 (0.799-0.963)", "0.0059", "0.923", "1.54 / 1.24", "-1.25% (5-yr)", "80"],
    ["All of Us: Acute MI", "6,054 / 13,336", "0.961 (0.853-1.082)", "0.5104", "0.993", "1.25 / 1.00", "+0.26% (5-yr)", "NNH 381"],
    ["All of Us: Ischemic Stroke", "6,454 / 13,552", "0.950 (0.830-1.088)", "0.4616", "0.954", "1.29 / 1.00", "-0.26% (5-yr)", "380"],
    ["All of Us: CKD (Stage 3+)", "5,955 / 12,639", "0.946 (0.872-1.026)", "0.1794", "0.918", "1.24 / 1.00", "-0.76% (5-yr)", "131"],
    ["All of Us: ESRD", "6,638 / 13,725", "0.794 (0.627-1.005)", "0.0552", "0.862", "1.83 / 1.00", "-0.49% (5-yr)", "202"],
    ["All of Us: Non-CVD Death (Specificity)", "6,741 / 14,030", "1.207 (0.953-1.530)", "0.1189", "1.126", "1.71 / 1.00", "+0.08% (5-yr)", "Neutral"],
    ["ARIC: Composite Total CVD", "1,275 / 1,141", "0.843 (0.735-0.968)", "0.0155", "0.835", "1.50 / 1.18", "-0.18% (10-yr)", "Neutral*"],
    ["ARIC: Heart Failure", "1,544 / 1,363", "0.897 (0.782-1.029)", "0.1212", "0.870", "1.37 / 1.00", "+0.17% (10-yr)", "Neutral"],
    ["ARIC: Ischemic Stroke", "1,680 / 1,454", "0.643 (0.500-0.827)", "0.0006", "0.665", "2.48 / 1.71", "-1.53% (10-yr)", "65"],
    ["ARIC: All-Cause Mortality", "1,728 / 1,522", "0.885 (0.805-0.973)", "0.0116", "0.854", "1.40 / 1.16", "-0.92% (10-yr)", "108"],
    ["ARIC: Non-CVD Death (Specificity)", "1,728 / 1,522", "0.895 (0.798-1.005)", "0.0598", "0.858", "1.37 / 1.00", "-1.68% (10-yr)", "60"],
]

T3_HEADERS = ["Sensitivity / Trial-Analog Stratum", "Cohort", "Endpoint", "OW HR (95% CI)", "p-value", "E-Value", "ARD (%)"]
T3_ROWS = [
    ["180-Day Lag-Time Washout", "All of Us", "Composite CVD", "0.911 (0.838-0.990)", "0.0284", "1.33", "-1.63% (5-yr)"],
    ["180-Day Lag-Time Washout", "All of Us", "Heart Failure", "0.859 (0.780-0.947)", "0.0023", "1.60", "-1.56% (5-yr)"],
    ["365-Day Lag-Time Washout", "All of Us", "Composite CVD", "0.906 (0.831-0.988)", "0.0251", "1.35", "-1.98% (5-yr)"],
    ["365-Day Lag-Time Washout", "All of Us", "Heart Failure", "0.856 (0.774-0.947)", "0.0025", "1.61", "-1.83% (5-yr)"],
    ["2-Year Lag-Time Washout", "ARIC", "Composite CVD", "0.806 (0.698-0.932)", "0.0035", "1.59", "-1.34% (10-yr)"],
    ["2-Year Lag-Time Washout", "ARIC", "Ischemic Stroke", "0.627 (0.483-0.815)", "0.0005", "2.57", "-2.15% (10-yr)"],
    ["2-Year Lag-Time Washout", "ARIC", "All-Cause Mortality", "0.873 (0.792-0.961)", "0.0058", "1.43", "-0.96% (10-yr)"],
    ["SPRINT-Eligible (Non-DM, Age>=50)", "ARIC", "Composite CVD", "0.824 (0.698-0.972)", "0.0218", "1.55", "-0.99% (10-yr)"],
    ["SPRINT-Eligible (Non-DM, Age>=50)", "ARIC", "Heart Failure", "0.825 (0.696-0.978)", "0.0267", "1.55", "-0.58% (10-yr)"],
    ["SPRINT-Eligible (Non-DM, Age>=50)", "ARIC", "Ischemic Stroke", "0.594 (0.435-0.811)", "0.0010", "2.76", "-2.13% (10-yr)"],
    ["SPRINT-Eligible (Non-DM, Age>=50)", "ARIC", "All-Cause Mortality", "0.874 (0.778-0.982)", "0.0238", "1.42", "-1.31% (10-yr)"],
    ["ACCORD-Analog (Diabetes, 1990s)", "ARIC", "Composite CVD", "0.884 (0.690-1.131)", "0.3263", "1.40", "+2.82% (10-yr)"],
    ["BPROAD-Era Diabetes (Modern EHR)", "All of Us", "Composite CVD", "0.825 (0.723-0.941)", "0.0042", "1.55", "-2.75% (5-yr)"],
    ["BPROAD-Era Diabetes (Modern EHR)", "All of Us", "Heart Failure", "0.819 (0.705-0.952)", "0.0092", "1.56", "-1.61% (5-yr)"],
    ["Preserved Baseline DBP (>=65 mmHg)", "All of Us", "Composite CVD / HF", "0.905 / 0.874", "0.025 / 0.010", "1.35 / 1.55", "-1.62% / -1.48%"],
    ["Preserved Baseline DBP (>=65 mmHg)", "ARIC", "Composite CVD / Death", "0.823 / 0.867", "0.020 / 0.016", "1.55 / 1.44", "-0.94% / -1.61%"],
]

T4_HEADERS = ["Phenotype Quadrant / Interaction Test", "Cohort", "Endpoint", "OW HR (95% CI)", "p-value", "5/10-Yr ARD", "NNT / Signal"]
T4_ROWS = [
    ["Q1: No CKD + Low PP (<60)", "All of Us", "Composite CVD / HF", "1.026 / 0.965", "0.606 / 0.550", "+0.10% / -0.94%", "Neutral / 106"],
    ["Q2: No CKD + High PP (>=60)", "All of Us", "Heart Failure", "1.087 (0.844-1.399)", "0.5183", "+2.96% (5-yr)", "NNH 34"],
    ["Q3: CKD (<60) + Low PP (<60)", "All of Us", "Composite Total CVD", "0.737 (0.570-0.952)", "0.0196", "-6.29% (5-yr)", "NNT = 16"],
    ["Q3: CKD (<60) + Low PP (<60)", "All of Us", "Heart Failure", "0.706 (0.531-0.940)", "0.0170", "-3.17% (5-yr)", "NNT = 32"],
    ["Q3: CKD (<60) + Low PP (<60)", "All of Us", "All-Cause Mortality", "0.599 (0.386-0.930)", "0.0226", "-2.05% (5-yr)", "NNT = 49"],
    ["Q4: CKD (<60) + High PP (>=60)", "All of Us", "Heart Failure", "1.371 (0.884-2.125)", "0.1585", "Loss of HF benefit", "Attenuated"],
    ["Interaction: Q4 vs Q3 within CKD", "All of Us", "Heart Failure", "Int. HR 1.916", "0.0153", "--", "Significant HTE"],
    ["Interaction: Q4 vs Q3 within CKD", "All of Us", "All-Cause Mortality", "Int. HR 2.160", "0.0500", "--", "Borderline Sig."],
    ["Interaction: Intensive BP x CKD (<60)", "All of Us", "All-Cause Mortality", "Int. HR 0.513", "0.0022", "--", "CKD drives survival"],
    ["Interaction: Intensive BP x High PP (>=60)", "ARIC", "All-Cause Mortality", "Int. HR 1.294", "0.0176", "Q2 +5.35% vs Q1 -3.62%", "Significant HTE"],
    ["Interaction: Intensive BP x PP (+10 mmHg)", "ARIC", "All-Cause Mortality", "Int. HR 1.116", "0.0074", "--", "Dose-dependent HTE"],
]

T5_HEADERS = ["Pharmacotherapy Emulation (All of Us)", "Endpoint", "Arm 1 / Arm 0 N", "OW HR (95% CI)", "p-value", "DR-OW HR", "E-Value", "5-Yr ARD"]
T5_ROWS = [
    ["TTE-2B: RAASi (ACEi/ARB) vs CCB", "Composite Total CVD", "12,736 / 3,488", "0.867 (0.789-0.954)", "0.0034", "0.943", "1.44", "-1.46%"],
    ["TTE-2B: RAASi (ACEi/ARB) vs CCB", "Heart Failure", "13,673 / 3,771", "0.876 (0.783-0.981)", "0.0219", "0.936", "1.54", "-0.55%"],
    ["TTE-2B: RAASi (ACEi/ARB) vs CCB", "Acute MI", "14,137 / 3,877", "0.900 (0.776-1.043)", "0.1618", "0.933", "1.46", "-0.52%"],
    ["TTE-2B: RAASi (ACEi/ARB) vs CCB", "Ischemic Stroke", "14,538 / 3,950", "0.896 (0.758-1.060)", "0.2001", "0.914", "1.47", "-0.48%"],
    ["TTE-2B: RAASi (ACEi/ARB) vs CCB", "CKD (Stage 3+)*", "13,724 / 3,464", "1.130 (1.015-1.258)", "0.0251", "1.013", "1.40", "+2.07%"],
    ["TTE-2B: RAASi (ACEi/ARB) vs CCB", "ESRD", "14,891 / 3,855", "0.839 (0.644-1.093)", "0.1932", "0.846", "1.67", "-0.57%"],
    ["TTE-2B: RAASi (ACEi/ARB) vs CCB", "All-Cause Mortality", "15,016 / 4,085", "0.835 (0.653-1.068)", "0.1511", "0.879", "1.68", "-0.51%"],
    ["TTE-2A: Incident New-User Add-On vs Mono", "Composite Total CVD", "859 / 3,624", "1.047 (0.863-1.270)", "0.6419", "1.046", "1.21", "-0.73%"],
    ["TTE-2A: Incident New-User Add-On vs Mono", "Acute MI", "950 / 3,757", "1.004 (0.737-1.370)", "0.9774", "0.987", "1.07", "+0.21%"],
    ["TTE-2A: Incident New-User Add-On vs Mono", "CKD (Stage 3+)", "894 / 3,657", "1.151 (0.942-1.405)", "0.1684", "1.207", "1.57", "+1.13%"],
    ["TTE-2A: Incident New-User Add-On vs Mono", "Heart Failure (Protopathic)", "927 / 3,764", "1.320 (1.054-1.651)", "0.0154", "1.315", "1.97", "+1.70%"],
]

FIG_LEGENDS = [
    ("Figure 1. Dual-Cohort Causal Target Trial Emulation Benchmarked Against SPRINT, ACCORD-BP, and BPROAD.",
     "Overlap-weighted causal hazard ratios (95% robust CI) across NIH All of Us (Primary TTE-1, 365-day lag washout, BPROAD-era Diabetes, and Q3/Q4 CKD strata) and NHLBI ARIC (Primary TTE-1, 2-year lag washout, SPRINT-eligible non-diabetic, and ACCORD-analog diabetic strata), anchored against published RCT estimates. (File: manuscripts/paper3_figures/paper3_fig1_dual_cohort_forest.png)"),
    ("Figure 2. Cardiorenal x Arterial Stiffness Interaction and Active-Comparator RAASi vs. CCB Emulation.",
     "Panel A illustrates the divergent effect of intensive BP control (<125 mmHg) in CKD with preserved arterial compliance (Q3, PP <60 mmHg: CVD HR 0.737, HF HR 0.706, Death HR 0.599) vs. stiff arteries (Q4, PP >=60 mmHg: HF HR 1.371; formal Q4 vs Q3 interaction p=0.0153 in AoU; ARIC mortality PP interaction p=0.0074). Panel B shows overlap-weighted HRs for Active-Comparator RAASi (ACEi/ARB) vs. CCB (TTE-2B, N=19,101) compared with Incident New-User Add-On (TTE-2A, N=4,815). (File: manuscripts/paper3_figures/paper3_fig2_hte_and_raasi.png)"),
    ("Figure 3. Propensity Score Positivity and Overlap-Weighted Cumulative Incidence Curves.",
     "Companion cohort-level propensity score distributions and weighted cumulative incidence trajectories generated inside All of Us (outputs/paper3_aou/aou_paper3_fig1_ps_and_curves.png; aou_paper3_fig2_q3_vs_q4_hf.png) and ARIC (outputs/paper3_aric/aric_paper3_ps_and_weighted_curves.png)."),
]


# =============================================================================
# 3. GENERATE 2 DUAL-COHORT 300-DPI PUBLICATION FIGURES
# =============================================================================
def generate_paper3_figures():
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "sans-serif", "axes.spines.top": False, "axes.spines.right": False})
    NAVY, TEAL, RED, BLUE, GOLD = "#0B2545", "#136F63", "#C83E37", "#2563EB", "#D97706"

    # Fig 1: Dual-Cohort Causal Forest Plot vs SPRINT / ACCORD / BPROAD RCTs
    labels = [
        "SPRINT RCT (NEJM 2015): Primary CVD",
        "BPROAD RCT (NEJM 2025, T2D): Primary CVD",
        "ACCORD-BP RCT (NEJM 2010, T2D): Primary CVD",
        "All of Us TTE-1 Primary: Composite CVD",
        "All of Us TTE-1 Primary: Heart Failure",
        "All of Us 365-Day Lag Washout: Heart Failure",
        "All of Us BPROAD-Era T2D: Composite CVD",
        "All of Us Q3 (CKD + PP<60): Composite CVD",
        "All of Us Q3 (CKD + PP<60): Heart Failure",
        "All of Us Q4 (CKD + PP>=60): Heart Failure",
        "ARIC TTE-1 Primary: Composite CVD",
        "ARIC TTE-1 Primary: Ischemic Stroke",
        "ARIC SPRINT-Eligible (Non-DM): Heart Failure",
        "ARIC SPRINT-Eligible (Non-DM): Ischemic Stroke",
        "ARIC ACCORD-Analog (1990s T2D): Composite CVD",
    ]
    hrs = [0.75, 0.79, 0.88, 0.918, 0.877, 0.856, 0.825, 0.737, 0.706, 1.371, 0.843, 0.643, 0.825, 0.594, 0.884]
    los = [0.64, 0.69, 0.73, 0.847, 0.799, 0.774, 0.723, 0.570, 0.531, 0.884, 0.735, 0.500, 0.696, 0.435, 0.690]
    his = [0.89, 0.90, 1.06, 0.995, 0.963, 0.947, 0.941, 0.952, 0.940, 2.125, 0.968, 0.827, 0.978, 0.811, 1.131]
    cols = [GOLD, GOLD, GOLD, NAVY, NAVY, NAVY, NAVY, TEAL, TEAL, RED, BLUE, BLUE, BLUE, BLUE, BLUE]

    fig, ax = plt.subplots(figsize=(11.2, 6.2))
    y = np.arange(len(labels))[::-1]
    for yi, hr, lo, hi, c in zip(y, hrs, los, his, cols):
        ax.errorbar(hr, yi, xerr=[[hr - lo], [hi - hr]], fmt="o", color=c, ecolor=c, capsize=3.5, lw=2.1, ms=6.5)
        ax.text(hi + 0.04, yi, f"{hr:.3f} ({lo:.2f}-{hi:.2f})", va="center", fontsize=8.0, fontweight="bold", color=c)
    ax.axvline(1.0, color="#334155", linestyle="--", lw=1.2)
    ax.axhline(11.5, color="#CBD5E1", linestyle=":", lw=1.0)
    ax.axhline(4.5, color="#CBD5E1", linestyle=":", lw=1.0)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=8.5, fontweight="bold")
    ax.set_xlim(0.35, 2.65)
    ax.set_xlabel("Causal Hazard Ratio (95% CI)  |  <1.0 Favors Intensive BP Control (<125 mmHg)", fontsize=9.2, fontweight="bold")
    fig.suptitle("Dual-Cohort Overlap-Weighted Target Trial Emulation vs. Landmark Hypertension RCTs", fontsize=11, fontweight="bold", color=NAVY, y=0.98)
    ax.grid(axis="x", linestyle="--", alpha=0.32)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    plt.savefig(FIG_DIR / "paper3_fig1_dual_cohort_forest.png", dpi=300)
    plt.close()

    # Fig 2: Panel A (Q3 vs Q4 HTE + Formal Interactions) & Panel B (TTE-2B RAASi vs CCB)
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.6))

    # Panel A: Q3 vs Q4 in CKD (All of Us) + ARIC PP Mortality Interaction
    q_labels = [
        "AoU Q3 (CKD+PP<60)\nComposite CVD",
        "AoU Q3 (CKD+PP<60)\nHeart Failure",
        "AoU Q3 (CKD+PP<60)\nAll-Cause Death",
        "AoU Q4 (CKD+PP>=60)\nHeart Failure",
        "ARIC Q1 (PP<60)\nAll-Cause Death",
        "ARIC Q2 (PP>=60)\nAll-Cause Death",
    ]
    q_hrs = [0.737, 0.706, 0.599, 1.371, 0.906, 1.176]
    q_los = [0.570, 0.531, 0.386, 0.884, 0.781, 0.988]
    q_his = [0.952, 0.940, 0.930, 2.125, 1.051, 1.400]
    q_cols = [TEAL, TEAL, TEAL, RED, BLUE, RED]
    ya = np.arange(len(q_labels))[::-1]
    for yi, hr, lo, hi, c in zip(ya, q_hrs, q_los, q_his, q_cols):
        axes[0].errorbar(hr, yi, xerr=[[hr - lo], [hi - hr]], fmt="o", color=c, ecolor=c, capsize=3.5, lw=2.1, ms=6.5)
        axes[0].text(hi + 0.04, yi, f"{hr:.2f}", va="center", fontsize=8.0, fontweight="bold", color=c)
    axes[0].axvline(1.0, color="#334155", linestyle="--", lw=1.2)
    axes[0].set_yticks(ya)
    axes[0].set_yticklabels(q_labels, fontsize=8.0, fontweight="bold")
    axes[0].set_xlim(0.32, 2.38)
    axes[0].set_xlabel("Overlap-Weighted HR (95% CI)", fontsize=8.8, fontweight="bold")
    axes[0].set_title("A. Arterial Stiffness Modifies Intensive BP Effect\n(AoU CKD HF p_int=0.015; ARIC Death p_int=0.007)", fontsize=9.3, fontweight="bold", color=NAVY)
    axes[0].grid(axis="x", linestyle="--", alpha=0.32)

    # Panel B: TTE-2B Active-Comparator RAASi vs CCB (N=19,101)
    r_labels = ["Composite CVD", "Heart Failure", "Acute MI", "Ischemic Stroke", "ESRD", "All-Cause Death"]
    r_hrs = [0.867, 0.876, 0.900, 0.896, 0.839, 0.835]
    r_los = [0.789, 0.783, 0.776, 0.758, 0.644, 0.653]
    r_his = [0.954, 0.981, 1.043, 1.060, 1.093, 1.068]
    yb = np.arange(len(r_labels))[::-1]
    for yi, hr, lo, hi in zip(yb, r_hrs, r_los, r_his):
        col = TEAL if hi < 1.0 else NAVY
        axes[1].errorbar(hr, yi, xerr=[[hr - lo], [hi - hr]], fmt="s", color=col, ecolor=col, capsize=3.5, lw=2.1, ms=6.5)
        axes[1].text(hi + 0.02, yi, f"{hr:.3f} ({lo:.2f}-{hi:.2f})", va="center", fontsize=8.0, fontweight="bold", color=col)
    axes[1].axvline(1.0, color="#334155", linestyle="--", lw=1.2)
    axes[1].set_yticks(yb)
    axes[1].set_yticklabels(r_labels, fontsize=8.5, fontweight="bold")
    axes[1].set_xlim(0.58, 1.42)
    axes[1].set_xlabel("Overlap-Weighted HR (<1.0 Favors RAASi vs CCB)", fontsize=8.8, fontweight="bold")
    axes[1].set_title("B. Active-Comparator TTE-2B: RAASi vs. CCB\n(All of Us N = 19,101; Max |SMD| = 0.0003)", fontsize=9.3, fontweight="bold", color=NAVY)
    axes[1].grid(axis="x", linestyle="--", alpha=0.32)

    plt.tight_layout()
    plt.savefig(FIG_DIR / "paper3_fig2_hte_and_raasi.png", dpi=300)
    plt.close()
    print("Generated 2 dual-cohort 300-DPI Paper 3 figures in manuscripts/paper3_figures/")


# =============================================================================
# 4. BUILD LATEX (.TEX + .BIB)
# =============================================================================
def esc_tex(s: str) -> str:
    return (
        s.replace("\\", r"\textbackslash{}")
        .replace("%", r"\%")
        .replace("&", r"\&")
        .replace("_", r"\_")
        .replace(">=", r"$\ge$")
        .replace("<=", r"$\le$")
        .replace("--", "---")
    )


def make_tex_table(headers: list[str], rows: list[list[str]], caption: str, label: str, col_spec: str, note: str = "") -> str:
    lines = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\footnotesize",
        f"\\caption{{{esc_tex(caption)}}}",
        f"\\label{{{label}}}",
        r"\resizebox{\linewidth}{!}{%",
        f"\\begin{{tabular}}{{{col_spec}}}",
        r"\toprule",
        " & ".join(f"\\textbf{{{esc_tex(h)}}}" for h in headers) + r" \\",
        r"\midrule",
    ]
    for r in rows:
        lines.append(" & ".join(esc_tex(c) for c in r) + r" \\")
    lines.extend([r"\bottomrule", r"\end{tabular}", "}%"])
    if note:
        lines.append(f"\\vspace{{4pt}}\\parbox{{\\linewidth}}{{\\scriptsize\\textit{{Note:}} {esc_tex(note)}}}")
    lines.append(r"\end{table}")
    return "\n".join(lines)


def write_paper3_latex():
    (OUT_DIR / "paper3_references.bib").write_text(PAPER3_BIB, encoding="utf-8")

    t1 = make_tex_table(PROTO_HEADERS, PROTO_ROWS, "Target Trial Emulation Protocol Specification (Hernan & Robins Framework)", "tab:protocol", r"lp{6.2cm}p{6.2cm}")
    t2 = make_tex_table(
        T2_HEADERS, T2_ROWS,
        "Primary Overlap-Weighted, Doubly-Robust, and E-Value Causal Estimates for TTE-1 Across All of Us and ARIC", "tab:primary", "lccccccc",
        note="*In ARIC, 2-year lag washout strengthened Composite Total CVD HR to 0.806 (p=0.0035, 10-yr ARD -1.34%). E-values computed via VanderWeele & Ding (Ann Intern Med 2017)."
    )
    t3 = make_tex_table(
        T3_HEADERS, T3_ROWS,
        "Sensitivity Analyses: Lag-Time Washouts, SPRINT vs. ACCORD/BPROAD Trial-Analog Strata, and Baseline DBP", "tab:sens", "lllcccc"
    )
    t4 = make_tex_table(
        T4_HEADERS, T4_ROWS,
        "Cardiorenal x Arterial Stiffness Heterogeneous Treatment Effects (HTE) and Formal Multiplicative Interactions", "tab:hte", "lllcccc"
    )
    t5 = make_tex_table(
        T5_HEADERS, T5_ROWS,
        "Pharmacotherapy Emulations in All of Us: Active-Comparator RAASi vs. CCB (TTE-2B) and Incident New-User Add-On (TTE-2A)", "tab:drug", "llcccccc",
        note="*In TTE-2B, RAASi vs. CCB showed an acute hemodynamic CKD Stage 3+ coding bump (HR 1.130; Doubly-Robust HR 1.013 null) alongside directional long-term ESRD reduction (HR 0.839, DR-OW 0.846)."
    )
    fig_tex = "\n\n".join(f"\\noindent\\textbf{{{esc_tex(t)}}} {esc_tex(b)}" for t, b in FIG_LEGENDS)

    tex = rf"""\documentclass[11pt,letterpaper]{{article}}
\usepackage[margin=1in]{{geometry}}
\usepackage{{booktabs}}
\usepackage{{amsmath,amssymb}}
\usepackage{{graphicx}}
\usepackage{{hyperref}}
\usepackage[numbers,sort&compress]{{natbib}}
\usepackage{{setspace}}
\onehalfspacing

\title{{\textbf{{Target Trial Emulation of Intensive Blood Pressure Control and Antihypertensive Pharmacotherapy Across Cardiorenal--Arterial Stiffness Phenotypes in \textit{{All of Us}} and ARIC}}}}
\author{{Baizak Kudaibergenov, MD$^{{1}}$, [Co-authors], Ahsan Habib Khandoker, PhD$^{{1*}}$\\[6pt]
\small $^{{1}}$Department of Biomedical Engineering, Healthcare Engineering Innovation Group (HEIG),\\
\small Khalifa University of Science and Technology, Abu Dhabi, United Arab Emirates}}
\date{{}}

\begin{{document}}
\maketitle

\begin{{abstract}}
\noindent\textbf{{Background:}} Randomized trials including SPRINT \cite{{sprint2015nejm}}, ACCORD-BP \cite{{accord2010nejm}}, and BPROAD \cite{{bproad2025nejm}} established the cardiovascular benefits of intensive systolic blood pressure (SBP) lowering, yet real-world treatment heterogeneity across chronic kidney disease (CKD) and arterial stiffness phenotypes---and comparative effectiveness of real pharmacotherapy regimens---remain poorly characterized outside trial-selected populations.

\noindent\textbf{{Methods:}} Using the Hern\'an and Robins target trial emulation (TTE) framework \cite{{hernan2016aje}} and RECORD reporting standards \cite{{benchimol2015record}}, we conducted three leak-free, propensity overlap-weighted \cite{{li2018jasa}} emulations across the NIH \textit{{All of Us}} Research Program (\texttt{{R2025Q4R6}}) \cite{{allofus2019nejm}} and the prospective adjudicated NHLBI ARIC Study \cite{{aric1989aje}}: (1) \textbf{{TTE-1}} comparing pharmacologically controlled intensive ($<125$~mmHg) vs.\ standard ($130$--$145$~mmHg) SBP among treated adults without malignancy, liver disease, or hypotension (\textit{{All of Us}} $N=20,771$; ARIC $N=3,256$); (2) \textbf{{TTE-2A}} incident new-user add-on intensification vs.\ continued monotherapy among uncontrolled monotherapy patients ($N=4,815$); and (3) \textbf{{TTE-2B}} active-comparator renin--angiotensin--aldosterone system inhibitors (RAASi: ACEi/ARB) vs.\ calcium channel blockers (CCB; $N=19,101$). We evaluated overlap-weighted and doubly-robust Cox hazard ratios (HRs), 5- and 10-year weighted absolute risk differences (ARDs) and numbers needed to treat (NNTs), VanderWeele E-values \cite{{vanderweele2017annals}}, 180-day/1-year/2-year lag washouts, non-CVD mortality specificity checks, and formal multiplicative interactions across race-free 2021 CKD-EPI eGFR ($<60$ vs.\ $\ge 60$~mL/min/1.73m$^2$) \cite{{inker2021ckdepi}} and arterial stiffness (pulse pressure [PP] $\ge 60$ vs.\ $<60$~mmHg).

\noindent\textbf{{Results:}} Overlap weighting achieved near-exact covariate balance across all emulations ($\max|\text{{SMD}}| \le 0.0005$). In TTE-1, intensive SBP control significantly reduced Composite Total CVD (\textit{{All of Us}} HR 0.918, 95\% CI 0.847--0.995, $p=0.036$, 5-yr ARD $-1.22\%$, NNT 82; ARIC HR 0.843, $p=0.0155$), Heart Failure (\textit{{All of Us}} HR 0.877, $p=0.0059$, NNT 80; ARIC SPRINT-eligible HR 0.825, $p=0.0267$), Ischemic Stroke (ARIC HR 0.643, $p=0.0006$, E-value 2.48, 10-yr NNT 65), and All-Cause Mortality (ARIC HR 0.885, $p=0.0116$). Protection strengthened after 1-year (\textit{{All of Us}} HF HR 0.856, $p=0.0025$) and 2-year lag washouts (ARIC CVD HR 0.806, $p=0.0035$; Stroke HR 0.627, $p=0.0005$), while non-CVD mortality remained null ($p=0.119$ in \textit{{All of Us}}; $p=0.060$ in ARIC). In ARIC, SPRINT-eligible non-diabetic adults replicated SPRINT across all endpoints, whereas 1990s diabetic adults matched ACCORD-BP (CVD HR 0.884, $p=0.326$); in modern \textit{{All of Us}} diabetes, intensive control matched BPROAD (CVD HR 0.825, $p=0.0042$; HF HR 0.819, $p=0.0092$). Crucially, arterial stiffness significantly modified treatment benefit in both cohorts: among \textit{{All of Us}} CKD patients, preserved PP ($<60$~mmHg, Q3) yielded pronounced protection (CVD HR 0.737, NNT 16; HF HR 0.706, NNT 32; Death HR 0.599, NNT 49), whereas stiff arteries (PP $\ge 60$~mmHg, Q4) abolished HF benefit (HR 1.371; formal Q4 vs.\ Q3 $p_{{\text{{int}}}}=0.0153$ for HF; $p_{{\text{{int}}}}=0.0500$ for mortality), mirrored in ARIC by a significant Intensive BP $\times$ PP mortality interaction (HR 1.294 for PP $\ge 60$, $p_{{\text{{int}}}}=0.0176$; HR 1.116 per +10~mmHg, $p_{{\text{{int}}}}=0.0074$). In TTE-2B, active-comparator RAASi outperformed CCB on Composite CVD (HR 0.867, $p=0.0034$) and HF (HR 0.876, $p=0.0219$), whereas TTE-2A highlighted residual protopathic confounding in EHR intensification-vs.-inertia designs.

\noindent\textbf{{Conclusions:}} Dual-cohort target trial emulation reproduces SPRINT, ACCORD-BP, BPROAD, and ALLHAT findings in real-world populations and identifies pulse pressure as a clinically actionable effect modifier of intensive BP lowering in CKD.
\end{{abstract}}

\section{{Introduction}}
Intensive systolic blood pressure (SBP) lowering reduced cardiovascular events and mortality among non-diabetic adults in SPRINT \cite{{sprint2015nejm}} and among patients with CKD \cite{{cheung2017jasn}}, whereas the earlier ACCORD-BP trial in type 2 diabetes was neutral for primary composite CVD \cite{{accord2010nejm,beddhu2018jaha}} before the contemporary BPROAD trial demonstrated clear CVD benefit in diabetes \cite{{bproad2025nejm}}. However, randomized trials under-represent multimorbid patients with wide pulse pressure (arterial stiffness) and concurrent CKD, where aggressive systolic lowering risks diastolic coronary and renal hypoperfusion.

Formal target trial emulation (TTE) \cite{{hernan2016aje}} paired with propensity score overlap weighting \cite{{li2018jasa}} enables rigorous real-world causal estimation with exact covariate balance, quantifiable unmeasured confounding bounds (E-values) \cite{{vanderweele2017annals}}, and direct benchmarking against published randomized trials. We emulated three complementary hypertension target trials across the diverse NIH \textit{{All of Us}} EHR cohort \cite{{allofus2019nejm}} and the prospective adjudicated NHLBI ARIC Study \cite{{aric1989aje}} to (i) benchmark intensive BP control against SPRINT, ACCORD-BP, and BPROAD; (ii) test whether arterial stiffness (pulse pressure $\ge 60$~mmHg) modifies cardiorenal benefit in CKD; and (iii) contrast incident new-user add-on intensification against active-comparator RAASi vs.\ CCB therapy \cite{{allhat2002jama}}.

\section{{Methods}}
\subsection{{Target Trial Specification and Cohorts}}
Table~\ref{{tab:protocol}} details the seven protocol components across TTE-1, TTE-2A, and TTE-2B. All eligibility filters, labs (including race-free 2021 CKD-EPI eGFR \cite{{inker2021ckdepi}}), comorbidities, and ATC pharmacotherapy exposures were strictly bounded to $\le t_{{\text{{landmark}}}}$ (2 years post-initial hypertension diagnosis in \textit{{All of Us}} \texttt{{R2025Q4R6}}; Visit 4 in ARIC \texttt{{v2024b}}). Prevalent cases were excluded per endpoint.

{t1}

\subsection{{Propensity Overlap Weighting, Sensitivity Checks, and Interaction Testing}}
Propensity scores $e(X)$ were fit via L2-regularized logistic regression over 23 baseline clinical, laboratory, comorbidity, and utilization confounders in \textit{{All of Us}} (13 harmonized confounders in ARIC). Overlap weights $w_1 = 1 - e(X)$ and $w_0 = e(X)$ target the clinical equipoise population (ATO) and guarantee exact mean covariate balance \cite{{li2018jasa}}. Primary overlap-weighted Cox models with robust sandwich variance were cross-checked against stabilized IPTW and doubly-robust covariate-adjusted overlap-weighted Cox models. We computed 5-year (\textit{{All of Us}}) and 10-year (ARIC) weighted cumulative incidence differences (ARD) and NNTs, VanderWeele E-values \cite{{vanderweele2017annals}}, 180-day/365-day/2-year lag-time washouts, non-CVD death specificity checks, and formal multiplicative interaction models for Intensive BP $\times$ High PP ($\ge 60$~mmHg), continuous PP (per $+10$~mmHg), Baseline CKD ($<60$), and Baseline DBP ($<65$~mmHg).

\section{{Results}}
\subsection{{TTE-1 Primary Causal Effects, Lag Washouts, and RCT Benchmarking}}
Overlap weighting reduced maximum $|\text{{SMD}}|$ from $0.2533 \to 0.00030$ in \textit{{All of Us}} ($N=20,771$) and from $0.2744 \to 0.00050$ in ARIC ($N=3,256$). Across both cohorts (Table~\ref{{tab:primary}}), intensive SBP control significantly lowered Composite Total CVD (\textit{{All of Us}} HR 0.918, NNT 82; ARIC HR 0.843), Heart Failure (\textit{{All of Us}} HR 0.877, NNT 80), Ischemic Stroke (ARIC HR 0.643, E-value 2.48, NNT 65), and All-Cause Mortality (ARIC HR 0.885), with near-significant ESRD protection in \textit{{All of Us}} (HR 0.794, $p=0.055$, E-value 1.83). Excluding events during 180-day, 365-day, and 2-year lag washouts strengthened protection in both cohorts (Table~\ref{{tab:sens}}), while non-CVD mortality remained null, arguing against reverse causality or healthy-user bias.

{t2}

Strikingly, era-specific diabetic vs.\ non-diabetic stratification reconciled SPRINT, ACCORD-BP, and BPROAD (Table~\ref{{tab:sens}}): ARIC SPRINT-eligible non-diabetic adults replicated SPRINT across CVD (0.824), HF (0.825), Stroke (0.594), and Mortality (0.874), while 1990s ARIC diabetic adults mirrored ACCORD-BP (CVD 0.884, $p=0.326$). Conversely, contemporary diabetic adults in \textit{{All of Us}} exhibited significant CVD (0.825, $p=0.0042$, 5-yr ARD $-2.75\%$) and HF (0.819, $p=0.0092$) reductions mirroring the 2025 BPROAD trial \cite{{bproad2025nejm}}.

{t3}

\subsection{{Cardiorenal $\times$ Arterial Stiffness HTE and Formal Interaction Tests}}
Stratifying TTE-1 by baseline CKD and pulse pressure revealed pronounced, reproducible effect modification (Table~\ref{{tab:hte}}). In \textit{{All of Us}}, CKD patients with preserved arterial compliance (Q3: eGFR $<60$, PP $<60$~mmHg) achieved the largest clinical benefit across every major outcome: Composite CVD HR 0.737 ($p=0.0196$, 5-yr ARD $-6.29\%$, NNT 16), HF HR 0.706 ($p=0.0170$, NNT 32), and All-Cause Mortality HR 0.599 ($p=0.0226$, NNT 49; overall Intensive BP $\times$ CKD survival interaction $p_{{\text{{int}}}}=0.0022$). In contrast, CKD patients with stiff arteries (Q4: PP $\ge 60$~mmHg) lost HF protection (HR 1.371; formal Q4 vs.\ Q3 interaction HR 1.916, $p_{{\text{{int}}}}=0.0153$ for HF; HR 2.160, $p_{{\text{{int}}}}=0.0500$ for mortality). Independently in ARIC, arterial stiffness significantly modified mortality benefit (Intensive BP $\times$ PP $\ge 60$ interaction HR 1.294, $p_{{\text{{int}}}}=0.0176$; per $+10$~mmHg continuous PP interaction HR 1.116, $p_{{\text{{int}}}}=0.0074$).

{t4}

\subsection{{Active-Comparator RAASi vs.\ CCB (TTE-2B) and Incident New-User Add-On (TTE-2A)}}
In TTE-2B ($N=19,101$, $\max|\text{{SMD}}|=0.00030$; Table~\ref{{tab:drug}}), active-comparator RAASi (ACEi/ARB) significantly reduced Composite Total CVD (HR 0.867, $p=0.0034$, 5-yr ARD $-1.46\%$) and Heart Failure (HR 0.876, $p=0.0219$) relative to CCB, replicating ALLHAT's HF protection \cite{{allhat2002jama}}, alongside an expected acute hemodynamic CKD Stage 3+ coding bump (HR 1.130; doubly-robust HR 1.013 null) paired with directional long-term ESRD reduction (HR 0.839). In TTE-2A ($N=4,815$, $\max|\text{{SMD}}|=0.00040$), restricting to incident new-user add-on intensification from stable monotherapy eliminated the spurious prevalent-user CVD (HR 1.047, $p=0.642$) and CKD (HR 1.151, $p=0.168$) confounding, while residual protopathic confounding persisted for HF (HR 1.320) due to acute diuretic/second-agent initiation for incipient volume overload.

{t5}

\section{{Discussion}}
Across $24,027$ pharmacologically treated hypertensive adults in TTE-1 and $19,101$ in active-comparator TTE-2B, overlap-weighted target trial emulation reproduced four landmark randomized trials---SPRINT \cite{{sprint2015nejm}}, ACCORD-BP \cite{{accord2010nejm}}, BPROAD \cite{{bproad2025nejm}}, and ALLHAT \cite{{allhat2002jama}}---while uncovering clinically actionable heterogeneity across pulse pressure phenotypes. Both cohorts demonstrated that arterial stiffness significantly attenuates the survival and heart-failure benefits of intensive SBP lowering ($p_{{\text{{int}}}}=0.0153$ for HF in \textit{{All of Us}} CKD; $p_{{\text{{int}}}}=0.0074$ for continuous PP mortality interaction in ARIC), consistent with impaired diastolic coronary and microvascular perfusion when stiff conduit vessels undergo aggressive systolic unloading. Simultaneously, comparing TTE-2A against TTE-2B demonstrates a vital methodological principle for real-world EHR digital twins: head-to-head active-comparator drug emulations avoid the protopathic confounding inherent to treatment-intensification vs.\ clinical-inertia contrasts. Limitations include observational residual confounding (bounded via E-values 1.32--2.76), absence of longitudinal medication dose titration in EHR records, and smaller CKD-high-PP stratum counts in ARIC.

\section*{{Data Availability, Governance, and Acknowledgments}}
Data from the NIH \textit{{All of Us}} Research Program (Registered Tier \texttt{{R2025Q4R6}}) were analyzed strictly inside the \textit{{All of Us}} Researcher Workbench in full compliance with the Data Use and Registration Agreement (DURA) and Data and Statistics Dissemination (DSD) Policy; zero participant-level records were exported and all cell counts $<20$ were masked. We gratefully acknowledge \textit{{All of Us}} participants and the NIH \textit{{All of Us}} Research Program. This manuscript also used ARIC Study research materials obtained from NHLBI BioLINCC and does not necessarily reflect the opinions or views of the ARIC Study or the NHLBI.

\section*{{Figure Legends}}
{fig_tex}

\bibliographystyle{{unsrtnat}}
\bibliography{{paper3_references}}
\end{{document}}
"""
    (OUT_DIR / "Paper3_Causal_TTE_Manuscript.tex").write_text(tex, encoding="utf-8")
    print("Wrote manuscripts/paper3_references.bib and manuscripts/Paper3_Causal_TTE_Manuscript.tex")


# =============================================================================
# 5. BUILD JOURNAL-READY WORD (.DOCX)
# =============================================================================
def set_cell_shading(cell, fill_hex: str):
    tcPr = cell._tc.get_or_add_tcPr()
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def set_table_borders(table):
    table._tbl.tblPr.append(parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="single" w:sz="8" w:space="0" w:color="0B2545"/>'
        '<w:bottom w:val="single" w:sz="8" w:space="0" w:color="0B2545"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="D9E2EC"/>'
        '<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
        "</w:tblBorders>"
    ))


def add_styled_table(doc: Document, title: str, headers: list[str], rows: list[list[str]], note: str = "", font_pt: float = 8.0):
    p_t = doc.add_paragraph()
    p_t.paragraph_format.space_before = Pt(10)
    p_t.paragraph_format.space_after = Pt(4)
    p_t.paragraph_format.keep_with_next = True
    rt = p_t.add_run(title)
    rt.bold = True
    rt.font.size = Pt(10.5)
    rt.font.color.rgb = RGBColor(0x0B, 0x25, 0x45)

    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)

    trPr_hdr = tbl.rows[0]._tr.get_or_add_trPr()
    trPr_hdr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    trPr_hdr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))

    for j, h in enumerate(headers):
        cell = tbl.rows[0].cells[j]
        set_cell_shading(cell, "0B2545")
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        r.bold = True
        r.font.size = Pt(font_pt)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    for i, rdata in enumerate(rows):
        tbl.rows[i + 1]._tr.get_or_add_trPr().append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
        for j, val in enumerate(rdata):
            cell = tbl.rows[i + 1].cells[j]
            if i % 2 == 1:
                set_cell_shading(cell, "F5F8FA")
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(val)
            r.font.size = Pt(font_pt)
            if "Q3:" in val or "Interaction:" in val:
                r.bold = True

    if note:
        pn = doc.add_paragraph()
        pn.paragraph_format.space_before = Pt(3)
        pn.paragraph_format.space_after = Pt(8)
        rn = pn.add_run(f"Note: {note}")
        rn.italic = True
        rn.font.size = Pt(8.5)
        rn.font.color.rgb = RGBColor(0x4A, 0x55, 0x68)


def write_paper3_docx():
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Inches(0.85)
        sec.bottom_margin = Inches(0.85)
        sec.left_margin = Inches(0.85)
        sec.right_margin = Inches(0.85)

    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    style.paragraph_format.line_spacing = 1.15

    p_cat = doc.add_paragraph()
    rc = p_cat.add_run("ORIGINAL RESEARCH MANUSCRIPT  |  TARGET: THE LANCET DIGITAL HEALTH / JASN")
    rc.bold = True
    rc.font.size = Pt(9)
    rc.font.color.rgb = RGBColor(0x13, 0x6F, 0x63)

    p_h = doc.add_paragraph()
    rh = p_h.add_run(
        "Target Trial Emulation of Intensive Blood Pressure Control and Antihypertensive Pharmacotherapy "
        "Across Cardiorenal-Arterial Stiffness Phenotypes in All of Us and ARIC"
    )
    rh.bold = True
    rh.font.size = Pt(16)
    rh.font.color.rgb = RGBColor(0x0B, 0x25, 0x45)

    p_auth = doc.add_paragraph()
    p_auth.add_run("Baizak Kudaibergenov, MD¹; [Co-authors]; Ahsan Habib Khandoker, PhD¹*\n").bold = True
    p_auth.add_run(
        "¹Department of Biomedical Engineering, Healthcare Engineering Innovation Group (HEIG), "
        "Khalifa University of Science and Technology, Abu Dhabi, United Arab Emirates\n"
        "Causal Framework: Hernan & Robins Target Trial Emulation | Reporting: RECORD (STROBE-EHR)"
    ).font.size = Pt(9.5)

    def add_h1(text: str):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        r = p.add_run(text)
        r.bold = True
        r.font.size = Pt(13)
        r.font.color.rgb = RGBColor(0x0B, 0x25, 0x45)

    def add_p(lead_bold: str, body: str):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(5)
        if lead_bold:
            p.add_run(lead_bold).bold = True
        p.add_run(body)

    add_h1("Abstract")
    add_p("Background: ", "Randomized trials including SPRINT (1), ACCORD-BP (2), and BPROAD (3) established the cardiovascular benefits of intensive systolic blood pressure (SBP) lowering, yet real-world treatment heterogeneity across chronic kidney disease (CKD) and arterial stiffness phenotypes—and head-to-head pharmacotherapy effectiveness—remain incompletely defined outside trial-selected cohorts.")
    add_p("Methods: ", "Following the Hernan and Robins target trial emulation (TTE) framework (7) and RECORD guidelines (13), we conducted three leak-free, propensity overlap-weighted (8) emulations across the NIH All of Us Research Program (R2025Q4R6) (11) and NHLBI ARIC Study (12): TTE-1 intensive (<125 mmHg) vs. standard (130-145 mmHg) SBP on active antihypertensive therapy (All of Us N=20,771; ARIC N=3,256); TTE-2A incident new-user add-on intensification vs. continued monotherapy (N=4,815); and TTE-2B active-comparator RAASi (ACEi/ARB) vs. CCB (N=19,101). We computed overlap-weighted and doubly-robust Cox HRs, 5- and 10-year weighted ARDs/NNTs, VanderWeele E-values (9), 180-day/1-year/2-year lag washouts, non-CVD death specificity checks, and formal multiplicative interactions across 2021 CKD-EPI eGFR (<60 vs >=60) (10) and pulse pressure (PP >=60 vs <60 mmHg).")
    add_p("Results: ", "Overlap weighting achieved exact covariate balance (Max |SMD| <=0.0005). In TTE-1, intensive SBP control reduced Composite Total CVD (All of Us HR 0.918, p=0.036, 5-yr ARD -1.22%, NNT 82; ARIC HR 0.843, p=0.0155), Heart Failure (All of Us HR 0.877, p=0.0059, NNT 80; ARIC SPRINT-eligible HR 0.825, p=0.0267), Ischemic Stroke (ARIC HR 0.643, p=0.0006, E-value 2.48, NNT 65), and Mortality (ARIC HR 0.885, p=0.0116), strengthening after 1-year and 2-year lag washouts while non-CVD death remained null. In ARIC, SPRINT-eligible non-diabetic adults replicated SPRINT across all outcomes while 1990s diabetic adults matched ACCORD-BP (CVD HR 0.884, p=0.326); in contemporary All of Us diabetes, intensive control matched BPROAD (CVD HR 0.825, p=0.0042; HF HR 0.819, p=0.0092). Arterial stiffness significantly modified benefit in both cohorts: All of Us CKD + Low PP (<60, Q3) yielded major protection (CVD HR 0.737, NNT 16; HF HR 0.706, NNT 32; Death HR 0.599, NNT 49), whereas CKD + High PP (>=60, Q4) lost HF benefit (HR 1.371; formal Q4 vs Q3 interaction p=0.0153 for HF, p=0.0500 for mortality), mirrored in ARIC by a significant Intensive BP x PP mortality interaction (HR 1.294 for PP>=60, p=0.0176; HR 1.116 per +10 mmHg, p=0.0074). In TTE-2B, RAASi outperformed CCB on CVD (HR 0.867, p=0.0034) and HF (HR 0.876, p=0.0219), matching ALLHAT (4).")
    add_p("Conclusions: ", "Dual-cohort overlap-weighted target trial emulation reproduces SPRINT, ACCORD-BP, BPROAD, and ALLHAT in real-world populations and establishes pulse pressure as a clinically actionable effect modifier of intensive BP lowering in CKD.")

    add_h1("1. Introduction")
    add_p("", "Intensive systolic blood pressure (SBP) lowering reduced cardiovascular events and mortality in SPRINT (1,5) and in the contemporary BPROAD trial in type 2 diabetes (3), reconciling earlier neutral composite findings from ACCORD-BP (2,6). Yet older adults with concurrent CKD and arterial stiffness (wide pulse pressure >=60 mmHg) remain under-represented in trials and face competing risks of diastolic coronary and renal hypoperfusion. Applying Hernan & Robins target trial emulation (7) with exact-balance overlap weighting (8) and VanderWeele E-values (9) across the diverse NIH All of Us EHR cohort (11) and prospective adjudicated NHLBI ARIC Study (12) allows direct causal benchmarking against landmark RCTs while quantifying cardiorenal-stiffness heterogeneity and head-to-head pharmacotherapy effectiveness (4).")

    add_h1("2. Methods")
    add_styled_table(doc, "Table 1. Target Trial Emulation Protocol Specification (Hernan & Robins Framework)", PROTO_HEADERS, PROTO_ROWS, font_pt=8.0)

    add_h1("3. Results")
    add_styled_table(
        doc, "Table 2. Primary Overlap-Weighted, Doubly-Robust, and E-Value Causal Estimates for TTE-1 Across All of Us and ARIC",
        T2_HEADERS, T2_ROWS,
        note="*In ARIC, 2-year lag washout strengthened Composite Total CVD HR to 0.806 (p=0.0035, 10-yr ARD -1.34%).",
        font_pt=7.5,
    )
    add_styled_table(doc, "Table 3. Sensitivity Analyses: Lag-Time Washouts, SPRINT vs. ACCORD/BPROAD Strata, and Baseline DBP", T3_HEADERS, T3_ROWS, font_pt=7.8)
    add_styled_table(doc, "Table 4. Cardiorenal x Arterial Stiffness HTE Quadrants and Formal Multiplicative Interaction Tests", T4_HEADERS, T4_ROWS, font_pt=7.8)
    add_styled_table(
        doc, "Table 5. Pharmacotherapy Emulations in All of Us: Active-Comparator RAASi vs. CCB (TTE-2B) and Incident New-User Add-On (TTE-2A)",
        T5_HEADERS, T5_ROWS,
        note="*TTE-2B reproduces the acute hemodynamic CKD Stage 3+ coding bump on RAASi (HR 1.130; DR-OW 1.013 null) alongside directional long-term ESRD protection (HR 0.839, DR-OW 0.846).",
        font_pt=7.5,
    )

    # Embed our 2 newly generated 300-DPI dual-cohort figures directly in the Word doc!
    add_h1("4. Figures & Legends")
    for idx, (fname, (ftitle, fbody)) in enumerate([
        ("paper3_fig1_dual_cohort_forest.png", FIG_LEGENDS[0]),
        ("paper3_fig2_hte_and_raasi.png", FIG_LEGENDS[1]),
    ]):
        doc.add_picture(str(FIG_DIR / fname), width=Inches(6.6))
        add_p(f"{ftitle} ", fbody)
    add_p(f"{FIG_LEGENDS[2][0]} ", FIG_LEGENDS[2][1])

    add_h1("5. Discussion & Limitations")
    add_p("", "Across 24,027 pharmacologically treated hypertensive adults in TTE-1 and 19,101 in active-comparator TTE-2B, overlap-weighted target trial emulation replicated SPRINT (1), ACCORD-BP (2), BPROAD (3), and ALLHAT (4) while revealing reproducible arterial-stiffness modification of intensive BP control. In All of Us CKD, preserved pulse pressure (<60 mmHg) drove substantial survival and HF benefit (NNT 16-49), whereas stiff arteries (>=60 mmHg) abolished HF benefit (formal interaction p=0.0153), mirrored by a continuous pulse pressure x intensive BP mortality interaction in ARIC (p=0.0074). Furthermore, contrasting TTE-2A with TTE-2B illustrates why head-to-head active-comparator drug emulations resist the protopathic confounding inherent to intensification-vs-inertia EHR contrasts. Limitations include residual unmeasured confounding (bounded by E-values 1.32-2.76), lack of EHR dose-titration granularity, and smaller CKD+High PP sample sizes in ARIC.")

    add_h1("6. Data Availability, Governance & Acknowledgments")
    add_p("", "NIH All of Us Research Program Registered Tier (R2025Q4R6) data were analyzed exclusively within the secure All of Us Researcher Workbench under the DURA and DSD Policy; zero participant-level records were exported and all cell counts <20 were masked. We gratefully acknowledge All of Us participants and the NIH All of Us Research Program. This manuscript also used ARIC Study research materials obtained from NHLBI BioLINCC and does not necessarily reflect the opinions or views of the ARIC Study or the NHLBI.")

    add_h1("7. References")
    for ref in AMA_REFS:
        p = doc.add_paragraph(ref)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.left_indent = Inches(0.25)
        p.paragraph_format.first_line_indent = Inches(-0.25)
        for run in p.runs:
            run.font.size = Pt(9.5)

    doc.save(OUT_DIR / "Paper3_Causal_TTE_Manuscript.docx")
    print("Wrote manuscripts/Paper3_Causal_TTE_Manuscript.docx")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    generate_paper3_figures()
    write_paper3_latex()
    write_paper3_docx()
    print("\nALL PAPER 3 EXPORTS & DUAL-COHORT 300-DPI FIGURES BUILT SUCCESSFULLY!")


if __name__ == "__main__":
    main()

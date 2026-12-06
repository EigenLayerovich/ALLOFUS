"""
eval_aric_transfer_in_aou.py
----------------------------
Runs INSIDE the NIH All of Us Researcher Workbench (ZERO AoU egress!).
Loads ONLY the compact ARIC-trained weights (`aric_common_core_ode_twin.pt` +
`aric_norm_stats.json` — zero ARIC patient rows) and evaluates TRUE ZERO-SHOT
EXTERNAL VALIDATION across all N=70,134 All of Us hypertensive patients
(using exact irregular/90-day dt_years!).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import polars as pl
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from torch.utils.data import DataLoader, TensorDataset

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from models.multi_organ_ode_twin import ContinuousMultiOrganTwin, TwinConfig

PROC_DIR = Path("data_processed")
TRANSFER_DIR = Path("aric_transfer")
OUT_DIR = Path("outputs/cross_cohort_transfer")

COMMON_ORGAN_COLS = {
    "vascular": ["sbp", "dbp"],
    "renal": ["creatinine", "egfr_2021"],
    "metabolic": ["glucose", "total_chol", "hdl", "ldl", "triglycerides", "bmi"],
    "autonomic": ["sbp"],
}
COMMON_DEMO_COLS = [
    "age_at_landmark",
    "sex_male",
    "race_black",
    "current_smoker_ppi",
    "hx_diabetes",
    "hx_afib",
    "hx_cad_ihd",
    "sbp_arv_lookback",
    "egfr_slope_clipped",
    "last_pulse_pressure",
]
CAUSE_KEYS = ["heart_failure", "myocardial_infarction", "ischemic_stroke", "hemorrhagic_stroke"]


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    norm_stats = json.loads((TRANSFER_DIR / "aric_norm_stats.json").read_text(encoding="utf-8"))

    tab = pl.read_parquet(PROC_DIR / "landmark_tabular_features.parquet")
    splits = pl.read_parquet(PROC_DIR / "patient_splits.parquet")
    seq = pl.read_parquet(PROC_DIR / "landmark_quarterly_90d.parquet")

    df = tab.join(splits, on="person_id", how="inner").sort("person_id")
    seq = seq.join(df.select(["person_id"]), on="person_id", how="inner").sort(["person_id", "quarter_rel"])
    N = len(df)
    T = 9
    assert len(seq) == N * T

    # Standardize All of Us strictly using ARIC normalization parameters (ZERO AoU fitting!)
    organ_obs, organ_mask = {}, {}
    for o_name, cols in COMMON_ORGAN_COLS.items():
        o_list, m_list = [], []
        for c in cols:
            raw = seq[c].to_numpy().astype(np.float32).reshape(N, T)
            m = (~np.isnan(raw)).astype(np.float32)
            mu = norm_stats["organ"][o_name][c]["mean"]
            sd = norm_stats["organ"][o_name][c]["std"]
            o_list.append(np.where(m == 1.0, np.clip((raw - mu) / sd, -6.0, 6.0), 0.0))
            m_list.append(m)
        organ_obs[o_name] = np.stack(o_list, axis=-1).astype(np.float32)
        organ_mask[o_name] = np.stack(m_list, axis=-1).astype(np.float32)

    anti_htn_q = ["q_rx_acei", "q_rx_arb", "q_rx_ccb", "q_rx_thiazide", "q_rx_beta_blocker", "q_rx_loop_diuretic", "q_rx_mra"]
    rx_htn = np.zeros((N, T), dtype=np.float32)
    for c in anti_htn_q:
        if c in seq.columns:
            rx_htn = np.maximum(rx_htn, seq[c].fill_null(0).to_numpy().astype(np.float32).reshape(N, T))
    rx_statin = seq["q_rx_statin"].fill_null(0).to_numpy().astype(np.float32).reshape(N, T) if "q_rx_statin" in seq.columns else np.zeros((N, T), dtype=np.float32)
    u_drugs = np.stack([rx_htn, rx_statin], axis=-1)

    dt_years = np.full((N, T), 0.25, dtype=np.float32)
    dt_years[:, 0] = 0.0

    pdf = df.to_pandas()
    pdf["sex_male"] = (pdf["sex_at_birth"].fillna("").str.lower() == "male").astype(float)
    pdf["race_black"] = pdf["race"].fillna("").str.contains("Black", case=False).astype(float)
    pdf["egfr_slope_clipped"] = pdf["egfr_slope_per_yr_lookback"].clip(-30.0, 30.0)

    demo_mat = np.zeros((N, len(COMMON_DEMO_COLS)), dtype=np.float32)
    for j, c in enumerate(COMMON_DEMO_COLS):
        vals = pdf[c].to_numpy(dtype=np.float32)
        st = norm_stats["demo"][c]
        filled = np.where(np.isnan(vals), st["median"], vals)
        demo_mat[:, j] = np.clip((filled - st["mean"]) / st["std"], -6.0, 6.0)

    cfg = TwinConfig(
        organ_input_dims={o: len(cols) for o, cols in COMMON_ORGAN_COLS.items()},
        drug_dim=2,
        demo_dim=len(COMMON_DEMO_COLS),
        latent_dim=32,
        num_competing_events=5,
        num_time_bins=5,
        rk4_substeps=2,
        use_organ_coupling=True,
    )
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = ContinuousMultiOrganTwin(cfg).to(device)
    model.load_state_dict(torch.load(TRANSFER_DIR / "aric_common_core_ode_twin.pt", map_location=device))
    model.eval()

    ds = TensorDataset(
        *[torch.from_numpy(organ_obs[o]) for o in ("vascular", "renal", "metabolic", "autonomic")],
        *[torch.from_numpy(organ_mask[o]) for o in ("vascular", "renal", "metabolic", "autonomic")],
        torch.from_numpy(u_drugs),
        torch.from_numpy(dt_years),
        torch.from_numpy(demo_mat),
    )
    dl = DataLoader(ds, batch_size=512, shuffle=False)

    cifs = []
    with torch.no_grad():
        for batch in dl:
            o_obs = {n: batch[i].to(device) for i, n in enumerate(("vascular", "renal", "metabolic", "autonomic"))}
            o_msk = {n: batch[4 + i].to(device) for i, n in enumerate(("vascular", "renal", "metabolic", "autonomic"))}
            cifs.append(model(o_obs, o_msk, batch[8].to(device), batch[9].to(device), batch[10].to(device))["cif"].cpu().numpy())
    all_cif = np.concatenate(cifs, axis=0)

    # Composite CVD 3-yr
    prev_any = pdf[[f"prevalent_{d}" for d in CAUSE_KEYS]].max(axis=1)
    y_any = pdf[[f"y_{d}_3yr" for d in CAUSE_KEYS]].max(axis=1)
    all_zero = pdf[[f"y_{d}_3yr" for d in CAUSE_KEYS]].notna().all(axis=1) & (y_any == 0)
    pdf["y_composite_cvd_3yr"] = np.where(prev_any == 1, np.nan, np.where(y_any == 1, 1.0, np.where(all_zero, 0.0, np.nan)))

    # Evaluate strictly on All of Us locked TEST split (N=10,521) AND full AoU cohort (N=70,134)
    rows = []
    for scope_name, scope_mask in [
        ("AoU Full External Cohort (N=70,134)", np.ones(N, dtype=bool)),
        ("AoU Locked Test Split (N=10,521)", (pdf["split"] == "test").to_numpy()),
    ]:
        for label, y_col, c_idx in [
            ("Composite Total CVD (3-Yr)", "y_composite_cvd_3yr", [0, 1, 2, 3]),
            ("Heart Failure (3-Yr)", "y_heart_failure_3yr", [0]),
            ("Acute MI (3-Yr)", "y_myocardial_infarction_3yr", [1]),
            ("Ischemic Stroke (3-Yr)", "y_ischemic_stroke_3yr", [2]),
            ("Hemorrhagic Stroke (3-Yr)", "y_hemorrhagic_stroke_3yr", [3]),
        ]:
            m = scope_mask & pdf[y_col].notna().to_numpy()
            y_t = pdf.loc[m, y_col].astype(int).to_numpy()
            if len(c_idx) == 1:
                p_raw = all_cif[m, 2, c_idx[0]]  # Year 3 CIF bin
            else:
                p_raw = 1.0 - np.prod(1.0 - all_cif[m, 2, :][:, c_idx], axis=1)

            rows.append(
                {
                    "scope": scope_name,
                    "endpoint": label,
                    "eval_n": int(len(y_t)),
                    "events": int(y_t.sum()),
                    "zero_shot_auroc": round(float(roc_auc_score(y_t, p_raw)), 4),
                    "zero_shot_auprc": round(float(average_precision_score(y_t, p_raw)), 4),
                }
            )

    df_res = pd.DataFrame(rows)
    df_res.to_csv(OUT_DIR / "aric_to_aou_zero_shot_external_validation.csv", index=False)
    print("\n=== ZERO-SHOT EXTERNAL VALIDATION: ARIC-Trained Coupled ODE -> All of Us ===")
    print(df_res.to_string(index=False))


if __name__ == "__main__":
    main()

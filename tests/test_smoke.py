"""
test_smoke.py
-------------
End-to-end smoke test on 100% synthetic mock OMOP data (zero real patient data):
  1. Generates synthetic All of Us Parquet files via `mock_omop.py`.
  2. Executes `src/landmark_pipeline.py` and verifies all 6 leakage/hygiene assertions.
  3. Verifies forward pass, RK4 gradient flow, dynamic inter-organ coupling weights,
     and competing-risks discrete-time NLL loss of `ContinuousMultiOrganTwin`.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
import torch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from tests.mock_omop import generate_mock_omop
import landmark_pipeline
from models.multi_organ_ode_twin import (
    ContinuousMultiOrganTwin,
    TwinConfig,
    discrete_survival_nll_loss,
)


def test_landmark_pipeline_and_ode_twin():
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        raw_dir = tmp_path / "data_raw"
        proc_dir = tmp_path / "data_processed"

        # 1. Generate synthetic mock OMOP tables
        generate_mock_omop(raw_dir, n_patients=800, seed=7)

        # 2. Run landmarking + automated leakage/hygiene audit
        landmark_pipeline.RAW_DIR = raw_dir
        landmark_pipeline.PROC_DIR = proc_dir
        landmark_pipeline.main()

        assert (proc_dir / "landmark_tabular_features.parquet").exists()
        assert (proc_dir / "landmark_quarterly_90d.parquet").exists()
        assert (proc_dir / "patient_splits.parquet").exists()
        assert (proc_dir / "audit_summary_safe.json").exists()

    # 3. Verify Continuous-Time Multi-Organ Neural ODE forward & backward pass
    cfg = TwinConfig(
        organ_input_dims={"vascular": 4, "renal": 5, "metabolic": 7, "autonomic": 5},
        drug_dim=10,
        demo_dim=16,
        latent_dim=32,
        num_competing_events=7,
        num_time_bins=5,
    )
    model = ContinuousMultiOrganTwin(cfg)
    B, T = 8, 9
    organ_obs = {k: torch.randn(B, T, d) for k, d in cfg.organ_input_dims.items()}
    organ_mask = {k: (torch.rand(B, T, d) > 0.3).float() for k, d in cfg.organ_input_dims.items()}
    u_drugs = (torch.rand(B, T, cfg.drug_dim) > 0.7).float()
    dt_years = torch.full((B, T), 0.25)
    dt_years[:, 0] = 0.0
    c_demo = torch.randn(B, cfg.demo_dim)

    out = model(organ_obs, organ_mask, u_drugs, dt_years, c_demo)
    assert out["hazard_logits"].shape == (B, cfg.num_time_bins, cfg.num_competing_events)
    assert out["cif"].shape == (B, cfg.num_time_bins, cfg.num_competing_events)
    assert out["coupling_trajectory"].shape == (B, T, 4, 4)

    event_bin = torch.randint(0, cfg.num_time_bins, (B, cfg.num_competing_events))
    event_occ = (torch.rand(B, cfg.num_competing_events) > 0.8).float()
    at_risk = (torch.rand(B, cfg.num_competing_events) > 0.1).float()

    loss = discrete_survival_nll_loss(out["hazard_logits"], event_bin, event_occ, at_risk)
    loss.backward()

    grad_norm = sum(p.grad.abs().sum().item() for p in model.parameters() if p.grad is not None)
    assert grad_norm > 0.0, "Zero gradients detected!"
    print(f"[SMOKE TEST PASSED] Loss={loss.item():.4f} | Total Grad Norm={grad_norm:.2f}")


if __name__ == "__main__":
    test_landmark_pipeline_and_ode_twin()

"""
multi_organ_ode_twin.py
-----------------------
Signature Biomedical Engineering Architecture (Aim 2):
Continuous-Time Coupled Multi-Organ Digital Twin (Coupled Neural ODE +
Observation-Masked GRU Updates + Dynamic Inter-Organ Attention Coupling +
Real Pharmacological Control Inputs + Competing-Risks Survival Readout).

Design advantages over a toy fixed-graph GraphSAGE + GRU:
  1. Continuous-time evolution via differentiable RK4 integration across exact
     irregular visit intervals `delta_t` — bridges All of Us irregular EHR visits
     and ARIC 3-year prospective exams natively.
  2. Explicit physiological organ compartments:
       - Vascular   (SBP, DBP, Pulse Pressure, MAP)
       - Renal      (Creatinine, 2021 CKD-EPI eGFR, UACR, K+, Na+)
       - Metabolic  (HbA1c, Glucose, Total Chol, HDL, LDL, TG, BMI)
       - Autonomic  (Heart Rate + optional Fitbit resting HR / dipping / sleep)
  3. Learned dynamic inter-organ coupling weights `alpha_{j->i}(t)` via
     multi-organ cross-attention (interpretable across time and patient strata).
  4. Real pharmacotherapy control vector `u_drug(t)` (ATC classes) + static
     demographics & baseline comorbidities `c_demo` explicitly injected into
     organ dynamics.
  5. Competing-risks discrete-time cause-specific hazard head predicting
     cumulative incidence functions across distinct organ endpoints + death.
"""

from __future__ import annotations

from dataclasses import dataclass
import torch
import torch.nn as nn
import torch.nn.functional as F


ORGAN_NAMES = ("vascular", "renal", "metabolic", "autonomic")


@dataclass
class TwinConfig:
    organ_input_dims: dict[str, int]  # Raw feature count per organ (masks double this internally)
    drug_dim: int = 10                # 10 real ATC classes
    demo_dim: int = 16                # Age, sex, race/ethnicity, smoking, baseline comorbidities
    latent_dim: int = 32              # Latent physiological state dimension per organ
    num_competing_events: int = 7     # CKD3+, ESRD, HF, MI, Ischemic Stroke, Hem. Stroke, Death
    num_time_bins: int = 5            # Discrete yearly survival bins (Years 1..5 post-landmark)
    rk4_substeps: int = 2             # RK4 substeps per irregular interval
    use_organ_coupling: bool = True   # Toggle False for "Uncoupled Flat NODE" ablation!


class CoupledOrganODEFunc(nn.Module):
    """
    Computes continuous-time derivative dZ/dt across all K organ compartments:
        dZ_i/dt = f_self_i(Z_i, u_drug, c_demo) + sum_{j != i} alpha_{j->i}(t) * g_{j->i}(Z_j)
    """

    def __init__(self, cfg: TwinConfig):
        super().__init__()
        self.cfg = cfg
        self.n_organs = len(ORGAN_NAMES)
        d = cfg.latent_dim

        # Organ-specific autonomous & drug-controlled dynamics f_self_i
        self.self_dynamics = nn.ModuleList(
            [
                nn.Sequential(
                    nn.Linear(d + cfg.drug_dim + cfg.demo_dim, d),
                    nn.Tanh(),
                    nn.Linear(d, d),
                )
                for _ in ORGAN_NAMES
            ]
        )

        # Learned dynamic inter-organ coupling attention (Query=target organ i, Key/Value=source organ j)
        self.q_proj = nn.Linear(d, d)
        self.k_proj = nn.Linear(d, d)
        self.v_proj = nn.Linear(d, d)
        self.coupling_gate = nn.Linear(d * 2, d)
        self.norm = nn.LayerNorm(d)

        # Mask self-loops in cross-organ coupling (diagonal = -inf)
        self.register_buffer("off_diag_mask", torch.eye(self.n_organs, dtype=torch.bool))

    def compute_coupling_weights(self, z: torch.Tensor) -> torch.Tensor:
        """
        Args:
            z: [B, K, d] organ latent states
        Returns:
            alpha: [B, K, K] where alpha[b, i, j] = dynamic influence of source organ j on target organ i
        """
        q = self.q_proj(z)  # [B, K, d]
        k = self.k_proj(z)  # [B, K, d]
        scores = torch.matmul(q, k.transpose(-2, -1)) / (self.cfg.latent_dim ** 0.5)
        scores = scores.masked_fill(self.off_diag_mask.unsqueeze(0), float("-inf"))
        return F.softmax(scores, dim=-1)

    def forward(
        self,
        z: torch.Tensor,
        u_drug: torch.Tensor,
        c_demo: torch.Tensor,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """
        Args:
            z:      [B, K, d]
            u_drug: [B, drug_dim]
            c_demo: [B, demo_dim]
        Returns:
            dz_dt:  [B, K, d]
            alpha:  [B, K, K]
        """
        # 1. Intrinsic + pharmacological control derivative per organ
        self_list = []
        for idx, net in enumerate(self.self_dynamics):
            inp = torch.cat([z[:, idx, :], u_drug, c_demo], dim=-1)
            self_list.append(net(inp))
        dz_self = torch.stack(self_list, dim=1)  # [B, K, d]

        # 2. Dynamic inter-organ physiological coupling
        alpha = self.compute_coupling_weights(z)  # [B, K, K]
        if not self.cfg.use_organ_coupling:
            return torch.tanh(dz_self), torch.zeros_like(alpha)

        v = self.v_proj(z)                         # [B, K, d]
        msg = torch.matmul(alpha, v)               # [B, K, d]
        gate = torch.sigmoid(self.coupling_gate(torch.cat([z, msg], dim=-1)))
        dz_total = self.norm(dz_self + gate * msg)
        return torch.tanh(dz_total), alpha


class ContinuousMultiOrganTwin(nn.Module):
    """
    Full Continuous-Time Multi-Organ Digital Twin:
      - Initializes each organ compartment from static demographics `c_demo`.
      - Between irregular clinical visits separated by `dt` (in years), integrates
        organ states forward using RK4 on `CoupledOrganODEFunc`.
      - At each visit `t_m <= t_landmark`, updates only observed organ compartments
        via missingness-masked GRUCell gates.
      - Predicts competing-risks discrete-time cause-specific hazards across
        `num_competing_events` x `num_time_bins`.
    """

    def __init__(self, cfg: TwinConfig):
        super().__init__()
        self.cfg = cfg
        d = cfg.latent_dim

        self.init_state = nn.ModuleList(
            [nn.Sequential(nn.Linear(cfg.demo_dim, d), nn.Tanh()) for _ in ORGAN_NAMES]
        )
        self.ode_func = CoupledOrganODEFunc(cfg)

        # Observation-masked organ encoders & gated updates
        self.obs_encoders = nn.ModuleDict()
        self.obs_gru_cells = nn.ModuleDict()
        for name in ORGAN_NAMES:
            raw_dim = cfg.organ_input_dims[name]
            # Input receives [values, masks] -> 2 * raw_dim
            self.obs_encoders[name] = nn.Sequential(
                nn.Linear(raw_dim * 2, d),
                nn.ReLU(),
                nn.Linear(d, d),
            )
            self.obs_gru_cells[name] = nn.GRUCell(d, d)

        # Competing-risks cause-specific hazard head:
        # Outputs logits of shape [B, num_time_bins, num_competing_events + 1]
        # (last class = event-free survival in that bin; softmax -> discrete cause-specific PMF/CIF)
        total_dim = d * len(ORGAN_NAMES) + cfg.demo_dim + cfg.drug_dim
        self.hazard_head = nn.Sequential(
            nn.Linear(total_dim, 128),
            nn.LayerNorm(128),
            nn.GELU(),
            nn.Dropout(0.2),
            nn.Linear(128, cfg.num_time_bins * cfg.num_competing_events),
        )

    def _rk4_step(
        self,
        z: torch.Tensor,
        dt: torch.Tensor,
        u_drug: torch.Tensor,
        c_demo: torch.Tensor,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """Differentiable 4th-order Runge-Kutta integration over interval dt [B, 1, 1]."""
        h = dt / self.cfg.rk4_substeps
        alpha_last = None
        for _ in range(self.cfg.rk4_substeps):
            k1, _ = self.ode_func(z, u_drug, c_demo)
            k2, _ = self.ode_func(z + 0.5 * h * k1, u_drug, c_demo)
            k3, _ = self.ode_func(z + 0.5 * h * k2, u_drug, c_demo)
            k4, alpha_last = self.ode_func(z + h * k3, u_drug, c_demo)
            z = z + (h / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
        return z, alpha_last

    def forward(
        self,
        organ_obs: dict[str, torch.Tensor],   # Each [B, T, raw_dim]
        organ_mask: dict[str, torch.Tensor],  # Each [B, T, raw_dim] in {0, 1}
        u_drugs: torch.Tensor,                # [B, T, drug_dim]
        dt_years: torch.Tensor,               # [B, T] elapsed years since prior step (dt[:, 0] == 0)
        c_demo: torch.Tensor,                 # [B, demo_dim]
    ) -> dict[str, torch.Tensor]:
        B, T, _ = u_drugs.shape

        # Initialize K organ latent compartments from static baseline demographics
        z = torch.stack([init(c_demo) for init in self.init_state], dim=1)  # [B, K, d]

        coupling_history = []
        for t in range(T):
            # 1. Continuous-time latent evolution over elapsed dt_years[:, t]
            if t > 0:
                dt_step = dt_years[:, t].view(B, 1, 1).clamp(min=0.0, max=5.0)
                z, alpha_t = self._rk4_step(z, dt_step, u_drugs[:, t - 1, :], c_demo)
            else:
                alpha_t = self.ode_func.compute_coupling_weights(z)
            coupling_history.append(alpha_t)

            # 2. Observation-gated update at time t (only updates compartments with >=1 real lab!)
            z_next = []
            for idx, name in enumerate(ORGAN_NAMES):
                x_t = organ_obs[name][:, t, :]
                m_t = organ_mask[name][:, t, :]
                has_obs = (m_t.sum(dim=-1, keepdim=True) > 0).float()  # [B, 1]

                enc = self.obs_encoders[name](torch.cat([x_t * m_t, m_t], dim=-1))
                z_upd = self.obs_gru_cells[name](enc, z[:, idx, :])
                z_i = has_obs * z_upd + (1.0 - has_obs) * z[:, idx, :]
                z_next.append(z_i)
            z = torch.stack(z_next, dim=1)

        # Readout at landmark time T-1
        z_flat = z.reshape(B, -1)
        readout_in = torch.cat([z_flat, c_demo, u_drugs[:, -1, :]], dim=-1)
        hazard_logits = self.hazard_head(readout_in).view(
            B, self.cfg.num_time_bins, self.cfg.num_competing_events
        )
        # Cause-specific discrete hazards in (0, 1) per bin
        hazards = torch.sigmoid(hazard_logits)
        # Cumulative incidence approximation over time bins (per-cause survival product)
        surv_prev = torch.cumprod(
            torch.cat([torch.ones(B, 1, self.cfg.num_competing_events, device=hazards.device), 1.0 - hazards[:, :-1, :]], dim=1),
            dim=1,
        )
        cif = torch.cumsum(surv_prev * hazards, dim=1)  # [B, num_time_bins, num_competing_events]

        return {
            "hazard_logits": hazard_logits,
            "hazards": hazards,
            "cif": cif,
            "final_organ_states": z,
            "coupling_trajectory": torch.stack(coupling_history, dim=1),  # [B, T, K, K]
        }


def discrete_survival_nll_loss(
    hazard_logits: torch.Tensor,
    event_bin: torch.Tensor,
    event_occurred: torch.Tensor,
    at_risk_mask: torch.Tensor,
) -> torch.Tensor:
    """
    Right-censored discrete-time cause-specific negative log-likelihood loss.
    Args:
        hazard_logits:  [B, num_bins, K]
        event_bin:      [B, K] int64 index in [0, num_bins-1] of event or censoring bin
        event_occurred: [B, K] float {0, 1} (1 if cause k occurred, 0 if censored or competing event)
        at_risk_mask:   [B, K] float {0, 1} (0 if prevalent disease at landmark -> excluded!)
    """
    B, num_bins, K = hazard_logits.shape
    device = hazard_logits.device
    bin_idx = torch.arange(num_bins, device=device).view(1, num_bins, 1)  # [1, T, 1]
    eb = event_bin.unsqueeze(1)  # [B, 1, K]

    # Active bins up to event/censoring bin
    valid_bin = (bin_idx <= eb).float() * at_risk_mask.unsqueeze(1)
    # Target is 1 ONLY at the exact event bin when event_occurred == 1
    targets = ((bin_idx == eb).float() * event_occurred.unsqueeze(1))

    bce = F.binary_cross_entropy_with_logits(hazard_logits, targets, reduction="none")
    denom = valid_bin.sum().clamp(min=1.0)
    return (bce * valid_bin).sum() / denom

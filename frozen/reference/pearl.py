import numpy as np
import pandas as pd


class PEARLSampler:
    """
    Causal episode-aware SLA-aware telemetry retention procedure of PEARL.

    This implementation follows the design in the paper (Sections "Problem
    Formulation" and "PEARL Design") and the pseudocode in Algorithm 1
    (``algo.tex``):

      1. Signed, direction-aware SLA margin r_i(t) and a bounded sigmoid
         SLA-risk state z_i^S(t) = sigma(gamma_i * r_i(t)).
      2. Bounded temporal structural states z_i^I, z_i^D, z_i^B and their
         [0, 1)-normalization via z / (1 + z).
      3. Policy-aware operational significance
         O_i(t) = kappa_i * S_i(t) + (1 + zeta * kappa_i) * z_i^S(t).
      4. A bounded calibration phase (W_init observations) that establishes
         a non-degenerate normal-state reference without creating episodes.
      5. A pre-update (causal) adaptive decision boundary
         tau_i^-(t) = m_i(t-1) + lambda_i * d_i(t-1).
      6. Episode-aware retention: onset/recovery detection from the sign of
         r_i(t), an active-episode transition tracker that records the
         worst-risk marker, a safe-calm indicator for episode termination,
         and controlled re-stabilization of the baseline/statistics when a
         safe structural episode ends.
      7. A three-branch SLA-adaptive heartbeat interval update and an
         active-episode heartbeat cap H_i^act.

    The class exposes the same ``sample_stream(series) -> DataFrame`` interface
    used by the rest of the benchmark (``main.py``, ``metrics.py``), and does
    not perform its own signal reconstruction (i.e. it relies on the default
    linear-interpolation reconstruction in ``metrics.reconstruct_signal``).
    """

    __slots__ = (
        # --- config-derived read-only scalars ---
        "cfg", "w",
        "alpha", "beta", "epsilon",
        "kappa", "lambda_max", "lambda_min", "lambda_i",
        "sla_limit", "sla_direction", "gamma", "zeta",
        "enable_sla_risk", "enable_boundary_guards",
        "enable_transition_marker", "protect_baseline",
        "_record_trace",
        "I_min", "H_max", "H_i", "H_act",
        "rho_active", "rho_stable",
        "deadband", "delta_calm", "L_calm", "d0",
        "warmup_points",
        # --- 13 persistent per-stream controller variables ---
        "n_i", "x_prev", "x_last", "t_last_s",
        "mu_i", "s_i", "r_prev", "m_i", "d_i",
        "I_i", "b_i", "c_i", "phi",
        # --- diagnostic buffers (may be None) ---
        "export_tags", "controller_trace", "marker_commits",
    )

    def __init__(self, config: dict):
        self.cfg = config

        # --- structural weights w_i^k, k in {I, D, B} -----------------------
        self.w = config["weights"].copy()

        # --- statistic smoothing coefficients --------------------------------
        self.alpha = float(config.get("ema_alpha", 0.95))        # baseline EMA
        self.beta = float(config.get("threshold_beta", 0.95))    # m_i, d_i EMA
        self.epsilon = float(config.get("epsilon", 1e-6))

        # --- policy-aware importance kappa_i and decision margin lambda_i ---
        self.kappa = float(config.get("kappa", 0.85))
        self.lambda_max = float(config.get("lambda_max", 3.0))
        self.lambda_min = float(config.get("lambda_min", 1.0))
        self.lambda_i = self.lambda_max - self.kappa * (self.lambda_max - self.lambda_min)

        # --- SLA threshold and direction (vartheta_i^SLA, q_i) --------------
        self.sla_limit = config.get("sla_limit", None)
        self.sla_direction = config.get("sla_direction", "upper")
        self.gamma = float(config.get("gamma", 6.0))
        self.zeta = float(config.get("zeta", 0.5))

        # Explicit ablation switches. Defaults preserve the full PEARL path;
        # the benchmark toggles exactly one mechanism per variant.
        self.enable_sla_risk = bool(config.get("enable_sla_risk", True))
        self.enable_boundary_guards = bool(config.get("enable_boundary_guards", True))
        self.enable_transition_marker = bool(config.get("enable_transition_marker", True))
        self.protect_baseline = bool(config.get("protect_baseline", True))

        # Diagnostic trace toggle. The per-observation controller_trace and
        # export_tags buffers exist only to support downstream figure/ablation
        # analysis (e.g. explaining why each record was retained). They are
        # not part of the algorithm's bounded controller state. Setting
        # ``record_trace=False`` (e.g. in memory-footprint benchmarks) skips
        # populating these buffers so the measured RSS reflects only the
        # scalar controller variables, not the diagnostic log. Retention
        # decisions are unaffected.
        self._record_trace = bool(config.get("record_trace", True))

        # --- heartbeat bounds H_min, H_i, H_i^act, rho_a, rho_s --------------
        self.I_min = int(config.get("heartbeat_min", 2))
        self.H_max = int(config.get("heartbeat_max", 30))
        self.H_i = max(self.I_min, int(self.H_max - self.kappa * (self.H_max - self.I_min)))
        self.H_act = int(config.get("heartbeat_active_max", max(self.I_min, self.H_i // 2)))
        self.H_act = max(self.I_min, min(self.H_act, self.H_i))
        self.rho_active = float(config.get("rho_active", 1.2))
        self.rho_stable = float(config.get("rho_stable", 1.8))

        # --- episode-control parameters (delta_calm, L_calm, d0) -------------
        self.deadband = float(config.get("deadband_ratio", 0.0))
        self.delta_calm = float(config.get("delta_calm", 0.05))
        self.L_calm = int(config.get("L_calm", 5))
        self.d0 = float(config.get("d0", 0.05))

        # --- bounded calibration length W_init --------------------------------
        self.warmup_points = int(config.get("warmup_points", 100))

        self._reset_state()

    # ------------------------------------------------------------------ #
    # Internal state management
    # ------------------------------------------------------------------ #
    def _reset_state(self):
        self.n_i = 0                # calibration counter
        self.x_prev = None          # x_i(t-1)
        self.x_last = None          # x_i^last (latest retained value)
        self.t_last_s = -1          # t_i^s (latest retention time)
        self.mu_i = None            # normal operating baseline mu_i(t-1)
        self.s_i = None             # local scale s_i(t-1)
        self.r_prev = None          # r_i(t-1), signed SLA margin
        self.m_i = None             # significance mean m_i(t)
        self.d_i = self.d0          # significance dispersion d_i(t)
        self.I_i = self.I_min       # current heartbeat interval
        self.b_i = 0                # active-episode flag
        self.c_i = 0                # calm counter
        self.phi = None             # transition tracker (O_max, zS_max, x_max, t_max)

    # ------------------------------------------------------------------ #
    # State computations
    # ------------------------------------------------------------------ #
    def _signed_margin(self, x):
        """Signed, dimensionless SLA margin r_i(t) (Eq. signed_margin)."""
        if self.sla_limit is None or self.sla_limit <= 0:
            # No configured SLA threshold: always "safely" below the boundary.
            return -1.0
        theta = float(self.sla_limit)
        denom = max(theta, self.epsilon)
        if self.sla_direction == "lower":
            return (theta - float(x)) / denom
        return (float(x) - theta) / denom

    @staticmethod
    def _sigmoid(u):
        # Numerically stable sigmoid.
        u = np.clip(u, -60.0, 60.0)
        return 1.0 / (1.0 + np.exp(-u))

    def _sla_risk(self, r):
        """Bounded, direction-aware SLA risk z_i^S(t) = sigma(gamma_i * r_i(t))."""
        return float(self._sigmoid(self.gamma * r))

    @staticmethod
    def _normalize(z):
        """Bounded normalization z / (1 + z) for temporal structural states."""
        z = max(float(z), 0.0)
        return z / (1.0 + z)

    def _structural_states(self, x):
        """Instantaneous, retained-drift, and baseline-deviation states."""
        zI = 0.0 if self.x_prev is None else abs(x - self.x_prev) / max(self.s_i, self.epsilon)
        zD = 0.0 if self.x_last is None else abs(x - self.x_last) / max(self.s_i, self.epsilon)
        zB = 0.0 if self.mu_i is None else abs(x - self.mu_i) / max(self.s_i, self.epsilon)
        return zI, zD, zB

    def _significance(self, x, r, zS):
        """Compute S_i(t) and O_i(t) from the current observation."""
        zI, zD, zB = self._structural_states(x)

        # Deadband: negligible relative change is treated as no structural evidence.
        if self.x_prev is not None:
            rel_change = abs(x - self.x_prev) / max(abs(self.x_prev), self.epsilon)
            if rel_change < self.deadband:
                zI = zD = zB = 0.0

        zI_t = self._normalize(zI)
        zD_t = self._normalize(zD)
        zB_t = self._normalize(zB)

        S = self.w["wI"] * zI_t + self.w["wD"] * zD_t + self.w["wB"] * zB_t
        O = self.kappa * S + (1.0 + self.zeta * self.kappa) * zS
        return O, S, (zI_t, zD_t, zB_t)

    # ------------------------------------------------------------------ #
    # Main entry point
    # ------------------------------------------------------------------ #
    def sample_stream(self, series: pd.Series) -> pd.DataFrame:
        values = np.asarray(series.values, dtype=float)
        n = len(values)
        if n == 0:
            return pd.DataFrame({"index": [], "value": [], "export_index": []})

        self._reset_state()
        self._record_trace = bool(getattr(self, "_record_trace", True))

        retained_records = {}  # observation index -> (value, first export index)
        self.marker_commits = [] if self._record_trace else None
        # Optional diagnostic trace of *why* each record was retained. This is
        # purely for illustration/analysis (e.g. Figure "episode_retention")
        # and does not influence the retention decision itself. Skipped when
        # ``record_trace=False`` to keep the controller's memory footprint
        # bounded in scalability benchmarks.
        self.export_tags = {} if self._record_trace else None
        # Diagnostic controller trace used by controlled replay validation.
        # It records decisions after they are made and never feeds back into
        # retention, thresholding, or state updates.
        self.controller_trace = [] if self._record_trace else None

        def export(t, x, tag="heartbeat"):
            retained_records.setdefault(int(t), (float(x), int(current_index)))
            if self._record_trace:
                self.export_tags[int(t)] = tag

        for current_index in range(n):
            t = current_index
            x = values[t]

            # ---------------------------------------------------------- #
            # Calibration phase (n_i == 0): initialize state at the very
            # first observation and export it unconditionally.
            # ---------------------------------------------------------- #
            if self.n_i == 0:
                self.x_prev = x
                self.x_last = x
                self.t_last_s = t
                self.mu_i = x
                self.s_i = max(abs(x), self.epsilon)

                r = self._signed_margin(x)
                zS = self._sla_risk(r) if self.enable_sla_risk else 0.0
                O = (1.0 + self.zeta * self.kappa) * zS

                self.m_i = O
                self.d_i = self.d0
                self.n_i = 1
                self.r_prev = r

                export(t, x, tag="calibration")
                continue

            # ---------------------------------------------------------- #
            # Common per-observation state computation
            # ---------------------------------------------------------- #
            r = self._signed_margin(x)
            zS = self._sla_risk(r)
            O, S, _ = self._significance(x, r, zS)

            # ---------------------------------------------------------- #
            # Bounded calibration phase (n_i < W_init): export every point,
            # update statistics and baseline, but never create an episode.
            # ---------------------------------------------------------- #
            if self.n_i < self.warmup_points:
                m_prev = self.m_i
                self.m_i = self.beta * m_prev + (1.0 - self.beta) * O
                self.d_i = self.beta * self.d_i + (1.0 - self.beta) * abs(O - m_prev)
                self.d_i = max(self.d_i, 1e-4)

                self.mu_i = self.alpha * self.mu_i + (1.0 - self.alpha) * x
                self.s_i = max(abs(self.mu_i), self.epsilon)

                self.x_last = x
                self.t_last_s = t
                self.x_prev = x
                self.r_prev = r
                self.n_i += 1

                export(t, x, tag="calibration")
                continue

            # ---------------------------------------------------------- #
            # Post-calibration causal decision path
            # ---------------------------------------------------------- #
            b_prev = self.b_i  # b_i^-(t): episode state before this observation

            tau_minus = self.m_i + self.lambda_i * self.d_i  # pre-update threshold
            g_sig = O > tau_minus
            g_on = self.enable_boundary_guards and (self.r_prev < 0) and (r >= 0)
            g_rec = self.enable_boundary_guards and (self.r_prev >= 0) and (r < 0)
            g_crit = g_sig or g_on or g_rec
            g_calm = (r < 0) and (self._normalize(
                0.0 if self.x_prev is None else abs(x - self.x_prev) / max(self.s_i, self.epsilon)
            ) <= self.delta_calm)

            # --- transition tracker update (only while already active) -----
            if b_prev == 1 and self.phi is not None:
                O_max, zS_max, x_max, t_max = self.phi
                if (O > O_max) or (O == O_max and zS > zS_max):
                    self.phi = (O, zS, x, t)

            # --- episode start / calm-counter update ------------------------
            start = g_on or (g_sig and b_prev == 0)
            if start:
                self.b_i = 1
                self.c_i = 0
                self.phi = (O, zS, x, t)
            elif b_prev == 1 and g_calm:
                self.c_i = min(self.c_i + 1, self.L_calm)
            elif b_prev == 1:
                self.c_i = 0

            end = g_rec or (b_prev == 1 and self.c_i == self.L_calm)

            # --- heartbeat interval update (three exhaustive branches) -----
            if g_crit:
                self.I_i = self.I_min
            elif (self.m_i < O) and (O <= tau_minus):
                self.I_i = min(int(np.ceil(self.rho_active * self.I_i + 1.0)), self.H_i)
            else:  # O <= m_i
                self.I_i = min(int(np.ceil(self.rho_stable * self.I_i + 1.0)), self.H_i)

            h_i = (t - self.t_last_s) >= self.I_i
            h_act = (t - self.t_last_s) >= self.H_act

            retain = (
                g_on or g_rec
                or (b_prev == 1 and h_act)
                or (b_prev == 0 and (g_sig or h_i))
            )

            # --- export logic -------------------------------------------------
            # Diagnostic tag assigned to *this* observation's own export (the
            # transition-marker export, when it occurs, is tagged separately
            # below as "worst_risk"). Priority: onset > recovery > active-episode
            # heartbeat > stable/idle heartbeat.
            if start:
                own_tag = "onset"
            elif g_rec:
                own_tag = "recovery"
            elif b_prev == 1:
                own_tag = "heartbeat_active"
            else:
                own_tag = "heartbeat_stable"

            if end:
                if self.enable_transition_marker and self.phi is not None:
                    _, _, x_max, t_max = self.phi
                    if self.marker_commits is not None:
                        self.marker_commits.append((int(t_max), int(t), t_max in retained_records))
                    if t_max != t:
                        export(t_max, x_max, tag="worst_risk")
                export(t, x, tag=own_tag)
                retain = True
                self.b_i = 0
                self.c_i = 0
                self.phi = None

                if not g_rec:
                    # Controlled re-stabilization of a completed safe episode.
                    self.mu_i = x
                    self.s_i = max(abs(self.mu_i), self.epsilon)
                    self.m_i = (1.0 + self.zeta * self.kappa) * zS
                    self.d_i = self.d0
            elif retain:
                export(t, x, tag=own_tag)

            if retain:
                self.x_last = x
                self.t_last_s = t

            # --- normal-state statistic update (gated) ------------------------
            if self.protect_baseline and g_crit:
                pass  # heartbeat already reset above; normal reference is frozen
            elif (not end) and (b_prev == 0 or not self.protect_baseline):
                m_prev = self.m_i
                self.m_i = self.beta * m_prev + (1.0 - self.beta) * O
                self.d_i = self.beta * self.d_i + (1.0 - self.beta) * abs(O - m_prev)
                self.d_i = max(self.d_i, 1e-4)

                self.mu_i = self.alpha * self.mu_i + (1.0 - self.alpha) * x
                self.s_i = max(abs(self.mu_i), self.epsilon)

            if self._record_trace:
                self.controller_trace.append({
                    "index": int(t),
                    # Current operational state
                    "r": float(r),
                    "significance": float(O),
                    "structural_significance": float(S),
                    "sla_risk": float(zS),
                    # Causal decision boundary
                    "threshold": float(tau_minus),
                    # Episode / transition state
                    "episode_before": int(b_prev),
                    "episode_after": int(self.b_i),
                    "onset_guard": bool(g_on),
                    "recovery_guard": bool(g_rec),
                    "significance_guard": bool(g_sig),
                    "critical_guard": bool(g_crit),
                    "calm_guard": bool(g_calm),
                    "started": bool(start),
                    "ended": bool(end),
                    "calm_count": int(self.c_i),
                    # Adaptive heartbeat
                    "heartbeat_interval": int(self.I_i),
                    "heartbeat_stable": bool(h_i),
                    "heartbeat_active": bool(h_act),
                    # Actual retention decision
                    "retained": bool(retain),
                    "tag": self.export_tags.get(int(t), ""),
                    # Diagnostic baseline snapshot
                    "mu_after": float(self.mu_i),
                })
            self.x_prev = x
            self.r_prev = r

        sorted_items = sorted(retained_records.items(), key=lambda kv: kv[0])
        sampled_indices = [idx for idx, _ in sorted_items]
        sampled_values = [record[0] for _, record in sorted_items]
        export_indices = [record[1] for _, record in sorted_items]
        return pd.DataFrame({"index": sampled_indices, "value": sampled_values,
                             "export_index": export_indices})
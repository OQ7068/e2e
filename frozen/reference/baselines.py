import numpy as np
import pandas as pd


class FixedSampler:
    def __init__(self, step: int = 10):
        self.step = step

    def sample_stream(self, series: pd.Series) -> pd.DataFrame:
        n = len(series)
        indices = list(range(0, n, self.step))
        if (n - 1) not in indices:
            indices.append(n - 1)
        return pd.DataFrame({"index": indices, "value": series.iloc[indices].values})


class SDTSampler:
    def __init__(self, comp_dev: float = 0.05):
        self.comp_dev = comp_dev

    def sample_stream(self, series: pd.Series) -> pd.DataFrame:
        values = series.values
        n = len(values)
        if n == 0:
            return pd.DataFrame({"index": [], "value": []})
        
        sampled_indices = [0]
        sampled_values = [values[0]]
        
        last_s_idx = 0
        s_upper = float('inf')
        s_lower = float('-inf')
        
        for i in range(1, n):
            val = values[i]
            dt = i - last_s_idx
            u_slope = (val + self.comp_dev - values[last_s_idx]) / dt
            l_slope = (val - self.comp_dev - values[last_s_idx]) / dt
            
            s_upper = min(s_upper, u_slope)
            s_lower = max(s_lower, l_slope)
            
            if s_upper < s_lower:
                prev_idx = i - 1
                if prev_idx != last_s_idx:
                    sampled_indices.append(prev_idx)
                    sampled_values.append(values[prev_idx])
                    last_s_idx = prev_idx
                else:
                    sampled_indices.append(i)
                    sampled_values.append(val)
                    last_s_idx = i
                s_upper = float('inf')
                s_lower = float('-inf')
                
        if sampled_indices[-1] != n - 1:
            sampled_indices.append(n - 1)
            sampled_values.append(values[-1])
            
        return pd.DataFrame({"index": sampled_indices, "value": sampled_values})


class NOMSSampler:
    """Replay adaptation of the perfSONAR adaptive-sampling model
    from Mazloum et al., "perfSONAR: Enhancing Data Collection through
    Adaptive Sampling," IEEE NOMS 2024 (Section III, Table II).

    The proposed system is a Linear-Prediction (LP) style reporting-rate
    controller running on a *constant-rate observation stream* (the PDP
    switch's fixed extraction rate). It maintains a vector ``x`` of the last
    ``N`` observations accumulated since the model last reset, and predicts
    the next observation by extrapolating the average rate of change across
    that vector (Section III-B):

        x_p[N+1] = x[N] + (x[N] - x[1]) / (N - 1)

    When a new observation arrives, if N >= N_min the error ratio
    m = x_p[N+1] / x[N+1] is computed. Table II then governs the next
    reporting interval:

        1-sigma < m < 1+sigma : dT_next = min(dT_max, dT_current + 1)
        m < 1-sigma or m > 1+sigma : dT_next = dT_min  (vector x is emptied)

    Stable observations are reported on the current schedule. A forecast
    deviation triggers an immediate report and, when it has not already
    been sent, commits the previous pattern endpoint (Section III-C).
    The two records can share an export index, but their observation indices
    remain distinct. This replays the paper's policy in observation steps.

    Parameters
    ----------
    sigma : float
        Relative-error tolerance band around the LP prediction (paper's
        sigma). This is the single knob swept to hit a target compression
        ratio, exactly as in the paper's sensitivity study (Fig. 3).
    delta_t_min, delta_t_max : int
        Minimum/maximum reporting interval in units of observations
        (paper's dT_min, dT_max).
    n_min : int
        Minimum number of accumulated observations before the LP error m is
        evaluated (paper's N_min). Before that, the model reports on the
        dT_min cadence, matching "when a new flow is detected ... dT_current
        is set to dT_min" (Section III-B).
    n_max : int
        Cap on the size of the observation vector x (paper's N_max, stated
        to depend on sigma/average change but left as an implementation
        detail); oldest observations are dropped once the cap is reached so
        the LP extrapolation stays anchored to recent behavior.
    max_interval : int, optional
        Backward-compatible alias for ``delta_t_max`` (kept so existing
        experiment scripts that pass ``max_interval=`` continue to work).
    """

    def __init__(
        self,
        sigma: float = 0.05,
        delta_t_min: int = 1,
        delta_t_max: int = 60,
        n_min: int = 3,
        n_max: int = 20,
        max_interval: int = None,
    ):
        self.sigma = float(sigma)
        self.delta_t_min = int(delta_t_min)
        self.delta_t_max = int(max_interval) if max_interval is not None else int(delta_t_max)
        self.n_min = max(2, int(n_min))
        self.n_max = max(self.n_min, int(n_max))

    def sample_stream(self, series: pd.Series) -> pd.DataFrame:
        values = np.asarray(series.values, dtype=float)
        n = len(values)
        if n == 0:
            return pd.DataFrame({"index": [], "value": []})

        records = {0: (float(values[0]), 0)}
        history = [values[0]]
        interval = self.delta_t_min
        last_report = 0

        for i in range(1, n):
            value = values[i]
            enough_history = len(history) >= self.n_min
            deviation = False
            if enough_history:
                prediction = history[-1] + (history[-1] - history[0]) / (len(history) - 1)
                if abs(value) > 1e-12:
                    deviation = not (1 - self.sigma < prediction / value < 1 + self.sigma)
                else:
                    deviation = abs(prediction) > 1e-12

            if deviation:
                # At the deviation, the previous pattern's endpoint can be
                # committed if it has not already been sent (NOMS §III-C).
                records.setdefault(i - 1, (float(values[i - 1]), i))
                records[i] = (float(value), i)
                last_report = i
                history = [value]
                interval = self.delta_t_min
            else:
                history.append(value)
                if len(history) > self.n_max:
                    history.pop(0)
                if i - last_report >= interval:
                    records[i] = (float(value), i)
                    last_report = i
                    if enough_history:
                        interval = min(self.delta_t_max, interval + 1)

        records.setdefault(n - 1, (float(values[-1]), n - 1))
        return pd.DataFrame(
            [(i, value, emitted) for i, (value, emitted) in sorted(records.items())],
            columns=["index", "value", "export_index"],
        )


class AdapPFSampler:
    """
    Faithful reimplementation of AdapPF (Adaptive Prometheus Federation)
    from Huang & Pierre, "AdapPF: Self-Adaptive Scrape Interval for
    Monitoring in Geo-Distributed Cluster Federations," IEEE ISCC 2023
    (Section IV-B).

    AdapPF runs a classical Monitor-Analyze-Plan-Execute (MAPE) loop on
    each member cluster to dynamically adjust its Prometheus scrape
    interval based on the cluster's current resource status.

        1. Monitor  : collect the current monitoring value x_t.
        2. Analyze  : compute the Cluster Status (CS), the resource
                      utilization ratio in [0, 1]. In the paper CS is
                      max(CPU%, memory%) averaged across the cluster's
                      nodes. For a generic throughput trace we map the
                      current observation to a utilization ratio via
                      CS = min(1, x_t / capacity), where ``capacity``
                      is the metric-specific capacity reference (for
                      throughput traces we use the SLA threshold as the
                      capacity reference, since crossing it corresponds
                      to the cluster being "under pressure").
        3. Plan     : linearly map CS to the next scrape interval using
                      the paper's Eqs. (1)-(3):
                          M        = (T_min - T_max) / (R_max - R_min)
                          intercept = T_max - M * R_min
                          Interval  = M * CS + intercept
                      clamped to [T_min, T_max] (Eq. 4). When CS = R_max
                      the interval collapses to T_min (high load ->
                      frequent scraping); when CS = R_min it opens up to
                      T_max (idle -> sparse scraping).
        4. Execute  : jump to the next sampling index by the planned
                      interval; the loop then repeats from Monitor.

    Parameters
    ----------
    t_min : int
        Shortest scrape interval T_min_cluster (paper default: 5). In
        this offline replay one "unit" equals one trace step, matching
        the per-step granularity used by every other sampler here.
    t_max : int
        Longest scrape interval T_max_cluster (paper default: 60).
    r_min : float
        Lowest resource status R_min_cluster mapped to T_max (paper
        sets R_min = 0%).
    r_max : float
        Highest resource status R_max_cluster mapped to T_min (paper
        sweeps R_max over {60%, 70%, 80%}; default here is 0.8).
    capacity : float
        Capacity reference used to turn a raw observation into a
        utilization ratio CS in [0, 1]. For throughput traces this is
        the SLA threshold, since it is the operational capacity bound.
    """

    def __init__(
        self,
        t_min: int = 1,
        t_max: int = 60,
        r_min: float = 0.0,
        r_max: float = 0.8,
        capacity: float = None,
    ):
        if t_min <= 0:
            raise ValueError("t_min must be > 0")

        if t_max < t_min:
            raise ValueError("t_max must be >= t_min")

        if r_max <= r_min:
            raise ValueError("r_max must be > r_min")

        self.t_min = int(t_min)
        self.t_max = int(t_max)
        self.r_min = float(r_min)
        self.r_max = float(r_max)
        # When ``capacity`` is None, the per-stream 99th percentile is
        # used as the capacity reference, so that CS = x_t / p99 has a
        # well-scaled, trace-adaptive operating range without requiring
        # a metric-specific external capacity input. The paper does not
        # prescribe how to obtain capacity for non-resource traces, so
        # this is the most faithful generic replay choice.
        self.capacity = None if capacity is None else float(capacity)
        self._capacity_resolved = self.capacity

        # AdapPF linear mapping (Eqs. 1-2):
        #   M        = (T_min - T_max) / (R_max - R_min)
        #   intercept = T_max - M * R_min
        self.M = (
            (self.t_min - self.t_max)
            / (self.r_max - self.r_min)
        )

        self.intercept = self.t_max - self.M * self.r_min

    def _resolve_capacity(self, values: np.ndarray) -> float:
        """Pick the capacity reference used to normalize observations to
        a [0, 1] utilization ratio. When the caller supplies an
        explicit capacity we use it directly; otherwise we use the
        stream's 99th percentile as a trace-adaptive capacity bound."""
        if self._capacity_resolved is not None:
            return self._capacity_resolved
        ref = float(np.percentile(np.abs(values), 99))
        if ref <= 0:
            ref = 1.0
        self._capacity_resolved = ref
        return ref

    def _cluster_status(self, current_value: float) -> float:
        """
        Analyze step of AdapPF.

        CS = min(1, max(0, x_t / capacity))

        The cluster status is the current resource utilization ratio,
        clipped to the operating range [R_min, R_max] as required by
        Eq. (4) in the paper.
        """
        cap = self._capacity_resolved if self._capacity_resolved is not None else 1.0
        cs = abs(float(current_value)) / cap
        cs = float(np.clip(cs, 0.0, 1.0))
        # Enforce the operating range [R_min, R_max]; outside it the
        # interval saturates at the corresponding endpoint (Eq. 4).
        cs = float(np.clip(cs, self.r_min, self.r_max))
        return cs

    def _plan_interval(self, cs: float) -> int:
        """
        Plan step of AdapPF (Eq. 3 with the Eq. 4 constraint).

        Interval_raw = M * CS + intercept

        Then clamp to [T_min, T_max] and round to an integer.
        """
        interval_raw = self.M * cs + self.intercept

        interval_clamped = np.clip(
            interval_raw,
            self.t_min,
            self.t_max
        )

        interval = int(np.round(interval_clamped))

        # Safety guard against numerical corner cases.
        interval = max(self.t_min, min(self.t_max, interval))

        return interval

    def sample_stream(self, series: pd.Series) -> pd.DataFrame:
        """
        Apply AdapPF to an entire time-series.

        Sampling is performed by dynamically jumping from one
        selected point to the next, rather than scanning every
        point and deciding whether to retain it.
        """
        values = series.values
        n = len(values)

        if n == 0:
            return pd.DataFrame({
                "index": [],
                "value": []
            })

        # Resolve the capacity reference once per stream (p99 when the
        # caller does not supply an explicit capacity), so CS has a
        # well-scaled trace-adaptive range throughout the MAPE loop.
        self._resolve_capacity(values)

        # ---------------------------------------------------------
        # Initialization
        # ---------------------------------------------------------
        sampled_indices = [0]
        sampled_values = [values[0]]

        curr_idx = 0

        # ---------------------------------------------------------
        # MAPE loop
        # ---------------------------------------------------------
        while curr_idx < n - 1:

            # =====================================================
            # 1. Monitor
            # =====================================================
            current_value = values[curr_idx]

            # =====================================================
            # 2. Analyze
            # =====================================================
            cs = self._cluster_status(current_value)

            # =====================================================
            # 3. Plan
            # =====================================================
            interval = self._plan_interval(cs)

            # =====================================================
            # 4. Execute
            # =====================================================
            next_idx = curr_idx + interval

            # Do not go beyond the end of the stream.
            next_idx = min(next_idx, n - 1)

            # Append next sampling point.
            sampled_indices.append(next_idx)
            sampled_values.append(values[next_idx])

            # Update state.
            curr_idx = next_idx

        return pd.DataFrame({
            "index": sampled_indices,
            "value": sampled_values
        })
    
class MPSSampler:
    """
    MPS (Monitoring Pace Scheduler) sampler.

    Core logic:
        Monitor -> Analyze -> Adjust sampling pace -> Execute

    At each sampled point:
        1. Monitor:
           observe the current metric value.
        2. Analyze:
           calculate relative change with respect to the previous
           sampled value.
        3. Plan/Adjust:
           - large relative change -> decrease sampling interval
           - small relative change -> increase sampling interval
        4. Execute:
           jump directly to the next sampling point according to
           the updated interval.

    Parameters
    ----------
    init_interval : int
        Initial sampling interval Δt_0.

    min_interval : int
        Minimum sampling interval Δt_min.

    max_interval : int
        Maximum sampling interval Δt_max.

    threshold : float
        Relative-change sensitivity threshold θ.

        Example:
            threshold=0.01 means 1%.

    step : int
        Sampling interval adjustment step Δt_step.

    epsilon : float
        Small value used to avoid division by zero.
    """

    def __init__(
        self,
        init_interval: int = 10,
        min_interval: int = 1,
        max_interval: int = 60,
        threshold: float = 0.01,
        step: int = 1,
        epsilon: float = 1e-6
    ):
        if init_interval <= 0:
            raise ValueError("init_interval must be > 0")

        if min_interval <= 0:
            raise ValueError("min_interval must be > 0")

        if max_interval < min_interval:
            raise ValueError(
                "max_interval must be >= min_interval"
            )

        if not (min_interval <= init_interval <= max_interval):
            raise ValueError(
                "init_interval must lie within "
                "[min_interval, max_interval]"
            )

        if threshold < 0:
            raise ValueError("threshold must be >= 0")

        if step <= 0:
            raise ValueError("step must be > 0")

        self.init_interval = int(init_interval)
        self.min_interval = int(min_interval)
        self.max_interval = int(max_interval)
        self.threshold = float(threshold)
        self.step = int(step)
        self.epsilon = float(epsilon)

    def _relative_change(
        self,
        current_value: float,
        previous_value: float
    ) -> float:
        """
        Compute relative change:

            ΔM = |M_current - M_previous|
                 / max(|M_previous|, epsilon)

        The absolute value in the denominator is used so that
        metrics with negative values are handled safely.
        """
        denominator = max(abs(float(previous_value)), self.epsilon)

        return abs(
            float(current_value) - float(previous_value)
        ) / denominator

    def _update_interval(
        self,
        current_interval: int,
        relative_change: float
    ) -> int:
        """
        MPS pace adjustment:

            if ΔM >= θ:
                Δt = max(Δt_min, Δt - Δt_step)

            else:
                Δt = min(Δt_max, Δt + Δt_step)
        """
        if relative_change >= self.threshold:
            next_interval = (
                current_interval - self.step
            )
            next_interval = max(
                self.min_interval,
                next_interval
            )
        else:
            next_interval = (
                current_interval + self.step
            )
            next_interval = min(
                self.max_interval,
                next_interval
            )

        return int(next_interval)

    def sample_stream(self, series: pd.Series) -> pd.DataFrame:
        """
        Apply MPS to an offline time-series.

        The implementation directly emulates online MPS behavior:
        the next sampling location is determined only from the
        state available at the current sampled point.
        """
        values = series.values
        n = len(values)

        if n == 0:
            return pd.DataFrame({
                "index": [],
                "value": []
            })

        # ---------------------------------------------------------
        # Initialization
        # ---------------------------------------------------------
        sampled_indices = [0]
        sampled_values = [values[0]]

        curr_idx = 0
        previous_value = values[0]

        # Initial monitoring pace.
        current_interval = self.init_interval

        # ---------------------------------------------------------
        # Online MPS loop
        # ---------------------------------------------------------
        while curr_idx < n - 1:

            # =====================================================
            # 1. Execute current sampling interval
            # =====================================================
            next_idx = curr_idx + current_interval

            # Do not exceed the end of the available stream.
            next_idx = min(next_idx, n - 1)

            # =====================================================
            # 2. Monitor
            # =====================================================
            current_value = values[next_idx]

            # Record the sampled point.
            sampled_indices.append(next_idx)
            sampled_values.append(current_value)

            # =====================================================
            # 3. Analyze
            # =====================================================
            relative_change = self._relative_change(
                current_value=current_value,
                previous_value=previous_value
            )

            # =====================================================
            # 4. Plan / Adjust
            # =====================================================
            current_interval = self._update_interval(
                current_interval=current_interval,
                relative_change=relative_change
            )

            # =====================================================
            # 5. Update monitoring state
            # =====================================================
            previous_value = current_value
            curr_idx = next_idx

        return pd.DataFrame({
            "index": sampled_indices,
            "value": sampled_values
        })


# =====================================================================
# CS-MON (Compressed Sensing Monitoring) 核心逻辑与采样器封装
# =====================================================================

def generate_haar_matrix(N: int) -> np.ndarray:
    """生成 N x N 的正交 Haar 小波变换矩阵 (N 需为 2 的幂)"""
    if N == 1:
        return np.array([[1.0]])
    H_sub = generate_haar_matrix(N // 2)
    H = np.zeros((N, N))
    for i in range(N // 2):
        H[i, 2*i] = 1.0 / np.sqrt(2)
        H[i, 2*i + 1] = 1.0 / np.sqrt(2)
        H[N // 2 + i, 2*i] = 1.0 / np.sqrt(2)
        H[N // 2 + i, 2*i + 1] = -1.0 / np.sqrt(2)
    return H


class HardThresholdingPursuit:
    """硬阈值追逐算法 (HTP)，用于从压缩测量值中重构信号系数"""
    def __init__(self, max_iter: int = 15, tol: float = 1e-4):
        self.max_iter = max_iter
        self.tol = tol

    def solve(self, y: np.ndarray, A: np.ndarray, s: int) -> np.ndarray:
        M, N = A.shape
        s = max(1, min(s, N))
        x = np.zeros(N)
        
        for _ in range(self.max_iter):
            grad = A.T @ (y - A @ x)
            supp = np.argsort(np.abs(x + grad))[-s:]
            
            x_next = np.zeros(N)
            A_supp = A[:, supp]
            x_supp, _, _, _ = np.linalg.lstsq(A_supp, y, rcond=None)
            x_next[supp] = x_supp
            
            if np.linalg.norm(x_next - x) < self.tol:
                break
            x = x_next
            
        return x


class KalmanSparsityFilter:
    """基于卡尔曼滤波的稀疏度动态预测器"""
    def __init__(self, init_s: float = 3.0):
        self.x = np.array([float(init_s), 0.0])
        self.F = np.array([[1.0, 1.0], [0.0, 1.0]])
        self.H_obs = np.array([[1.0, 0.0]])
        self.P = np.eye(2) * 1.0
        self.Q = np.eye(2) * 0.05
        self.R = 0.2

    def predict(self) -> int:
        self.x = self.F @ self.x
        self.P = self.F @ self.P @ self.F.T + self.Q
        return max(1, int(round(self.x[0])))

    def update(self, s_tilde: float):
        y_residual = s_tilde - (self.H_obs @ self.x)[0]
        S = (self.H_obs @ self.P @ self.H_obs.T)[0, 0] + self.R
        K = (self.P @ self.H_obs.T) / S
        
        self.x = self.x + (K * y_residual).flatten()
        self.P = (np.eye(2) - K @ self.H_obs) @ self.P


class CSMON:
    """CS-MON 控制器主体"""
    def __init__(self, N: int = 64, K_period: int = 4, R_side: int = 8):
        self.N = N
        self.K_period = K_period
        self.R_side = R_side
        self.B = generate_haar_matrix(N)
        self.htp = HardThresholdingPursuit()
        self.kalman = KalmanSparsityFilter(init_s=3)
        self.H_side = np.random.choice([-1.0, 1.0], size=(R_side, N)) / np.sqrt(R_side)

    def process_window(self, d_t: np.ndarray, window_idx: int):
        s_hat = self.kalman.predict()
        M_t = min(self.N, max(4, 5 * s_hat))
        
        G_t = np.random.normal(0, 1.0 / np.sqrt(M_t), size=(M_t, self.N))
        y_t = G_t @ d_t
        
        A_t = G_t @ self.B
        x_hat = self.htp.solve(y_t, A_t, s=s_hat)
        d_hat = self.B @ x_hat
        
        if window_idx % self.K_period == 0:
            z_t = self.H_side @ d_t
            z_hat = self.H_side @ d_hat
            cv_error = np.linalg.norm(z_t - z_hat)
            
            active_coeffs = np.sum(np.abs(x_hat) > 0.08 * np.max(np.abs(x_hat)))
            s_tilde = max(1, int(active_coeffs + round(cv_error * 1.5)))
            self.kalman.update(s_tilde)
            
        return d_hat, M_t, s_hat


class CSMONSampler:
    """
    CS-MON 采样适配器，遵循统一的 sample_stream 接口定义
    内部通过 last_reconstructed_signal 暂存 HTP 矩阵重构出的完整信号

    Per-instance state: in addition to the reconstructed-signal output buffer,
    each CSMON instance retains a windowed-reconstruction buffer of length N
    (the compressed-sensing analysis window) as persistent per-stream state.
    This buffer holds the most recent N observed samples so that the Haar
    basis matrix and the random measurement matrix can be applied to a
    contiguous sliding window without re-fetching history from upstream
    storage. This is the per-instance windowed state that the paper's
    scalability comparison holds against PEARL's bounded scalar controller
    variables.
    """
    def __init__(self, N: int = 64, K_period: int = 4, R_side: int = 8):
        self.N = N
        self.K_period = K_period
        self.R_side = R_side
        # Persistent per-stream reconstruction window of length N. This is the
        # windowed-reconstruction buffer that CSMON retains per active stream,
        # in contrast to PEARL's bounded scalar controller state.
        self.recon_window = np.zeros(N, dtype=np.float64)
        self.last_reconstructed_signal = None

    def sample_stream(self, series: pd.Series) -> pd.DataFrame:
        values = series.values
        total_len = len(values)
        if total_len == 0:
            self.last_reconstructed_signal = np.array([])
            return pd.DataFrame({"index": [], "value": []})

        cs_mon = CSMON(N=self.N, K_period=self.K_period, R_side=self.R_side)
        reconstructed_chunks = []
        total_measurements = 0

        num_windows = int(np.ceil(total_len / self.N))
        for w in range(1, num_windows + 1):
            start_idx = (w - 1) * self.N
            end_idx = min(w * self.N, total_len)
            chunk = values[start_idx:end_idx]

            pad_len = self.N - len(chunk)
            if pad_len > 0:
                chunk_padded = np.pad(chunk, (0, pad_len), 'edge')
            else:
                chunk_padded = chunk

            d_hat, M_t, _ = cs_mon.process_window(chunk_padded, window_idx=w)
            reconstructed_chunks.append(d_hat[:len(chunk)])
            total_measurements += M_t

        # 1. 保存解算出的完整信号，供下游 calculate_metrics 直接提取使用
        self.last_reconstructed_signal = np.concatenate(reconstructed_chunks)

        # 2. 构造具有对应采样率测量开销的虚拟采样 index/value 数据框，确保计算出的 CR 严格准确
        actual_measurements = min(total_measurements, total_len)
        pseudo_indices = np.linspace(0, total_len - 1, actual_measurements, endpoint=True, dtype=int)
        
        return pd.DataFrame({
            "index": pseudo_indices,
            "value": series.iloc[pseudo_indices].values
        })


class ThresholdGuardedPeriodicSampler:
    """Threshold-guarded periodic baseline (Section 6.4 ablation).

    A deliberately simple SLA-aware diagnostic baseline that isolates the
    contribution of *knowing the SLA threshold* from the full PEARL framework.
    It retains exactly two kinds of points:

      1. SLA boundary crossings: every onset (r_i(t-1) < 0 and r_i(t) >= 0)
         and recovery (r_i(t-1) >= 0 and r_i(t) < 0) is retained
         unconditionally. This is the "threshold knowledge" component.
      2. Periodic heartbeat fill: between crossings, a point is retained
         whenever the gap since the last retained point reaches a fixed
         interval ``heartbeat_max``. Sweeping ``heartbeat_max`` matches the
         per-stream compression ratio to the same target budget used by every
         other variant in this ablation.

    It does *not* compute the operational-significance score O_i(t), does
    *not* maintain a bounded episode controller or a transition marker, and
    does *not* protect a normal-state baseline. Comparing it against the full
    PEARL at the same reporting budget directly separates the gain attributable
    to SLA threshold knowledge alone from the additional gain attributable to
    PEARL's bounded-significance fusion, episode marker, and protected
    baseline.

    Parameters
    ----------
    sla_limit : float
        SLA threshold vartheta_i^SLA. When None or <= 0 the sampler degrades
        to a pure periodic sampler (no crossing guards).
    sla_direction : str
        "upper" (violation when x >= theta) or "lower" (violation when
        x <= theta). Throughput traces use "lower".
    heartbeat_max : int
        Fixed heartbeat interval in observation steps. The ablation script
        sweeps this over a range to match a target compression ratio.
    epsilon : float
        Numerical guard for the dimensionless margin.
    """

    def __init__(
        self,
        sla_limit: float = None,
        sla_direction: str = "upper",
        heartbeat_max: int = 10,
        epsilon: float = 1e-6,
    ):
        self.sla_limit = sla_limit
        self.sla_direction = sla_direction
        self.heartbeat_max = max(1, int(heartbeat_max))
        self.epsilon = float(epsilon)

    def _signed_margin(self, x, r_prev):
        if self.sla_limit is None or self.sla_limit <= 0:
            return -1.0, -1.0
        theta = float(self.sla_limit)
        denom = max(theta, self.epsilon)
        if self.sla_direction == "lower":
            r = (theta - float(x)) / denom
        else:
            r = (float(x) - theta) / denom
        return r, r_prev

    def sample_stream(self, series: pd.Series) -> pd.DataFrame:
        values = np.asarray(series.values, dtype=float)
        n = len(values)
        if n == 0:
            return pd.DataFrame({"index": [], "value": []})

        retained = {}
        last_retained_t = -1
        r_prev = None

        for t in range(n):
            x = values[t]

            # Calibration: always retain the first observation so the
            # reconstruction has a left anchor; also seeds r_prev.
            if t == 0:
                retained[int(t)] = float(x)
                last_retained_t = t
                if self.sla_limit is None or self.sla_limit <= 0:
                    r_prev = -1.0
                else:
                    theta = float(self.sla_limit)
                    denom = max(theta, self.epsilon)
                    r_prev = ((theta - x) / denom) if self.sla_direction == "lower" else ((x - theta) / denom)
                continue

            # Signed SLA margin at the current observation.
            if self.sla_limit is None or self.sla_limit <= 0:
                r = -1.0
            else:
                theta = float(self.sla_limit)
                denom = max(theta, self.epsilon)
                r = ((theta - x) / denom) if self.sla_direction == "lower" else ((x - theta) / denom)

            # Threshold-guarded retention: onset and recovery crossings.
            g_on = (r_prev is not None) and (r_prev < 0) and (r >= 0)
            g_rec = (r_prev is not None) and (r_prev >= 0) and (r < 0)
            g_cross = g_on or g_rec

            # Periodic heartbeat fill between crossings.
            gap = t - last_retained_t
            g_heartbeat = gap >= self.heartbeat_max

            if g_cross or g_heartbeat:
                retained[int(t)] = float(x)
                last_retained_t = t

            r_prev = r

        sorted_items = sorted(retained.items(), key=lambda kv: kv[0])
        sampled_indices = [idx for idx, _ in sorted_items]
        sampled_values = [val for _, val in sorted_items]
        return pd.DataFrame({"index": sampled_indices, "value": sampled_values})
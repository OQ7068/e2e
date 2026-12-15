GLOBAL_CONFIG = {
    "stream_dir": "./streams",
    "time_col": "timestamp",
    "value_col": "value",
    "anomaly_col": "anomaly",
    "epsilon": 1e-6,
    "ema_alpha": 0.95,         # 基线 EMA 参数 alpha
    "threshold_beta": 0.95,    # 统计量 EMA 参数 beta (对应论文 beta)
    "warmup_points": 100,      # 校准阶段观测点数 W_init
    "gamma": 6.0,              # SLA 风险 sigmoid 敏感度 gamma_i (Eq. signed_margin -> z_i^S)
    "zeta": 0.5,               # 服务关键度与 SLA 风险的交互系数 zeta
    "d0": 0.05,                # 校准结束时统计量分散度的初始正常数 d_0
    "delta_calm": 0.05,        # 安全平静判据阈值 delta_calm（结构变化容忍度）
    "L_calm": 5,               # 结构性 episode 结束所需的连续平静点数 L_calm
    "heartbeat_active_ratio": 0.5,  # 活跃 episode 期间心跳上限 H_i^act 相对 H_i 的比例
}

METRIC_BASE_WEIGHTS = {
    "latency": {
        "wI": 0.40,
        "wD": 0.30,
        "wB": 0.30
    },
    "cpu": {
        "wI": 0.30,
        "wD": 0.30,
        "wB": 0.40
    },
    "memory": {
        "wI": 0.25,
        "wD": 0.35,
        "wB": 0.40
    },
    "throughput": {
        "wI": 0.30,
        "wD": 0.35,
        "wB": 0.35
    },
    "default": {
        "wI": 0.33,
        "wD": 0.33,
        "wB": 0.34
    }
}


class PEARLConfigBuilder:

    @staticmethod
    def build_config(
        metric_type: str,
        kappa: float = 0.85,
        sla_limit: float = None,
        **overrides
    ):

        base_w = METRIC_BASE_WEIGHTS.get(
            metric_type,
            METRIC_BASE_WEIGHTS["default"]
        )

        w_sum = sum(base_w.values())
        norm_w = {
            k: v / w_sum
            for k, v in base_w.items()
        }

        # SLA direction
        if metric_type == "throughput":
            sla_direction = "lower"
        else:
            sla_direction = "upper"

        # Heartbeat
        if metric_type in ["cpu", "latency"]:
            h_min = 2
            h_max = max(
                8,
                int(20 * (1.0 - 0.5 * kappa))
            )
            deadband = 0.005
        else:
            h_min = max(
                2,
                int(15 * (1.0 - 0.5 * kappa))
            )
            h_max = max(
                10,
                int(37 * (1.0 - 0.6 * kappa))
            )
            deadband = 0.0

        # Active-episode heartbeat cap H_i^act <= H_i (Section 4.4.2)
        heartbeat_active_max = max(
            h_min,
            int(round(h_max * GLOBAL_CONFIG["heartbeat_active_ratio"]))
        )

        return {
            **GLOBAL_CONFIG,

            "weights": norm_w,

            "kappa": kappa,
            "sla_limit": sla_limit,
            "sla_direction": sla_direction,

            # adaptive threshold (decision margin lambda_i, Section 3)
            "lambda_max": 3.0,
            "lambda_min": 1.0,

            # significance statistics
            "ema_alpha": 0.95,
            "threshold_beta": 0.95,

            # heartbeat (rho_stable > rho_active >= 1, Eq. heartbeat_update)
            "heartbeat_min": h_min,
            "heartbeat_max": h_max,
            "heartbeat_active_max": heartbeat_active_max,
            "rho_active": 1.2,
            "rho_stable": 1.8,

            "deadband_ratio": deadband,

            # SLA risk / episode-control parameters introduced in Section 4
            "gamma": GLOBAL_CONFIG["gamma"],
            "zeta": GLOBAL_CONFIG["zeta"],
            "d0": GLOBAL_CONFIG["d0"],
            "delta_calm": GLOBAL_CONFIG["delta_calm"],
            "L_calm": GLOBAL_CONFIG["L_calm"],

            # Caller-supplied overrides (e.g. record_trace=False for the
            # memory-footprint benchmark) take precedence over the defaults.
            **overrides,
        }
"""
lab4_runner.py - Исследовательский комплекс для ЛР №4 (постановка экспериментов с ИМ).
Основной отклик: длина очереди на покраску (paint_queue_length).
"""

from __future__ import annotations

import copy
import json
import logging
import math
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Type

import numpy as np
import pandas as pd
from scipy import optimize, stats

from core.base import ISimulationModel
from utils.metrics_summary import RunMetricsCalculator


class Lab4ExperimentRunner:
    """Выполняет 4 задачи постановки экспериментов с имитационной моделью для ЛР №4."""

    def __init__(self, config_path: str, model_cls: Type[ISimulationModel]):
        self.config_path = Path(config_path)
        self.model_cls = model_cls
        if not self.config_path.exists():
            raise FileNotFoundError(f"Файл конфигурации не найден: {self.config_path}")

        with open(self.config_path, "r", encoding="utf-8") as f:
            self.base_config = json.load(f)

        self.lab4_cfg = self.base_config.get("lab4_study", {})
        if not self.lab4_cfg:
            raise ValueError("Секция 'lab4_study' не найдена в конфигурации!")

        self.target_col: str = self.lab4_cfg.get("target_response", "paint_queue_length")
        self.target_label: str = self.lab4_cfg.get("target_response_label", "Длина очереди на покраску")
        self.alpha: float = float(self.lab4_cfg.get("alpha", 0.05))
        self.base_seed: int = int(self.base_config["simulation"]["seed"])

        self.output_dir = self._init_output_dir()
        self.silent_logger = logging.getLogger("Lab4Silent")
        self.silent_logger.setLevel(logging.CRITICAL)
        self.silent_logger.handlers.clear()
        self.silent_logger.addHandler(logging.NullHandler())

    def _init_output_dir(self) -> Path:
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        target_dir = Path("./data/lab4") / timestamp
        target_dir.mkdir(parents=True, exist_ok=True)
        with open(target_dir / "lab4_config_snapshot.json", "w", encoding="utf-8") as f:
            json.dump(self.base_config, f, indent=2, ensure_ascii=False)
        return target_dir

    @staticmethod
    def _set_nested_val(d: dict[str, Any], path: str, value: Any) -> None:
        keys = path.split(".")
        for k in keys[:-1]:
            d = d[k]
        d[keys[-1]] = value

    @staticmethod
    def _get_nested_val(d: dict[str, Any], path: str) -> Any:
        for k in path.split("."):
            d = d[k]
        return d

    def _run_once(
        self,
        sim_time: float,
        seed: int,
        overrides: dict[str, Any] | None = None,
        dispatching: dict[str, Any] | None = None,
        initial_state: dict[str, Any] | None = None,
        resource_schedule: list[dict[str, Any]] | None = None,
    ):
        cfg = copy.deepcopy(self.base_config)
        cfg["simulation"]["sim_time"] = float(sim_time)
        cfg["simulation"]["drain_mode"] = False
        cfg["simulation"]["seed"] = int(seed)
        cfg["logging"]["trace_enabled"] = False
        if initial_state:
            cfg["simulation"]["initial_state"] = initial_state
        if resource_schedule:
            cfg["simulation"]["resource_schedule"] = resource_schedule
        if dispatching:
            cfg["dispatching"] = dispatching
        if overrides:
            for path, val in overrides.items():
                self._set_nested_val(cfg, path, val)

        model = self.model_cls(cfg, self.silent_logger, collect_responses=False)
        return model.build_and_run()

    @staticmethod
    def _ci_stats(values: np.ndarray, alpha: float) -> dict[str, float]:
        n = int(len(values))
        mean = float(np.mean(values))
        var = float(np.var(values, ddof=1)) if n > 1 else 0.0
        sd = math.sqrt(var)
        se = sd / math.sqrt(n) if n > 0 else 0.0
        t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, max(1, n - 1)))
        half_width = t_crit * se
        rel_err_pct = (half_width / abs(mean) * 100.0) if abs(mean) > 1e-12 else 0.0
        return {
            "n": n,
            "mean": mean,
            "std": sd,
            "se": se,
            "half_width": half_width,
            "ci_low": mean - half_width,
            "ci_high": mean + half_width,
            "rel_error_pct": rel_err_pct,
        }

    # =========================================================================
    # ЗАДАЧА 1: Зависимость от параметра (7+ уровней) и линейная/нелинейная аппроксимация
    # =========================================================================
    @staticmethod
    def _eval_fit(
        name: str,
        kind: str,
        formula: str,
        y_true: np.ndarray,
        y_pred: np.ndarray,
        k_params: int,
        params_dict: dict[str, float],
        rss_linear: float,
    ) -> dict[str, Any]:
        n = len(y_true)
        resid = y_true - y_pred
        rss = float(np.sum(resid ** 2))
        tss = float(np.sum((y_true - np.mean(y_true)) ** 2))
        r2 = 1.0 - (rss / tss if tss > 0 else 0.0)
        r2_adj = 1.0 - (1.0 - r2) * (n - 1) / max(1, n - k_params)
        rmse = math.sqrt(rss / n)
        mae = float(np.mean(np.abs(resid)))
        max_err = float(np.max(np.abs(resid)))

        sigma2 = max(rss / n, 1e-15)
        aic = n * math.log(sigma2) + 2.0 * k_params
        aicc = aic + (2.0 * k_params * (k_params + 1)) / max(1, n - k_params - 1)

        f_vs_lin = None
        p_vs_lin = None
        if k_params > 2 and n > k_params and rss > 0 and rss_linear > rss:
            df1 = k_params - 2
            df2 = n - k_params
            f_vs_lin = float(((rss_linear - rss) / df1) / (rss / df2))
            p_vs_lin = float(1.0 - stats.f.cdf(f_vs_lin, df1, df2))

        return {
            "model_name": name,
            "kind": kind,
            "formula": formula,
            "k_params": k_params,
            "r2": round(r2, 6),
            "r2_adj": round(r2_adj, 6),
            "rmse": round(rmse, 6),
            "mae": round(mae, 6),
            "max_abs_error": round(max_err, 6),
            "rss": round(rss, 6),
            "aicc": round(aicc, 4),
            "rss_reduction_vs_linear_x": round(rss_linear / max(rss, 1e-12), 2),
            "f_vs_linear": round(f_vs_lin, 3) if f_vs_lin is not None else None,
            "p_vs_linear": round(p_vs_lin, 6) if p_vs_lin is not None else None,
            "params": params_dict,
        }

    def _run_task1_approximation(self) -> dict[str, Any]:
        cfg1 = self.lab4_cfg["task1_approximation"]
        param_path = cfg1["param_path"]
        param_label = cfg1["param_label"]
        levels = [float(v) for v in cfg1["levels"]]
        t0 = float(cfg1["warmup_time"])
        t_stat = float(cfg1["sim_time"])
        reps = int(cfg1["replications"])

        print(f"[1/4] Задача 1: Зависимость от '{param_path}' ({len(levels)} уровней, R={reps})...")

        seeds = [self.base_seed + 100000 + r * 101 for r in range(reps)]
        level_rows: list[dict[str, Any]] = []
        raw_rows: list[dict[str, Any]] = []

        for val in levels:
            y_vals = np.empty(reps, dtype=float)
            util_vals = np.empty(reps, dtype=float)
            tsys_vals = np.empty(reps, dtype=float)

            for r_idx, s in enumerate(seeds):
                art = self._run_once(t0 + t_stat, s, overrides={param_path: val})
                lq = RunMetricsCalculator.calculate_interval_mean(
                    art.timeseries, self.target_col, t0, t0 + t_stat
                )
                util = RunMetricsCalculator.calculate_interval_mean(
                    art.timeseries, "paint_busy_places", t0, t0 + t_stat
                )
                cars_stat = [c for c in art.cars if c["exit_time"] >= t0]
                tsys = float(np.mean([c["time_in_system"] for c in cars_stat])) if cars_stat else 0.0

                y_vals[r_idx] = lq
                util_vals[r_idx] = util
                tsys_vals[r_idx] = tsys
                raw_rows.append({
                    "param_value": val,
                    "replication": r_idx,
                    "seed": s,
                    self.target_col: round(lq, 6),
                    "paint_utilization": round(util, 6),
                    "time_in_system_all": round(tsys, 6),
                })

            st = self._ci_stats(y_vals, self.alpha)
            level_rows.append({
                "param_value": val,
                "mean": round(st["mean"], 6),
                "std": round(st["std"], 6),
                "se": round(st["se"], 6),
                "half_width": round(st["half_width"], 6),
                "ci_low": round(st["ci_low"], 6),
                "ci_high": round(st["ci_high"], 6),
                "paint_utilization": round(float(np.mean(util_vals)), 5),
                "mean_time_in_system": round(float(np.mean(tsys_vals)), 4),
            })

        pd.DataFrame(raw_rows).to_csv(self.output_dir / "task1_raw_replications.csv", index=False)
        df_levels = pd.DataFrame(level_rows)
        df_levels.to_csv(self.output_dir / "task1_levels.csv", index=False)

        xs = df_levels["param_value"].to_numpy(dtype=float)
        ys = df_levels["mean"].to_numpy(dtype=float)

        # 1. Линейная аппроксимация
        c_lin = np.polyfit(xs, ys, 1)
        y_lin = np.polyval(c_lin, xs)
        rss_lin = float(np.sum((ys - y_lin) ** 2))

        # 2. Квадратичная (полином 2-й степени)
        c_quad = np.polyfit(xs, ys, 2)
        y_quad = np.polyval(c_quad, xs)

        # 3. Кубическая (полином 3-й степени)
        c_cub = np.polyfit(xs, ys, 3)
        y_cub = np.polyval(c_cub, xs)

        # 4. Экспоненциальная: a * exp(b * x)
        p_exp, _ = optimize.curve_fit(
            lambda x, a, b: a * np.exp(b * x), xs, ys, p0=[0.01, 8.0], maxfev=20000
        )
        y_exp = p_exp[0] * np.exp(p_exp[1] * xs)

        # 5. Степенная: a * x^b
        p_pow, _ = optimize.curve_fit(
            lambda x, a, b: a * np.power(x, b), xs, ys, p0=[10.0, 3.0], maxfev=20000
        )
        y_pow = p_pow[0] * np.power(xs, p_pow[1])

        # 6. Дробно-рациональная (модель СМО Поллачека–Хинчина): a * x^2 / (1 - b * x)
        max_b = 1.0 / (float(np.max(xs)) + 0.01)
        p_pk, _ = optimize.curve_fit(
            lambda x, a, b: (a * (x ** 2)) / (1.0 - b * x),
            xs,
            ys,
            p0=[1.0, min(1.35, max_b * 0.9)],
            bounds=([0.0, 0.0], [100.0, max_b]),
            maxfev=20000,
        )
        y_pk = (p_pk[0] * (xs ** 2)) / (1.0 - p_pk[1] * xs)

        candidates: list[tuple[dict[str, Any], Callable[[np.ndarray], np.ndarray]]] = [
            (
                self._eval_fit(
                    "Линейная",
                    "Линейная",
                    f"y = {c_lin[0]:.3f}·x + ({c_lin[1]:.3f})",
                    ys,
                    y_lin,
                    2,
                    {"a1": float(c_lin[0]), "a0": float(c_lin[1])},
                    rss_lin,
                ),
                lambda t: np.polyval(c_lin, t),
            ),
            (
                self._eval_fit(
                    "Квадратичная (полином 2 ст.)",
                    "Нелинейная",
                    f"y = {c_quad[0]:.3f}·x² + ({c_quad[1]:.3f})·x + {c_quad[2]:.3f}",
                    ys,
                    y_quad,
                    3,
                    {"b2": float(c_quad[0]), "b1": float(c_quad[1]), "b0": float(c_quad[2])},
                    rss_lin,
                ),
                lambda t: np.polyval(c_quad, t),
            ),
            (
                self._eval_fit(
                    "Кубическая (полином 3 ст.)",
                    "Нелинейная",
                    f"y = {c_cub[0]:.2f}·x³ + ({c_cub[1]:.2f})·x² + {c_cub[2]:.2f}·x + ({c_cub[3]:.2f})",
                    ys,
                    y_cub,
                    4,
                    {"c3": float(c_cub[0]), "c2": float(c_cub[1]), "c1": float(c_cub[2]), "c0": float(c_cub[3])},
                    rss_lin,
                ),
                lambda t: np.polyval(c_cub, t),
            ),
            (
                self._eval_fit(
                    "Экспоненциальная",
                    "Нелинейная",
                    f"y = {p_exp[0]:.5f}·exp({p_exp[1]:.3f}·x)",
                    ys,
                    y_exp,
                    2,
                    {"a": float(p_exp[0]), "b": float(p_exp[1])},
                    rss_lin,
                ),
                lambda t: p_exp[0] * np.exp(p_exp[1] * t),
            ),
            (
                self._eval_fit(
                    "Степенная",
                    "Нелинейная",
                    f"y = {p_pow[0]:.3f}·x^{p_pow[1]:.3f}",
                    ys,
                    y_pow,
                    2,
                    {"a": float(p_pow[0]), "b": float(p_pow[1])},
                    rss_lin,
                ),
                lambda t: p_pow[0] * np.power(t, p_pow[1]),
            ),
            (
                self._eval_fit(
                    "Дробно-рациональная (Поллачека–Хинчина)",
                    "Нелинейная",
                    f"y = {p_pk[0]:.3f}·x² / (1 - {p_pk[1]:.4f}·x)",
                    ys,
                    y_pk,
                    2,
                    {"a": float(p_pk[0]), "b": float(p_pk[1]), "pole_x": float(1.0 / p_pk[1])},
                    rss_lin,
                ),
                lambda t: (p_pk[0] * (t ** 2)) / (1.0 - p_pk[1] * t),
            ),
        ]

        approx_rows = [item[0] for item in candidates]
        best_model = min(approx_rows, key=lambda r: r["aicc"])

        # Таблица остатков по ключевым моделям
        residuals_df = pd.DataFrame({
            "param_value": xs,
            "observed": ys,
            "pred_linear": np.round(y_lin, 6),
            "resid_linear": np.round(ys - y_lin, 6),
            "pred_quadratic": np.round(y_quad, 6),
            "resid_quadratic": np.round(ys - y_quad, 6),
            "pred_exponential": np.round(y_exp, 6),
            "resid_exponential": np.round(ys - y_exp, 6),
            "pred_pk_rational": np.round(y_pk, 6),
            "resid_pk_rational": np.round(ys - y_pk, 6),
        })
        residuals_df.to_csv(self.output_dir / "task1_residuals.csv", index=False)

        # Гладкие кривые на плотной сетке для отрисовки
        x_dense = np.linspace(float(np.min(xs)), float(np.max(xs)), 200)
        dense_df = pd.DataFrame({
            "x": x_dense,
            "linear": candidates[0][1](x_dense),
            "quadratic": candidates[1][1](x_dense),
            "cubic": candidates[2][1](x_dense),
            "exponential": candidates[3][1](x_dense),
            "power": candidates[4][1](x_dense),
            "pk_rational": candidates[5][1](x_dense),
        })
        dense_df.to_csv(self.output_dir / "task1_dense_curves.csv", index=False)

        approx_export = [{k: v for k, v in row.items() if k != "params"} for row in approx_rows]
        pd.DataFrame(approx_export).to_csv(self.output_dir / "task1_approximations.csv", index=False)

        return {
            "param_path": param_path,
            "param_label": param_label,
            "levels": levels,
            "n_levels": len(levels),
            "warmup_time": t0,
            "sim_time_stationary": t_stat,
            "replications_per_level": reps,
            "level_stats": level_rows,
            "approximations": approx_rows,
            "best_model": best_model,
        }

    # =========================================================================
    # ЗАДАЧА 2: Нестационарное начальное состояние -> добавление ресурсов -> стационарность
    # =========================================================================
    def _run_task2_nonstationary(self) -> dict[str, Any]:
        cfg2 = self.lab4_cfg["task2_nonstationary"]
        sim_time = float(cfg2["sim_time"])
        bin_w = float(cfg2["bin_width"])
        reps = int(cfg2["replications"])
        tail_start = float(cfg2["stationary_tail_start"])
        init_overrides = dict(cfg2["initial_overrides"])
        init_q = int(cfg2.get("initial_paint_queue", 0))
        schedule = list(cfg2["resource_schedule"])
        ref_paint_cap = int(cfg2.get("stationary_ref_paint_chambers", 3))

        print(f"[2/4] Задача 2: Стабилизация нестационарного объекта добавлением ресурсов (M={reps}, T={sim_time})...")

        edges = np.arange(0.0, sim_time + 1e-9, bin_w)
        t_mid = 0.5 * (edges[:-1] + edges[1:])
        n_bins = len(edges) - 1

        mat_no = np.zeros((reps, n_bins), dtype=float)
        mat_ctrl = np.zeros((reps, n_bins), dtype=float)
        mat_ref = np.zeros((reps, n_bins), dtype=float)

        tail_no_vals = np.zeros(reps, dtype=float)
        tail_ctrl_vals = np.zeros(reps, dtype=float)
        tail_ref_vals = np.zeros(reps, dtype=float)

        seeds = [self.base_seed + 200000 + r * 53 for r in range(reps)]
        for r_idx, s in enumerate(seeds):
            # 1) Без добавления ресурсов (перегруженный режим)
            art_no = self._run_once(
                sim_time,
                s,
                overrides=init_overrides,
                initial_state={"paint_queue_cars": init_q},
                resource_schedule=[],
            )
            mat_no[r_idx, :] = RunMetricsCalculator.calculate_bin_means(art_no.timeseries, self.target_col, edges)
            tail_no_vals[r_idx] = RunMetricsCalculator.calculate_interval_mean(
                art_no.timeseries, self.target_col, tail_start, sim_time
            )

            # 2) С поэтапным добавлением ресурсов
            art_ctrl = self._run_once(
                sim_time,
                s,
                overrides=init_overrides,
                initial_state={"paint_queue_cars": init_q},
                resource_schedule=schedule,
            )
            mat_ctrl[r_idx, :] = RunMetricsCalculator.calculate_bin_means(art_ctrl.timeseries, self.target_col, edges)
            tail_ctrl_vals[r_idx] = RunMetricsCalculator.calculate_interval_mean(
                art_ctrl.timeseries, self.target_col, tail_start, sim_time
            )

            # 3) Стационарный эталон (сразу 3 покрасочные камеры и нулевая начальная очередь)
            ref_overrides = dict(init_overrides)
            ref_overrides["resources.paint_chambers"] = ref_paint_cap
            art_ref = self._run_once(
                sim_time,
                s,
                overrides=ref_overrides,
                initial_state={"paint_queue_cars": 0},
                resource_schedule=[],
            )
            mat_ref[r_idx, :] = RunMetricsCalculator.calculate_bin_means(art_ref.timeseries, self.target_col, edges)
            tail_ref_vals[r_idx] = RunMetricsCalculator.calculate_interval_mean(
                art_ref.timeseries, self.target_col, tail_start, sim_time
            )

        t_crit = float(stats.t.ppf(1.0 - self.alpha / 2.0, max(1, reps - 1)))

        def agg_band(mat: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            m = mat.mean(axis=0)
            se = mat.std(axis=0, ddof=1) / math.sqrt(reps)
            return m, t_crit * se

        m_no, hw_no = agg_band(mat_no)
        m_ctrl, hw_ctrl = agg_band(mat_ctrl)
        m_ref, hw_ref = agg_band(mat_ref)

        df_traj = pd.DataFrame({
            "t_left": edges[:-1],
            "t_right": edges[1:],
            "t_mid": t_mid,
            "no_add_mean": np.round(m_no, 4),
            "no_add_hw95": np.round(hw_no, 4),
            "no_add_rep0": np.round(mat_no[0], 4),
            "ctrl_mean": np.round(m_ctrl, 4),
            "ctrl_hw95": np.round(hw_ctrl, 4),
            "ctrl_rep0": np.round(mat_ctrl[0], 4),
            "ref_mean": np.round(m_ref, 4),
            "ref_hw95": np.round(hw_ref, 4),
        })
        df_traj.to_csv(self.output_dir / "task2_trajectory.csv", index=False)

        # Количественная проверка стационарности
        sched_times = sorted(float(ev["time"]) for ev in schedule)
        t_first_add = sched_times[0]
        t_last_add = sched_times[-1]

        def slope_test(mask: np.ndarray, y_series: np.ndarray) -> dict[str, float]:
            reg = stats.linregress(t_mid[mask], y_series[mask])
            return {
                "slope_per_1000": round(float(reg.slope) * 1000.0, 4),
                "p_value": round(float(reg.pvalue), 6),
                "r_squared": round(float(reg.rvalue ** 2), 4),
            }

        mask_all = np.ones_like(t_mid, dtype=bool)
        mask_phase1 = t_mid <= t_first_add
        mask_phase2 = (t_mid > t_first_add) & (t_mid <= t_last_add)
        mask_tail = t_mid >= tail_start

        slope_no_all = slope_test(mask_all, m_no)
        slope_ctrl_p1 = slope_test(mask_phase1, m_ctrl)
        slope_ctrl_p2 = slope_test(mask_phase2, m_ctrl) if np.sum(mask_phase2) >= 3 else None
        slope_ctrl_tail = slope_test(mask_tail, m_ctrl)

        ctrl_tail_stats = self._ci_stats(tail_ctrl_vals, self.alpha)
        ref_tail_stats = self._ci_stats(tail_ref_vals, self.alpha)
        t_stat_cmp, t_pval_cmp = stats.ttest_ind(tail_ctrl_vals, tail_ref_vals, equal_var=False)
        lev_stat, lev_pval = stats.levene(tail_ctrl_vals, tail_ref_vals)

        # Теоретические загрузки
        lam = (1.0 / float(init_overrides["arrival_rates.model_1_mean_interval"])) + (
            1.0 / float(init_overrides["arrival_rates.model_2_mean_interval"])
        )
        body_mean = float(self.base_config["service_times"]["body_repair"]["mean"])
        paint_ratio = float(self.base_config["service_times"]["paint"]["mean_ratio"])
        rho_body = lam * body_mean / float(init_overrides["resources.body_workstations"])
        rho_p1 = lam * (body_mean * paint_ratio) / 1.0
        rho_p2 = lam * (body_mean * paint_ratio) / 2.0
        rho_p3 = lam * (body_mean * paint_ratio) / float(ref_paint_cap)

        tests_summary = {
            "total_arrival_rate": round(lam, 5),
            "rho_body": round(rho_body, 4),
            "rho_paint_1_chamber": round(rho_p1, 4),
            "rho_paint_2_chambers": round(rho_p2, 4),
            "rho_paint_3_chambers": round(rho_p3, 4),
            "no_add_final_mean": round(float(m_no[-1]), 2),
            "no_add_slope_all": slope_no_all,
            "ctrl_phase1_slope": slope_ctrl_p1,
            "ctrl_phase2_slope": slope_ctrl_p2,
            "ctrl_tail_slope": slope_ctrl_tail,
            "ctrl_tail_stats": ctrl_tail_stats,
            "ref_tail_stats": ref_tail_stats,
            "tail_vs_ref_welch_t": round(float(t_stat_cmp), 4),
            "tail_vs_ref_welch_p": round(float(t_pval_cmp), 6),
            "tail_vs_ref_levene_p": round(float(lev_pval), 6),
            "stabilized_confirmed": bool(
                slope_ctrl_tail["p_value"] > self.alpha and float(t_pval_cmp) > self.alpha
            ),
        }
        pd.DataFrame([
            {
                "regime": "Без добавления ресурсов (весь период)",
                "interval": f"[0; {int(sim_time)}]",
                "end_mean": round(float(m_no[-1]), 3),
                "slope_per_1000t": slope_no_all["slope_per_1000"],
                "slope_p_value": slope_no_all["p_value"],
            },
            {
                "regime": "С добавлением: фаза перегрузки (1 камера)",
                "interval": f"[0; {int(t_first_add)}]",
                "end_mean": round(float(m_ctrl[mask_phase1][-1]), 3),
                "slope_per_1000t": slope_ctrl_p1["slope_per_1000"],
                "slope_p_value": slope_ctrl_p1["p_value"],
            },
            {
                "regime": "С добавлением: стационарный хвост (3 камеры)",
                "interval": f"[{int(tail_start)}; {int(sim_time)}]",
                "end_mean": round(ctrl_tail_stats["mean"], 4),
                "slope_per_1000t": slope_ctrl_tail["slope_per_1000"],
                "slope_p_value": slope_ctrl_tail["p_value"],
            },
            {
                "regime": "Эталонный стационарный режим (сразу 3 камеры)",
                "interval": f"[{int(tail_start)}; {int(sim_time)}]",
                "end_mean": round(ref_tail_stats["mean"], 4),
                "slope_per_1000t": slope_test(mask_tail, m_ref)["slope_per_1000"],
                "slope_p_value": slope_test(mask_tail, m_ref)["p_value"],
            },
        ]).to_csv(self.output_dir / "task2_stationarity_tests.csv", index=False)

        return {
            "sim_time": sim_time,
            "bin_width": bin_w,
            "replications": reps,
            "tail_start": tail_start,
            "initial_overrides": init_overrides,
            "initial_paint_queue": init_q,
            "resource_schedule": schedule,
            "tests": tests_summary,
        }

    # =========================================================================
    # ЗАДАЧА 3: Сравнение альтернативных способов диспетчеризации
    # =========================================================================
    def _run_task3_dispatching(self) -> dict[str, Any]:
        cfg3 = self.lab4_cfg["task3_dispatching"]
        t0 = float(cfg3["warmup_time"])
        t_stat = float(cfg3["sim_time"])
        reps = int(cfg3["replications"])
        alts = list(cfg3["alternatives"])

        print(f"[3/4] Задача 3: Сравнение {len(alts)} альтернатив диспетчеризации (R={reps}, T_stat={t_stat})...")

        seeds = [self.base_seed + 300000 + r * 101 for r in range(reps)]
        raw_rows: list[dict[str, Any]] = []
        by_alt: dict[str, dict[str, np.ndarray]] = {}

        metric_keys = [
            "paint_queue_length",
            "body_queue_length",
            "paint_busy_places",
            "mean_paint_wait_time",
            "p95_paint_wait_time",
            "mean_time_in_system_all",
            "mean_time_in_system_m1",
            "mean_time_in_system_m2",
            "preemptions_rate",
        ]

        for alt in alts:
            alt_id = alt["id"]
            disp = {"body_policy": alt["body_policy"], "paint_policy": alt["paint_policy"]}
            store: dict[str, list[float]] = {k: [] for k in metric_keys}

            for r_idx, s in enumerate(seeds):
                art = self._run_once(t0 + t_stat, s, dispatching=disp)
                lq_p = RunMetricsCalculator.calculate_interval_mean(art.timeseries, self.target_col, t0, t0 + t_stat)
                lq_b = RunMetricsCalculator.calculate_interval_mean(art.timeseries, "body_queue_length", t0, t0 + t_stat)
                u_p = RunMetricsCalculator.calculate_interval_mean(art.timeseries, "paint_busy_places", t0, t0 + t_stat)
                pre_rate = RunMetricsCalculator.calculate_additive_interval_rate(
                    art.timeseries, "cum_preemptions_model_2", t0, t0 + t_stat, per_time_unit=1000.0
                )

                cars = [c for c in art.cars if c["exit_time"] >= t0]
                pw_arr = np.array([c["paint_wait_time"] for c in cars], dtype=float)
                ts_all = np.array([c["time_in_system"] for c in cars], dtype=float)
                ts_m1 = np.array([c["time_in_system"] for c in cars if c["model_type"] == 1], dtype=float)
                ts_m2 = np.array([c["time_in_system"] for c in cars if c["model_type"] == 2], dtype=float)

                row_vals = {
                    "paint_queue_length": lq_p,
                    "body_queue_length": lq_b,
                    "paint_busy_places": u_p,
                    "mean_paint_wait_time": float(np.mean(pw_arr)),
                    "p95_paint_wait_time": float(np.percentile(pw_arr, 95)),
                    "mean_time_in_system_all": float(np.mean(ts_all)),
                    "mean_time_in_system_m1": float(np.mean(ts_m1)),
                    "mean_time_in_system_m2": float(np.mean(ts_m2)),
                    "preemptions_rate": pre_rate,
                }
                for k, v in row_vals.items():
                    store[k].append(v)

                raw_rows.append({
                    "alt_id": alt_id,
                    "alt_label": alt["label"],
                    "replication": r_idx,
                    "seed": s,
                    **{k: round(v, 6) for k, v in row_vals.items()},
                })

            by_alt[alt_id] = {k: np.array(v, dtype=float) for k, v in store.items()}

        pd.DataFrame(raw_rows).to_csv(self.output_dir / "task3_replications.csv", index=False)

        base_id = alts[0]["id"]
        summary_rows: list[dict[str, Any]] = []
        for alt in alts:
            aid = alt["id"]
            entry: dict[str, Any] = {
                "alt_id": aid,
                "label": alt["label"],
                "short_label": alt["short_label"],
                "body_policy": alt["body_policy"],
                "paint_policy": alt["paint_policy"],
            }
            for mk in metric_keys:
                st = self._ci_stats(by_alt[aid][mk], self.alpha)
                base_mean = float(np.mean(by_alt[base_id][mk]))
                pct_vs_base = ((st["mean"] - base_mean) / base_mean * 100.0) if abs(base_mean) > 1e-12 else 0.0
                entry[f"{mk}_mean"] = round(st["mean"], 4)
                entry[f"{mk}_std"] = round(st["std"], 4)
                entry[f"{mk}_hw95"] = round(st["half_width"], 4)
                entry[f"{mk}_ci_low"] = round(st["ci_low"], 4)
                entry[f"{mk}_ci_high"] = round(st["ci_high"], 4)
                entry[f"{mk}_pct_vs_base"] = round(pct_vs_base, 2)
            summary_rows.append(entry)

        pd.DataFrame(summary_rows).to_csv(self.output_dir / "task3_alternatives_summary.csv", index=False)

        # Парные t-тесты (CRN) с поправкой Холма–Бонферрони для ключевых откликов
        pairwise_rows: list[dict[str, Any]] = []
        compare_metrics = [
            ("paint_queue_length", "Длина очереди на покраску"),
            ("mean_time_in_system_all", "Среднее время в СТО (все)"),
            ("mean_time_in_system_m1", "Время в СТО (Модель 1)"),
            ("mean_time_in_system_m2", "Время в СТО (Модель 2)"),
            ("p95_paint_wait_time", "95-й перцентиль ожидания покраски"),
        ]
        pairs = [(i, j) for i in range(len(alts)) for j in range(i + 1, len(alts))]

        for mk, mlabel in compare_metrics:
            raw_pvals = []
            temp_rows = []
            for i, j in pairs:
                a_i, a_j = alts[i], alts[j]
                v_i = by_alt[a_i["id"]][mk]
                v_j = by_alt[a_j["id"]][mk]
                diff = v_j - v_i
                t_st, p_val = stats.ttest_rel(v_j, v_i)
                st_diff = self._ci_stats(diff, self.alpha)
                rel_pct = float(np.mean(diff) / np.mean(v_i) * 100.0) if abs(np.mean(v_i)) > 1e-12 else 0.0
                raw_pvals.append(float(p_val))
                temp_rows.append({
                    "metric": mk,
                    "metric_label": mlabel,
                    "pair": f"{a_j['id']} vs {a_i['id']}",
                    "mean_a": round(float(np.mean(v_i)), 4),
                    "mean_b": round(float(np.mean(v_j)), 4),
                    "diff_mean": round(st_diff["mean"], 4),
                    "diff_ci_low": round(st_diff["ci_low"], 4),
                    "diff_ci_high": round(st_diff["ci_high"], 4),
                    "rel_change_pct": round(rel_pct, 2),
                    "t_stat": round(float(t_st), 3),
                    "p_raw": round(float(p_val), 6),
                })

            # Поправка Холма–Бонферрони
            order = np.argsort(raw_pvals)
            m_tests = len(raw_pvals)
            adj_pvals = np.empty(m_tests, dtype=float)
            prev_max = 0.0
            for rank, idx_orig in enumerate(order):
                adj = min(1.0, raw_pvals[idx_orig] * (m_tests - rank))
                prev_max = max(prev_max, adj)
                adj_pvals[idx_orig] = prev_max

            for idx_orig, row in enumerate(temp_rows):
                row["p_holm"] = round(float(adj_pvals[idx_orig]), 6)
                row["significant"] = bool(adj_pvals[idx_orig] < self.alpha)
                pairwise_rows.append(row)

        pd.DataFrame(pairwise_rows).to_csv(self.output_dir / "task3_pairwise_tests.csv", index=False)

        anova_f, anova_p = stats.f_oneway(*[by_alt[a["id"]][self.target_col] for a in alts])

        return {
            "warmup_time": t0,
            "sim_time_stationary": t_stat,
            "replications": reps,
            "anova_target_F": round(float(anova_f), 3),
            "anova_target_p": float(anova_p),
            "alternatives_summary": summary_rows,
            "pairwise_tests": pairwise_rows,
        }

    # =========================================================================
    # ЗАДАЧА 4: Комплексный критерий и двухфакторный эксперимент (5×5)
    # =========================================================================
    def _run_task4_two_factor(self) -> dict[str, Any]:
        cfg4 = self.lab4_cfg["task4_two_factor"]
        t0 = float(cfg4["warmup_time"])
        t_stat = float(cfg4["sim_time"])
        reps = int(cfg4["replications"])
        fa = cfg4["factor_a"]
        fb = cfg4["factor_b"]
        weights = dict(cfg4["criterion_weights"])

        levels_a = [float(v) for v in fa["levels"]]
        levels_b = [float(v) for v in fb["levels"]]
        na, nb = len(levels_a), len(levels_b)

        print(f"[4/4] Задача 4: Двухфакторный эксперимент {na}x{nb} (R={reps}, T_stat={t_stat})...")

        seeds = [self.base_seed + 400000 + r * 71 for r in range(reps)]

        # Базовая нормировочная точка (номинал конфига)
        def eval_cell_runs(overrides: dict[str, Any]) -> list[dict[str, float]]:
            out = []
            for s in seeds:
                art = self._run_once(t0 + t_stat, s, overrides=overrides)
                lqp = RunMetricsCalculator.calculate_interval_mean(art.timeseries, "paint_queue_length", t0, t0 + t_stat)
                lqb = RunMetricsCalculator.calculate_interval_mean(art.timeseries, "body_queue_length", t0, t0 + t_stat)
                up = RunMetricsCalculator.calculate_interval_mean(art.timeseries, "paint_busy_places", t0, t0 + t_stat)
                pre_rate = RunMetricsCalculator.calculate_additive_interval_rate(
                    art.timeseries, "cum_preemptions_model_2", t0, t0 + t_stat, per_time_unit=1000.0
                )
                cars = [c for c in art.cars if c["exit_time"] >= t0]
                tsys = float(np.mean([c["time_in_system"] for c in cars])) if cars else 0.0
                out.append({
                    "paint_queue_length": lqp,
                    "body_queue_length": lqb,
                    "paint_utilization": up,
                    "time_in_system_all": tsys,
                    "preemptions_rate": pre_rate,
                })
            return out

        nom_runs = eval_cell_runs({})
        ref_vals = {
            k: float(np.mean([r[k] for r in nom_runs]))
            for k in ["paint_queue_length", "time_in_system_all", "body_queue_length", "preemptions_rate"]
        }

        k_tensor = np.zeros((na, nb, reps), dtype=float)
        lq_tensor = np.zeros((na, nb, reps), dtype=float)
        raw_rows: list[dict[str, Any]] = []
        grid_rows: list[dict[str, Any]] = []

        for i, va in enumerate(levels_a):
            for j, vb in enumerate(levels_b):
                cell_runs = eval_cell_runs({fa["path"]: va, fb["path"]: vb})
                k_arr = np.zeros(reps, dtype=float)
                lq_arr = np.zeros(reps, dtype=float)
                lqb_arr = np.zeros(reps, dtype=float)
                ts_arr = np.zeros(reps, dtype=float)
                pr_arr = np.zeros(reps, dtype=float)
                up_arr = np.zeros(reps, dtype=float)

                for r_idx, cr in enumerate(cell_runs):
                    crit_k = (
                        weights["paint_queue_length"] * (cr["paint_queue_length"] / ref_vals["paint_queue_length"])
                        + weights["time_in_system_all"] * (cr["time_in_system_all"] / ref_vals["time_in_system_all"])
                        + weights["body_queue_length"] * (cr["body_queue_length"] / ref_vals["body_queue_length"])
                        + weights["preemptions_rate"] * (cr["preemptions_rate"] / ref_vals["preemptions_rate"])
                    )
                    k_arr[r_idx] = crit_k
                    lq_arr[r_idx] = cr["paint_queue_length"]
                    lqb_arr[r_idx] = cr["body_queue_length"]
                    ts_arr[r_idx] = cr["time_in_system_all"]
                    pr_arr[r_idx] = cr["preemptions_rate"]
                    up_arr[r_idx] = cr["paint_utilization"]

                    raw_rows.append({
                        "factor_a": va,
                        "factor_b": vb,
                        "replication": r_idx,
                        "criterion_K": round(crit_k, 6),
                        "paint_queue_length": round(cr["paint_queue_length"], 6),
                        "body_queue_length": round(cr["body_queue_length"], 6),
                        "time_in_system_all": round(cr["time_in_system_all"], 6),
                        "preemptions_rate": round(cr["preemptions_rate"], 6),
                    })

                k_tensor[i, j, :] = k_arr
                lq_tensor[i, j, :] = lq_arr
                st_k = self._ci_stats(k_arr, self.alpha)
                st_lq = self._ci_stats(lq_arr, self.alpha)

                grid_rows.append({
                    "factor_a": va,
                    "factor_b": vb,
                    "criterion_K_mean": round(st_k["mean"], 4),
                    "criterion_K_std": round(st_k["std"], 4),
                    "criterion_K_hw95": round(st_k["half_width"], 4),
                    "paint_queue_mean": round(st_lq["mean"], 4),
                    "paint_queue_hw95": round(st_lq["half_width"], 4),
                    "body_queue_mean": round(float(np.mean(lqb_arr)), 4),
                    "time_in_system_mean": round(float(np.mean(ts_arr)), 3),
                    "preemptions_rate_mean": round(float(np.mean(pr_arr)), 3),
                    "paint_utilization_mean": round(float(np.mean(up_arr)), 4),
                })

        pd.DataFrame(raw_rows).to_csv(self.output_dir / "task4_replications.csv", index=False)
        df_grid = pd.DataFrame(grid_rows)
        df_grid.to_csv(self.output_dir / "task4_grid_summary.csv", index=False)

        # Двухфакторный дисперсионный анализ (Two-Way ANOVA)
        def two_way_anova(tensor: np.ndarray, metric_name: str) -> list[dict[str, Any]]:
            a_cnt, b_cnt, n_cnt = tensor.shape
            grand = float(np.mean(tensor))
            a_means = np.mean(tensor, axis=(1, 2), keepdims=True)
            b_means = np.mean(tensor, axis=(0, 2), keepdims=True)
            ab_means = np.mean(tensor, axis=2, keepdims=True)

            ss_a = float(b_cnt * n_cnt * np.sum((a_means - grand) ** 2))
            ss_b = float(a_cnt * n_cnt * np.sum((b_means - grand) ** 2))
            ss_ab = float(n_cnt * np.sum((ab_means - a_means - b_means + grand) ** 2))
            ss_err = float(np.sum((tensor - ab_means) ** 2))
            ss_tot = float(np.sum((tensor - grand) ** 2))

            df_a, df_b = a_cnt - 1, b_cnt - 1
            df_ab = df_a * df_b
            df_err = a_cnt * b_cnt * (n_cnt - 1)
            ms_err = ss_err / df_err

            rows_anova = []
            for src, label_src, ss, df in [
                ("Factor_A", fa["label"], ss_a, df_a),
                ("Factor_B", fb["label"], ss_b, df_b),
                ("Interaction_AB", "Взаимодействие A × B", ss_ab, df_ab),
                ("Error", "Случайная ошибка", ss_err, df_err),
            ]:
                ms = ss / df
                f_val = (ms / ms_err) if src != "Error" and ms_err > 0 else None
                p_val = float(1.0 - stats.f.cdf(f_val, df, df_err)) if f_val is not None else None
                eta2_pct = (ss / ss_tot * 100.0) if ss_tot > 0 else 0.0
                rows_anova.append({
                    "metric": metric_name,
                    "source": src,
                    "source_label": label_src,
                    "SS": round(ss, 4),
                    "df": int(df),
                    "MS": round(ms, 5),
                    "F_stat": round(f_val, 3) if f_val is not None else None,
                    "p_value": round(p_val, 8) if p_val is not None else None,
                    "eta2_pct": round(eta2_pct, 2),
                })
            return rows_anova

        anova_k = two_way_anova(k_tensor, "criterion_K")
        anova_lq = two_way_anova(lq_tensor, "paint_queue_length")
        pd.DataFrame(anova_k + anova_lq).to_csv(self.output_dir / "task4_anova.csv", index=False)

        # Кодированная полиномиальная регрессия 2-го порядка на [-1, +1]
        a_mid, a_half = 0.5 * (max(levels_a) + min(levels_a)), 0.5 * (max(levels_a) - min(levels_a))
        b_mid, b_half = 0.5 * (max(levels_b) + min(levels_b)), 0.5 * (max(levels_b) - min(levels_b))

        z1 = (df_grid["factor_a"].to_numpy(dtype=float) - a_mid) / a_half
        z2 = (df_grid["factor_b"].to_numpy(dtype=float) - b_mid) / b_half
        y_k = df_grid["criterion_K_mean"].to_numpy(dtype=float)

        X_design = np.column_stack([np.ones_like(z1), z1, z2, z1 * z2, z1 ** 2, z2 ** 2])
        beta, _, _, _ = np.linalg.lstsq(X_design, y_k, rcond=None)
        y_hat = X_design @ beta
        rss_reg = float(np.sum((y_k - y_hat) ** 2))
        tss_reg = float(np.sum((y_k - np.mean(y_k)) ** 2))
        r2_surface = 1.0 - rss_reg / tss_reg

        term_names = [
            ("b0", "Свободный член"),
            ("b1", f"Линейный A ({fa['short_label']})"),
            ("b2", f"Линейный B ({fb['short_label']})"),
            ("b12", "Взаимодействие z₁·z₂"),
            ("b11", "Квадратичный z₁²"),
            ("b22", "Квадратичный z₂²"),
        ]
        reg_rows = [
            {"term": t_id, "label": t_lbl, "coef": round(float(val), 5)}
            for (t_id, t_lbl), val in zip(term_names, beta)
        ]
        pd.DataFrame(reg_rows).to_csv(self.output_dir / "task4_regression.csv", index=False)

        eta_a = anova_k[0]["eta2_pct"]
        eta_b = anova_k[1]["eta2_pct"]
        more_sig = fa["label"] if eta_a > eta_b else fb["label"]
        dominance_ratio = max(eta_a, eta_b) / max(0.01, min(eta_a, eta_b))

        min_row = df_grid.loc[df_grid["criterion_K_mean"].idxmin()].to_dict()
        max_row = df_grid.loc[df_grid["criterion_K_mean"].idxmax()].to_dict()

        return {
            "warmup_time": t0,
            "sim_time_stationary": t_stat,
            "replications_per_cell": reps,
            "factor_a": fa,
            "factor_b": fb,
            "weights": weights,
            "nominal_refs": {k: round(v, 4) for k, v in ref_vals.items()},
            "anova_criterion": anova_k,
            "anova_paint_queue": anova_lq,
            "coded_regression": reg_rows,
            "surface_r2": round(r2_surface, 5),
            "more_significant_factor": more_sig,
            "eta2_dominance_ratio": round(dominance_ratio, 2),
            "best_cell": min_row,
            "worst_cell": max_row,
        }

    def run_all(self) -> tuple[Path, dict[str, Any]]:
        print("=" * 68)
        print(f"ЛАБОРАТОРНАЯ РАБОТА №4 | Отклик: {self.target_label} ({self.target_col})")
        print(f"Директория результатов: {self.output_dir.resolve()}")
        print("=" * 68)

        t1 = self._run_task1_approximation()
        t2 = self._run_task2_nonstationary()
        t3 = self._run_task3_dispatching()
        t4 = self._run_task4_two_factor()

        all_results = {
            "meta": {
                "target_response": self.target_col,
                "target_response_label": self.target_label,
                "alpha": self.alpha,
                "base_seed": self.base_seed,
                "output_dir": str(self.output_dir),
            },
            "task1_approximation": t1,
            "task2_nonstationary": t2,
            "task3_dispatching": t3,
            "task4_two_factor": t4,
        }

        results_json = self.output_dir / "lab4_results.json"
        with open(results_json, "w", encoding="utf-8") as f:
            json.dump(all_results, f, indent=2, ensure_ascii=False)

        print(f"\n[+] Расчеты ЛР №4 завершены. JSON сохранен: {results_json}")
        return self.output_dir, all_results

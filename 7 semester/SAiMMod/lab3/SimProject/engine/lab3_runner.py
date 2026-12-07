"""
lab3_runner.py - Исследовательский комплекс для ЛР №3 (свойства имитационной модели).
Основной отклик: длина очереди на покраску (paint_queue_length).
"""

from __future__ import annotations

import copy
import json
import logging
import math
from datetime import datetime
from pathlib import Path
from typing import Any, Type

import numpy as np
import pandas as pd
from scipy import stats

from core.base import ISimulationModel
from utils.metrics_summary import RunMetricsCalculator


class Lab3ExperimentRunner:
    """Выполняет 6 задач исследования стационарного состояния ИМ для ЛР №3."""

    def __init__(self, config_path: str, model_cls: Type[ISimulationModel]):
        self.config_path = Path(config_path)
        self.model_cls = model_cls
        if not self.config_path.exists():
            raise FileNotFoundError(f"Файл конфигурации не найден: {self.config_path}")

        with open(self.config_path, "r", encoding="utf-8") as f:
            self.base_config = json.load(f)

        self.lab3_cfg = self.base_config.get("lab3_study", {})
        if not self.lab3_cfg:
            raise ValueError("Секция 'lab3_study' не найдена в конфигурации!")

        self.target_col: str = self.lab3_cfg.get("target_response", "paint_queue_length")
        self.target_label: str = self.lab3_cfg.get("target_response_label", "Длина очереди на покраску")
        self.alpha: float = float(self.lab3_cfg.get("alpha", 0.05))
        self.warmup_time: float = float(self.lab3_cfg.get("warmup_time", 250.0))
        self.base_seed: int = int(self.base_config["simulation"]["seed"])

        self.output_dir = self._init_output_dir()
        self.silent_logger = logging.getLogger("Lab3Silent")
        self.silent_logger.setLevel(logging.CRITICAL)
        self.silent_logger.handlers.clear()
        self.silent_logger.addHandler(logging.NullHandler())

    def _init_output_dir(self) -> Path:
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        target_dir = Path("./data/lab3") / timestamp
        target_dir.mkdir(parents=True, exist_ok=True)
        with open(target_dir / "lab3_config_snapshot.json", "w", encoding="utf-8") as f:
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
    ):
        cfg = copy.deepcopy(self.base_config)
        cfg["simulation"]["sim_time"] = float(sim_time)
        cfg["simulation"]["drain_mode"] = False
        cfg["simulation"]["seed"] = int(seed)
        cfg["logging"]["trace_enabled"] = False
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
            "variance": var,
            "std": sd,
            "se": se,
            "t_crit": t_crit,
            "half_width": half_width,
            "ci_low": mean - half_width,
            "ci_high": mean + half_width,
            "rel_error_pct": rel_err_pct,
            "min": float(np.min(values)),
            "max": float(np.max(values)),
            "median": float(np.median(values)),
        }

    @staticmethod
    def _chi2_normality(
        values: np.ndarray,
        alpha: float,
        n_bins: int = 12,
        min_expected: float = 5.0,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Проверка нормальности критерием хи-квадрат (равноширинные интервалы с объединением хвостов + квантильная проверка)."""
        n = len(values)
        mu = float(np.mean(values))
        sd = float(np.std(values, ddof=1))
        skew = float(stats.skew(values, bias=False))
        kurt = float(stats.kurtosis(values, bias=False))

        raw_edges = np.linspace(float(np.min(values)), float(np.max(values)), n_bins + 1)
        raw_edges[0] = -np.inf
        raw_edges[-1] = np.inf
        obs_raw, _ = np.histogram(values, bins=raw_edges)
        probs_raw = stats.norm.cdf(raw_edges[1:], mu, sd) - stats.norm.cdf(raw_edges[:-1], mu, sd)
        exp_raw = n * probs_raw

        # Объединение интервалов с E_s < min_expected
        merged_bins: list[tuple[float, float, int, float]] = []
        cur_left = float(raw_edges[0])
        cur_o = 0
        cur_e = 0.0
        for i, (o, e) in enumerate(zip(obs_raw, exp_raw)):
            cur_o += int(o)
            cur_e += float(e)
            if cur_e >= min_expected:
                merged_bins.append((cur_left, float(raw_edges[i + 1]), cur_o, cur_e))
                cur_left = float(raw_edges[i + 1])
                cur_o = 0
                cur_e = 0.0
        if cur_e > 0 or cur_o > 0:
            if merged_bins:
                l0, _, o0, e0 = merged_bins[-1]
                merged_bins[-1] = (l0, float(raw_edges[-1]), o0 + cur_o, e0 + cur_e)
            else:
                merged_bins.append((cur_left, float(raw_edges[-1]), cur_o, cur_e))

        bins_rows: list[dict[str, Any]] = []
        chi2_stat = 0.0
        for idx, (lo, hi, obs_i, exp_i) in enumerate(merged_bins, start=1):
            contrib = ((obs_i - exp_i) ** 2 / exp_i) if exp_i > 0 else 0.0
            chi2_stat += contrib
            bins_rows.append({
                "bin_id": idx,
                "left": None if math.isinf(lo) else round(lo, 6),
                "right": None if math.isinf(hi) else round(hi, 6),
                "observed": int(obs_i),
                "expected": round(exp_i, 4),
                "chi2_term": round(contrib, 4),
            })

        k = len(merged_bins)
        df = max(1, k - 3)  # оценены 2 параметра (mu, sd)
        chi2_crit = float(stats.chi2.ppf(1.0 - alpha, df))
        p_val = float(1.0 - stats.chi2.cdf(chi2_stat, df))

        # Квантильные (равновероятные) интервалы как доп. перекрестная проверка
        k_eq = max(5, min(10, n // 15))
        eq_edges = stats.norm.ppf(np.linspace(0.0, 1.0, k_eq + 1), loc=mu, scale=sd)
        eq_edges[0], eq_edges[-1] = -np.inf, np.inf
        obs_eq, _ = np.histogram(values, bins=eq_edges)
        exp_eq = np.full(k_eq, n / k_eq)
        chi2_eq = float(np.sum((obs_eq - exp_eq) ** 2 / exp_eq))
        df_eq = max(1, k_eq - 3)
        chi2_crit_eq = float(stats.chi2.ppf(1.0 - alpha, df_eq))
        p_val_eq = float(1.0 - stats.chi2.cdf(chi2_eq, df_eq))

        summary = {
            "n": int(n),
            "mean": round(mu, 6),
            "std": round(sd, 6),
            "skewness": round(skew, 4),
            "excess_kurtosis": round(kurt, 4),
            "k_bins": int(k),
            "df": int(df),
            "chi2_stat": round(chi2_stat, 4),
            "chi2_crit": round(chi2_crit, 4),
            "p_value": round(p_val, 6),
            "is_normal": bool(chi2_stat <= chi2_crit),
            "equiprob_k": int(k_eq),
            "equiprob_df": int(df_eq),
            "equiprob_chi2": round(chi2_eq, 4),
            "equiprob_chi2_crit": round(chi2_crit_eq, 4),
            "equiprob_p_value": round(p_val_eq, 6),
            "equiprob_is_normal": bool(chi2_eq <= chi2_crit_eq),
        }
        return summary, bins_rows

    def _run_task1_normality(self) -> tuple[dict[str, Any], np.ndarray]:
        cfg = self.lab3_cfg["task1_normality"]
        t0 = self.warmup_time
        t_long = float(cfg["long_sim_time"])
        t_short = float(cfg["short_sim_time"])
        n_rep = int(cfg["n_replications"])
        n_bins = int(cfg.get("n_bins", 12))

        print(f"[1/6] Задача 1: Проверка нормальности (N={n_rep}, T_long={t_long}, T_short={t_short})...")

        secondary_cols = ["body_queue_length", "body_busy_places", "paint_busy_places"]
        long_rows: list[dict[str, Any]] = []
        short_rows: list[dict[str, Any]] = []

        for rep in range(n_rep):
            seed_long = self.base_seed + 10000 + rep * 73
            art_l = self._run_once(t0 + t_long, seed_long)
            row_l: dict[str, Any] = {
                "replication": rep,
                "seed": seed_long,
                self.target_col: RunMetricsCalculator.calculate_interval_mean(
                    art_l.timeseries, self.target_col, t0, t0 + t_long
                ),
            }
            for sc in secondary_cols:
                row_l[sc] = RunMetricsCalculator.calculate_interval_mean(
                    art_l.timeseries, sc, t0, t0 + t_long
                )
            long_rows.append(row_l)

            seed_short = self.base_seed + 20000 + rep * 73
            art_s = self._run_once(t0 + t_short, seed_short)
            short_rows.append({
                "replication": rep,
                "seed": seed_short,
                self.target_col: RunMetricsCalculator.calculate_interval_mean(
                    art_s.timeseries, self.target_col, t0, t0 + t_short
                ),
            })

        df_long = pd.DataFrame(long_rows)
        df_short = pd.DataFrame(short_rows)
        df_long.to_csv(self.output_dir / "task1_long_runs.csv", index=False)
        df_short.to_csv(self.output_dir / "task1_short_runs.csv", index=False)

        vals_long = df_long[self.target_col].to_numpy(dtype=float)
        vals_short = df_short[self.target_col].to_numpy(dtype=float)

        long_summary, long_bins = self._chi2_normality(vals_long, self.alpha, n_bins=n_bins)
        short_summary, _ = self._chi2_normality(vals_short, self.alpha, n_bins=n_bins)
        pd.DataFrame(long_bins).to_csv(self.output_dir / "task1_chi2_bins.csv", index=False)

        other_rows = []
        for col in [self.target_col] + secondary_cols:
            s_col, _ = self._chi2_normality(df_long[col].to_numpy(dtype=float), self.alpha, n_bins=n_bins)
            s_col["response"] = col
            other_rows.append(s_col)
        pd.DataFrame(other_rows).to_csv(self.output_dir / "task1_other_responses.csv", index=False)

        result = {
            "t_warmup": t0,
            "long_sim_time": t_long,
            "short_sim_time": t_short,
            "n_replications": n_rep,
            "alpha": self.alpha,
            "long_runs": long_summary,
            "short_runs": short_summary,
            "chi2_bins": long_bins,
            "all_continuous_responses": other_rows,
        }
        return result, vals_long

    def _run_task2_and_task3(self) -> tuple[dict[str, Any], dict[str, Any], np.ndarray]:
        cfg2 = self.lab3_cfg["task2_estimates"]
        cfg3 = self.lab3_cfg["task3_precision"]
        t0 = self.warmup_time
        t_stat = float(cfg2["sim_time"])
        n2 = int(cfg2["n_replications"])
        n3_max = int(cfg3["max_replications"])
        target_rel_err = float(cfg3.get("target_rel_error", 0.05))

        print(f"[2-3/6] Задачи 2 и 3: Оценки (n={n2}) и кривая точности (N_max={n3_max}, T_stat={t_stat})...")

        task2_full_rows: list[dict[str, Any]] = []
        target_values: list[float] = []

        for rep in range(n3_max):
            seed = self.base_seed + 30000 + rep * 101
            art = self._run_once(t0 + t_stat, seed)
            pq = RunMetricsCalculator.calculate_interval_mean(
                art.timeseries, self.target_col, t0, t0 + t_stat
            )
            target_values.append(pq)
            if rep < n2:
                means = RunMetricsCalculator.calculate_means(art, t_start=t0, t_end=t0 + t_stat)
                means["replication"] = rep
                means["seed"] = seed
                means[f"exact_{self.target_col}"] = pq
                task2_full_rows.append(means)

        df_t2_runs = pd.DataFrame(task2_full_rows)
        df_t2_runs.to_csv(self.output_dir / "task2_replications.csv", index=False)

        # Точечные и интервальные оценки для всех откликов в опыте n=20
        est_rows: list[dict[str, Any]] = []
        metric_cols = [
            "mean_paint_queue_length",
            "mean_body_queue_length",
            "mean_paint_busy_places",
            "mean_body_busy_places",
            "mean_paint_wait_time",
            "mean_body_wait_time",
            "mean_time_in_system_all",
            "mean_time_in_system_m1",
            "mean_time_in_system_m2",
        ]
        for col in metric_cols:
            if col not in df_t2_runs.columns:
                continue
            arr = df_t2_runs[col].to_numpy(dtype=float)
            st = self._ci_stats(arr, self.alpha)
            st["response"] = col
            est_rows.append(st)
        df_est = pd.DataFrame(est_rows)
        df_est.to_csv(self.output_dir / "task2_estimates.csv", index=False)

        vals_arr = np.array(target_values, dtype=float)
        pilot_20 = vals_arr[:n2]
        pilot_stats = self._ci_stats(pilot_20, self.alpha)

        # Теоретическое число прогонов для target_rel_error
        def required_n_student(mean_val: float, sd_val: float, rel_tol: float) -> int:
            if abs(mean_val) < 1e-12 or sd_val <= 0:
                return 2
            for n_cand in range(2, 100000):
                tc = float(stats.t.ppf(1.0 - self.alpha / 2.0, n_cand - 1))
                if tc * sd_val / math.sqrt(n_cand) <= rel_tol * abs(mean_val):
                    return n_cand
            return 100000

        n_theor_pilot = required_n_student(pilot_stats["mean"], pilot_stats["std"], target_rel_err)
        full_stats = self._ci_stats(vals_arr, self.alpha)
        n_theor_full = required_n_student(full_stats["mean"], full_stats["std"], target_rel_err)
        n_asymp_pilot = int(math.ceil((stats.norm.ppf(1.0 - self.alpha / 2.0) * pilot_stats["std"] / (target_rel_err * pilot_stats["mean"])) ** 2))

        # Кривая точности от числа прогонов n = 3..n3_max
        curve_rows: list[dict[str, Any]] = []
        for n in range(3, n3_max + 1):
            st = self._ci_stats(vals_arr[:n], self.alpha)
            curve_rows.append({
                "n_runs": n,
                "mean": round(st["mean"], 6),
                "std": round(st["std"], 6),
                "half_width": round(st["half_width"], 6),
                "ci_low": round(st["ci_low"], 6),
                "ci_high": round(st["ci_high"], 6),
                "rel_error_pct": round(st["rel_error_pct"], 4),
            })
        df_curve = pd.DataFrame(curve_rows)
        df_curve.to_csv(self.output_dir / "task3_precision_curve.csv", index=False)

        target_pct = target_rel_err * 100.0
        rel_series = df_curve["rel_error_pct"].to_numpy(dtype=float)
        n_series = df_curve["n_runs"].to_numpy(dtype=int)

        first_idx = np.where(rel_series <= target_pct)[0]
        n_first_cross = int(n_series[first_idx[0]]) if len(first_idx) > 0 else None

        n_stable = None
        for idx in range(len(rel_series)):
            if np.all(rel_series[idx:] <= target_pct):
                n_stable = int(n_series[idx])
                break

        task2_res = {
            "t_warmup": t0,
            "sim_time_stationary": t_stat,
            "n_replications": n2,
            "alpha": self.alpha,
            "primary_estimate": pilot_stats,
            "all_responses_estimates": est_rows,
        }
        task3_res = {
            "t_warmup": t0,
            "sim_time_stationary": t_stat,
            "max_replications": n3_max,
            "target_rel_error_pct": target_pct,
            "n_theor_from_pilot20": n_theor_pilot,
            "n_asymp_from_pilot20": n_asymp_pilot,
            "n_theor_from_full": n_theor_full,
            "n_empirical_first_cross": n_first_cross,
            "n_empirical_stable": n_stable,
            "final_estimate": full_stats,
        }
        return task2_res, task3_res, pilot_20

    def _run_task4_transient(self, ref_samples: np.ndarray) -> dict[str, Any]:
        cfg4 = self.lab3_cfg["task4_transient"]
        obs_time = float(cfg4["obs_time"])
        n_rep = int(cfg4["n_replications"])
        bin_w = float(cfg4["bin_width"])
        welch_w = int(cfg4.get("welch_window", 5))
        durations = sorted(float(x) for x in cfg4["compare_durations"])
        short_test_time = float(cfg4.get("short_test_time", 1000.0))
        bias_tol_pct = float(cfg4.get("bias_tol_pct", 2.0))
        t0 = self.warmup_time

        max_T = max(obs_time, max(durations))
        print(f"[4/6] Задача 4: Переходный период (M={n_rep}, T_max={max_T}, t0={t0})...")

        edges = np.arange(0.0, obs_time + 1e-9, bin_w)
        n_bins = len(edges) - 1
        bin_matrix = np.zeros((n_rep, n_bins), dtype=float)

        no_trunc_map: dict[float, list[float]] = {T: [] for T in durations}
        trunc_map: dict[float, list[float]] = {T: [] for T in durations}

        for rep in range(n_rep):
            seed = self.base_seed + 40000 + rep * 41
            art = self._run_once(max_T, seed)
            bin_matrix[rep, :] = RunMetricsCalculator.calculate_bin_means(
                art.timeseries, self.target_col, edges
            )
            for T in durations:
                no_trunc_map[T].append(
                    RunMetricsCalculator.calculate_interval_mean(art.timeseries, self.target_col, 0.0, T)
                )
                trunc_map[T].append(
                    RunMetricsCalculator.calculate_interval_mean(art.timeseries, self.target_col, t0, T)
                )

        ens_mean = bin_matrix.mean(axis=0)
        ens_sd = bin_matrix.std(axis=0, ddof=1)
        ens_se = ens_sd / math.sqrt(n_rep)
        welch_smooth = pd.Series(ens_mean).rolling(window=welch_w, center=True, min_periods=1).mean().to_numpy()

        # Накопленные средние от 0 и от t0
        cum_from_0 = np.cumsum(ens_mean) / np.arange(1, n_bins + 1)
        start_idx = int(round(t0 / bin_w))
        cum_from_t0 = np.full(n_bins, np.nan, dtype=float)
        if start_idx < n_bins:
            tail = ens_mean[start_idx:]
            cum_from_t0[start_idx:] = np.cumsum(tail) / np.arange(1, len(tail) + 1)

        # MSER на ансамблевом профиле (ищем d, минимизирующий MSER = var / (k - d))
        half_limit = n_bins // 2
        mser_vals = []
        for d in range(half_limit):
            sub = ens_mean[d:]
            mser_vals.append(float(np.var(sub, ddof=1) / len(sub)))
        d_mser = int(np.argmin(mser_vals))
        t0_mser = float(edges[d_mser])

        # Welch stabilization: первая точка, после которой сглаженная кривая держится в пределах допуска
        ref_mean = float(np.mean(ref_samples))
        welch_se = ens_se / math.sqrt(max(1, welch_w))
        tol_band = max(0.12 * ref_mean, 2.5 * float(np.median(welch_se)))
        t0_welch = t0
        for d in range(half_limit):
            if np.all(np.abs(welch_smooth[d:half_limit] - ref_mean) <= tol_band):
                t0_welch = float(edges[d])
                break

        profile_df = pd.DataFrame({
            "t_left": edges[:-1],
            "t_right": edges[1:],
            "t_mid": 0.5 * (edges[:-1] + edges[1:]),
            "ensemble_mean": np.round(ens_mean, 6),
            "ensemble_se": np.round(ens_se, 6),
            "welch_smooth": np.round(welch_smooth, 6),
            "cum_mean_from_0": np.round(cum_from_0, 6),
            "cum_mean_from_t0": np.round(cum_from_t0, 6),
        })
        profile_df.to_csv(self.output_dir / "task4_transient_profile.csv", index=False)

        # Сравнение прогонов разной длины с усечением и без усечения vs эталонная стационарная выборка
        stat_ens_mean = float(np.mean(trunc_map[max(durations)]))
        comp_rows: list[dict[str, Any]] = []
        for T in durations:
            arr_no = np.array(no_trunc_map[T], dtype=float)
            arr_tr = np.array(trunc_map[T], dtype=float)
            m_no, se_no = float(arr_no.mean()), float(arr_no.std(ddof=1) / math.sqrt(n_rep))
            m_tr, se_tr = float(arr_tr.mean()), float(arr_tr.std(ddof=1) / math.sqrt(n_rep))
            bias_no_pct = (m_no - stat_ens_mean) / stat_ens_mean * 100.0
            bias_tr_pct = (m_tr - stat_ens_mean) / stat_ens_mean * 100.0
            t_no, p_no = stats.ttest_ind(arr_no, ref_samples, equal_var=False)
            t_tr, p_tr = stats.ttest_ind(arr_tr, ref_samples, equal_var=False)
            comp_rows.append({
                "duration_T": T,
                "no_trunc_mean": round(m_no, 6),
                "no_trunc_se": round(se_no, 6),
                "no_trunc_bias_pct": round(bias_no_pct, 3),
                "no_trunc_ttest_p": round(float(p_no), 6),
                "trunc_mean": round(m_tr, 6),
                "trunc_se": round(se_tr, 6),
                "trunc_bias_pct": round(bias_tr_pct, 3),
                "trunc_ttest_p": round(float(p_tr), 6),
            })

        df_comp = pd.DataFrame(comp_rows)
        df_comp.to_csv(self.output_dir / "task4_duration_comparison.csv", index=False)

        # Минимальное время прогона для устойчивого попадания в допуск по смещению <= bias_tol_pct
        def first_stable_duration(key: str) -> float | None:
            for idx in range(len(comp_rows)):
                if all(abs(r[key]) <= bias_tol_pct for r in comp_rows[idx:]):
                    return float(comp_rows[idx]["duration_T"])
            return None

        min_T_no = first_stable_duration("no_trunc_bias_pct")
        min_T_tr = first_stable_duration("trunc_bias_pct")
        speedup = (min_T_no / min_T_tr) if (min_T_no and min_T_tr) else None

        short_row = next((r for r in comp_rows if abs(r["duration_T"] - short_test_time) < 1e-6), comp_rows[len(comp_rows) // 2])

        return {
            "obs_time": obs_time,
            "n_replications": n_rep,
            "bin_width": bin_w,
            "warmup_used": t0,
            "t0_mser_detected": t0_mser,
            "t0_welch_detected": t0_welch,
            "ref_stationary_mean": round(ref_mean, 6),
            "ref_stationary_se": round(float(np.std(ref_samples, ddof=1) / math.sqrt(len(ref_samples))), 6),
            "ensemble_stationary_mean": round(stat_ens_mean, 6),
            "bias_tol_pct": bias_tol_pct,
            "min_T_without_trunc": min_T_no,
            "min_T_with_trunc": min_T_tr,
            "run_time_reduction_factor": round(speedup, 3) if speedup else None,
            "short_run_check": short_row,
            "duration_comparison": comp_rows,
        }

    def _run_task5_continuous(self, task2_pilot: np.ndarray) -> dict[str, Any]:
        cfg5 = self.lab3_cfg["task5_continuous"]
        t0 = self.warmup_time
        batch_len = float(cfg5["batch_len"])
        n_batches = int(cfg5["n_batches"])
        probe_lengths = [float(b) for b in cfg5["acf_probe_lengths"]]

        total_stat_time = n_batches * batch_len
        total_cont_time = t0 + total_stat_time
        print(f"[5/6] Задача 5: Непрерывный прогон (T_cont={total_cont_time}, K={n_batches}, B={batch_len})...")

        seed_cont = self.base_seed + 50000
        art = self._run_once(total_cont_time, seed_cont)

        # Основные K батчей длины batch_len
        main_edges = np.linspace(t0, total_cont_time, n_batches + 1)
        batches = RunMetricsCalculator.calculate_bin_means(art.timeseries, self.target_col, main_edges)

        df_batches = pd.DataFrame({
            "batch_id": np.arange(1, n_batches + 1),
            "t_start": main_edges[:-1],
            "t_end": main_edges[1:],
            self.target_col: np.round(batches, 6),
        })
        df_batches.to_csv(self.output_dir / "task5_continuous_batches.csv", index=False)

        # Зависимость автокорреляции r1 от длины батча B
        acf_rows: list[dict[str, Any]] = []
        for B in probe_lengths:
            k_b = int(total_stat_time // B)
            if k_b < 6:
                continue
            b_edges = np.linspace(t0, t0 + k_b * B, k_b + 1)
            b_means = RunMetricsCalculator.calculate_bin_means(art.timeseries, self.target_col, b_edges)
            r1 = float(np.corrcoef(b_means[:-1], b_means[1:])[0, 1])
            crit_band = 1.96 / math.sqrt(k_b)
            # Ljung-Box Q на лаге 1 (и до 5 при достаточном k_b)
            max_lag = min(5, max(1, k_b // 4))
            # Ручной расчет Q для прозрачности и скорости
            centered = b_means - np.mean(b_means)
            denom = float(np.sum(centered ** 2))
            q_stat = 0.0
            for lag in range(1, max_lag + 1):
                rk = float(np.sum(centered[:-lag] * centered[lag:]) / denom) if denom > 0 else 0.0
                q_stat += (rk ** 2) / (k_b - lag)
            q_stat *= k_b * (k_b + 2)
            lb_p = float(1.0 - stats.chi2.cdf(q_stat, max_lag))

            acf_rows.append({
                "batch_len": B,
                "k_batches": k_b,
                "mean": round(float(b_means.mean()), 6),
                "std": round(float(b_means.std(ddof=1)), 6),
                "lag1_acf": round(r1, 4),
                "crit_bound": round(crit_band, 4),
                "lag1_significant": bool(abs(r1) > crit_band),
                "ljung_box_lags": max_lag,
                "ljung_box_Q": round(q_stat, 4),
                "ljung_box_p": round(lb_p, 6),
                "independent_h0_accepted": bool(lb_p > self.alpha and abs(r1) <= crit_band),
            })

        pd.DataFrame(acf_rows).to_csv(self.output_dir / "task5_acf_by_batch_len.csv", index=False)

        # Сравнение непрерывного прогона (K=20 батчей) с 20 независимыми прогонами (Task 2)
        cont_stats = self._ci_stats(batches, self.alpha)
        rep_stats = self._ci_stats(task2_pilot, self.alpha)

        t_stat_cmp, t_pval = stats.ttest_ind(batches, task2_pilot, equal_var=False)
        var_c = float(np.var(batches, ddof=1))
        var_r = float(np.var(task2_pilot, ddof=1))
        f_stat = max(var_c, var_r) / min(var_c, var_r) if min(var_c, var_r) > 0 else 1.0
        df1 = len(batches) - 1 if var_c >= var_r else len(task2_pilot) - 1
        df2 = len(task2_pilot) - 1 if var_c >= var_r else len(batches) - 1
        f_pval = float(2.0 * min(stats.f.cdf(f_stat, df1, df2), 1.0 - stats.f.cdf(f_stat, df1, df2)))
        lev_stat, lev_pval = stats.levene(batches, task2_pilot)
        sw_stat, sw_pval = stats.shapiro(batches)

        r1_main = float(np.corrcoef(batches[:-1], batches[1:])[0, 1])
        crit_main = 1.96 / math.sqrt(n_batches)

        time_repeated = n_batches * (t0 + batch_len)
        time_continuous = total_cont_time
        warmup_saved = time_repeated - time_continuous

        comp_summary = [
            {"method": "Повторные прогоны (N=20)", **rep_stats, "total_sim_time": time_repeated},
            {"method": "Непрерывный прогон (K=20 батчей)", **cont_stats, "total_sim_time": time_continuous},
        ]
        pd.DataFrame(comp_summary).to_csv(self.output_dir / "task5_comparison.csv", index=False)

        hypothesis_ok = bool(
            float(t_pval) > self.alpha
            and float(f_pval) > self.alpha
            and abs(r1_main) <= crit_main
        )

        return {
            "t_warmup": t0,
            "batch_len": batch_len,
            "n_batches": n_batches,
            "total_cont_time": time_continuous,
            "total_rep_time": time_repeated,
            "warmup_time_saved": warmup_saved,
            "continuous_stats": cont_stats,
            "repeated_stats": rep_stats,
            "lag1_acf_main": round(r1_main, 4),
            "lag1_crit_main": round(crit_main, 4),
            "shapiro_batches_p": round(float(sw_pval), 6),
            "welch_ttest_stat": round(float(t_stat_cmp), 4),
            "welch_ttest_p": round(float(t_pval), 6),
            "fisher_F_stat": round(float(f_stat), 4),
            "fisher_F_p": round(float(f_pval), 6),
            "levene_stat": round(float(lev_stat), 4),
            "levene_p": round(float(lev_pval), 6),
            "hypothesis_confirmed": hypothesis_ok,
            "acf_by_batch_len": acf_rows,
        }

    def _run_task6_sensitivity(self) -> dict[str, Any]:
        cfg6 = self.lab3_cfg["task6_sensitivity"]
        t0 = self.warmup_time
        t_stat = float(cfg6["sim_time"])
        reps = int(cfg6["replications_per_point"])
        resp_tol = float(cfg6.get("target_response_rel_tol", 0.05))
        params_cfg = cfg6["parameters"]

        print(f"[6/6] Задача 6: Чувствительность к {len(params_cfg)} параметрам (R={reps}, T_stat={t_stat})...")

        seeds = [self.base_seed + 60000 + r * 131 for r in range(reps)]

        # Базовый прогон с общими случайными числами (CRN)
        base_vals = np.array([
            RunMetricsCalculator.calculate_interval_mean(
                self._run_once(t0 + t_stat, s).timeseries, self.target_col, t0, t0 + t_stat
            )
            for s in seeds
        ], dtype=float)
        base_mean = float(base_vals.mean())
        base_se = float(base_vals.std(ddof=1) / math.sqrt(reps))

        curve_rows: list[dict[str, Any]] = []
        summary_rows: list[dict[str, Any]] = []

        for p_info in params_cfg:
            path = p_info["path"]
            label = p_info["label"]
            x0 = float(self._get_nested_val(self.base_config, path))
            deltas = sorted(float(d) for d in p_info["deltas"])

            p_points: list[tuple[float, float]] = []
            for d in deltas:
                if abs(d) < 1e-12:
                    vals = base_vals
                else:
                    x_new = round(x0 * (1.0 + d), 8)
                    vals = np.array([
                        RunMetricsCalculator.calculate_interval_mean(
                            self._run_once(t0 + t_stat, s, overrides={path: x_new}).timeseries,
                            self.target_col, t0, t0 + t_stat,
                        )
                        for s in seeds
                    ], dtype=float)
                y_mean = float(vals.mean())
                diff = vals - base_vals
                diff_se = float(diff.std(ddof=1) / math.sqrt(reps)) if reps > 1 else 0.0
                rel_y_pct = (y_mean - base_mean) / base_mean * 100.0
                p_points.append((d, y_mean))
                curve_rows.append({
                    "param_path": path,
                    "param_label": label,
                    "nominal_value": x0,
                    "delta_rel": d,
                    "delta_pct": round(d * 100.0, 2),
                    "param_value": round(x0 * (1.0 + d), 6),
                    "response_mean": round(y_mean, 6),
                    "paired_diff_se": round(diff_se, 6),
                    "response_rel_change_pct": round(rel_y_pct, 4),
                })

            # Расчет локальной эластичности методом МНК по окрестности |delta| <= 10%
            loc_pts = [(d, (y - base_mean) / base_mean) for d, y in p_points if abs(d) <= 0.10 + 1e-9]
            if len(loc_pts) < 3:
                loc_pts = [(d, (y - base_mean) / base_mean) for d, y in p_points]
            dx_arr = np.array([pt[0] for pt in loc_pts], dtype=float)
            dy_arr = np.array([pt[1] for pt in loc_pts], dtype=float)
            elasticity = float(np.sum(dx_arr * dy_arr) / np.sum(dx_arr ** 2)) if np.sum(dx_arr ** 2) > 0 else 0.0
            abs_sens = elasticity * base_mean / x0 if x0 != 0 else 0.0
            h_step = float(np.max(np.abs(dx_arr)))

            tol_pct_lin = (resp_tol * 100.0 / abs(elasticity)) if abs(elasticity) > 1e-6 else float("inf")
            tol_abs_lin = x0 * (tol_pct_lin / 100.0) if not math.isinf(tol_pct_lin) else float("inf")

            # Эмпирическая оценка допустимой погрешности (минимальное |delta_X|, где |delta_Y| = resp_tol*100%)
            target_y_pct = resp_tol * 100.0
            neg_cross = None
            pos_cross = None
            rel_pts = [(d * 100.0, abs((y - base_mean) / base_mean * 100.0)) for d, y in p_points]
            neg_side = sorted([(abs(dp), dy) for dp, dy in rel_pts if dp < 0])
            pos_side = sorted([(abs(dp), dy) for dp, dy in rel_pts if dp > 0])

            def find_crossing(side_pts: list[tuple[float, float]]) -> float | None:
                prev_x, prev_y = 0.0, 0.0
                for x_p, y_p in side_pts:
                    if y_p >= target_y_pct:
                        if y_p == prev_y:
                            return x_p
                        return prev_x + (target_y_pct - prev_y) / (y_p - prev_y) * (x_p - prev_x)
                    prev_x, prev_y = x_p, y_p
                return None

            neg_cross = find_crossing(neg_side)
            pos_cross = find_crossing(pos_side)
            crosses = [c for c in (neg_cross, pos_cross) if c is not None]
            emp_tol_pct = min(crosses) if crosses else None

            summary_rows.append({
                "param_path": path,
                "param_label": label,
                "nominal_value": x0,
                "diff_step_pct": round(h_step * 100.0, 1),
                "abs_sensitivity_dYdX": round(abs_sens, 6),
                "elasticity_S": round(elasticity, 4),
                "abs_elasticity": round(abs(elasticity), 4),
                "sufficient_tol_lin_pct": round(tol_pct_lin, 3) if not math.isinf(tol_pct_lin) else None,
                "sufficient_tol_lin_abs": round(tol_abs_lin, 5) if not math.isinf(tol_abs_lin) else None,
                "sufficient_tol_emp_pct": round(emp_tol_pct, 3) if emp_tol_pct is not None else f">{max(abs(d)*100 for d in deltas):.0f}%",
                "sufficient_tol_emp_abs": round(x0 * emp_tol_pct / 100.0, 5) if emp_tol_pct is not None else None,
            })

        summary_rows.sort(key=lambda r: r["abs_elasticity"], reverse=True)
        pd.DataFrame(curve_rows).to_csv(self.output_dir / "task6_sensitivity_curves.csv", index=False)
        pd.DataFrame(summary_rows).to_csv(self.output_dir / "task6_sensitivity_summary.csv", index=False)

        return {
            "t_warmup": t0,
            "sim_time_stationary": t_stat,
            "replications_per_point": reps,
            "baseline_mean": round(base_mean, 6),
            "baseline_se": round(base_se, 6),
            "target_response_rel_tol_pct": resp_tol * 100.0,
            "summary": summary_rows,
            "curves": curve_rows,
        }

    def run_all(self) -> tuple[Path, dict[str, Any]]:
        print("=" * 64)
        print(f"ЛАБОРАТОРНАЯ РАБОТА №3 | Отклик: {self.target_label} ({self.target_col})")
        print(f"Директория результатов: {self.output_dir.resolve()}")
        print("=" * 64)

        task1_res, ref_samples = self._run_task1_normality()
        task2_res, task3_res, task2_pilot = self._run_task2_and_task3()
        task4_res = self._run_task4_transient(ref_samples)
        task5_res = self._run_task5_continuous(task2_pilot)
        task6_res = self._run_task6_sensitivity()

        all_results = {
            "meta": {
                "target_response": self.target_col,
                "target_response_label": self.target_label,
                "alpha": self.alpha,
                "warmup_time": self.warmup_time,
                "base_seed": self.base_seed,
                "output_dir": str(self.output_dir),
            },
            "task1_normality": task1_res,
            "task2_estimates": task2_res,
            "task3_precision": task3_res,
            "task4_transient": task4_res,
            "task5_continuous": task5_res,
            "task6_sensitivity": task6_res,
        }

        results_json = self.output_dir / "lab3_results.json"
        with open(results_json, "w", encoding="utf-8") as f:
            json.dump(all_results, f, indent=2, ensure_ascii=False)

        print(f"\n[+] Расчеты ЛР №3 завершены. JSON сохранен: {results_json}")
        return self.output_dir, all_results

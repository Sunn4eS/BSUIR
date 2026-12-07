from typing import Dict, Any, List, Optional, Sequence
import numpy as np
import pandas as pd


class RunMetricsCalculator:
    """Извлекает единые средние значения всех откликов из прогона."""

    @staticmethod
    def calculate_interval_mean(
        ts_data: List[Dict[str, Any]],
        col: str,
        t_start: float = 0.0,
        t_end: Optional[float] = None,
    ) -> float:
        """Точное интегральное среднее ступенчатого отклика на отрезке [t_start, t_end]."""
        if not ts_data or len(ts_data) < 2:
            return float(ts_data[0].get(col, 0.0)) if ts_data else 0.0

        t = np.array([r["timestamp"] for r in ts_data], dtype=float)
        y = np.array([r[col] for r in ts_data], dtype=float)
        if t_end is None:
            t_end = float(t[-1])
        if t_end <= t_start:
            return 0.0

        mask = np.diff(t) > 0
        if not np.any(mask):
            return float(y[-1])

        a = np.maximum(t[:-1][mask], t_start)
        b = np.minimum(t[1:][mask], t_end)
        dur = np.maximum(0.0, b - a)
        return float(np.sum(y[:-1][mask] * dur) / (t_end - t_start))

    @staticmethod
    def calculate_bin_means(
        ts_data: List[Dict[str, Any]],
        col: str,
        edges: Sequence[float] | np.ndarray,
    ) -> np.ndarray:
        """Интегральные средние ступенчатого отклика по последовательности интервалов (edges)."""
        edges_arr = np.asarray(edges, dtype=float)
        n_bins = len(edges_arr) - 1
        if n_bins <= 0 or not ts_data or len(ts_data) < 2:
            return np.zeros(max(0, n_bins), dtype=float)

        t = np.array([r["timestamp"] for r in ts_data], dtype=float)
        y = np.array([r[col] for r in ts_data], dtype=float)
        mask = np.diff(t) > 0
        if not np.any(mask):
            return np.full(n_bins, float(y[-1]), dtype=float)

        t_starts = t[:-1][mask]
        t_ends = t[1:][mask]
        vals = y[:-1][mask]

        # Векторизованный расчет пересечения ступеней с батчами через префиксный интеграл
        cum_area = np.concatenate(([0.0], np.cumsum(vals * (t_ends - t_starts))))

        def integral_at(x: np.ndarray) -> np.ndarray:
            idx = np.searchsorted(t_ends, x, side="right")
            # Полные интервалы до idx, плюс частичный вклад текущего интервала
            res = np.zeros_like(x, dtype=float)
            valid = idx < len(t_starts)
            in_bounds = x > t_starts[np.minimum(idx, len(t_starts) - 1)]
            res += cum_area[idx]
            active = valid & in_bounds
            if np.any(active):
                ia = idx[active]
                res[active] += vals[ia] * (x[active] - t_starts[ia])
            # Точки правее последнего t_ends
            past_end = idx >= len(t_starts)
            if np.any(past_end):
                res[past_end] = cum_area[-1]
            return res

        areas = integral_at(edges_arr)
        widths = np.diff(edges_arr)
        return np.diff(areas) / np.where(widths > 0, widths, 1.0)

    @staticmethod
    def calculate_additive_interval_rate(
        ts_data: List[Dict[str, Any]],
        col: str,
        t_start: float = 0.0,
        t_end: Optional[float] = None,
        per_time_unit: float = 1000.0,
    ) -> float:
        """Скорость накопления аддитивного счетчика на отрезке [t_start, t_end]."""
        if not ts_data:
            return 0.0
        t = np.array([r["timestamp"] for r in ts_data], dtype=float)
        y = np.array([r[col] for r in ts_data], dtype=float)
        if t_end is None:
            t_end = float(t[-1])
        if t_end <= t_start:
            return 0.0

        idx0 = max(0, int(np.searchsorted(t, t_start, side="right")) - 1)
        idx1 = max(0, int(np.searchsorted(t, t_end, side="right")) - 1)
        delta = max(0.0, float(y[idx1] - y[idx0]))
        return delta / (t_end - t_start) * per_time_unit

    @staticmethod
    def calculate_means(
        artifacts,
        t_start: float = 0.0,
        t_end: Optional[float] = None,
    ) -> Dict[str, float]:
        summary_row: Dict[str, float] = {}

        # 1. Аддитивные и финальные отклики (из summary)
        summary_row["total_serviced"] = artifacts.summary.get("total_serviced", 0)
        summary_row["finished_model_1"] = artifacts.summary.get("finished_model_1", 0)
        summary_row["finished_model_2"] = artifacts.summary.get("finished_model_2", 0)
        summary_row["preemptions_model_2"] = artifacts.summary.get("preemptions_model_2", 0)
        summary_row["run_duration"] = artifacts.summary.get("run_duration", 0.0)

        # 2. Непрерывные отклики (Time-Weighted Averages, точный интеграл ступенчатой функции)
        ts_data = artifacts.timeseries
        if ts_data and len(ts_data) > 1:
            df_ts = pd.DataFrame(ts_data).sort_values("timestamp", kind="mergesort").reset_index(drop=True)
            t0_actual = max(float(df_ts["timestamp"].iloc[0]), t_start)
            t1_actual = float(df_ts["timestamp"].iloc[-1]) if t_end is None else min(float(df_ts["timestamp"].iloc[-1]), t_end)
            total_time = t1_actual - t0_actual

            continuous_cols = [
                "body_queue_length", "body_busy_places",
                "paint_queue_length", "paint_busy_places"
            ]
            if t_start == 0.0 and t_end is None:
                dt = df_ts["timestamp"].diff().fillna(0.0)
                for col in continuous_cols:
                    if col in df_ts.columns and total_time > 0:
                        y_prev = df_ts[col].shift(1).fillna(df_ts[col].iloc[0])
                        time_weighted_mean = (y_prev * dt).sum() / total_time
                        summary_row[f"mean_{col}"] = round(float(time_weighted_mean), 4)
            else:
                for col in continuous_cols:
                    if col in df_ts.columns and total_time > 0:
                        val = RunMetricsCalculator.calculate_interval_mean(ts_data, col, t0_actual, t1_actual)
                        summary_row[f"mean_{col}"] = round(val, 4)

        # 3. Дискретные отклики (Выборочные средние, с опциональной фильтрацией по exit_time >= t_start)
        cars_data = artifacts.cars
        if cars_data:
            df_cars = pd.DataFrame(cars_data)
            if t_start > 0.0 and "exit_time" in df_cars.columns:
                df_cars = df_cars[df_cars["exit_time"] >= t_start]
            if t_end is not None and "exit_time" in df_cars.columns:
                df_cars = df_cars[df_cars["exit_time"] <= t_end]

            if not df_cars.empty:
                summary_row["mean_time_in_system_all"] = round(float(df_cars["time_in_system"].mean()), 4)
                summary_row["mean_body_wait_time"] = round(float(df_cars["body_wait_time"].mean()), 4)
                summary_row["mean_paint_wait_time"] = round(float(df_cars["paint_wait_time"].mean()), 4)

                for m in [1, 2]:
                    m_df = df_cars[df_cars["model_type"] == m]
                    val = float(m_df["time_in_system"].mean()) if not m_df.empty else 0.0
                    summary_row[f"mean_time_in_system_m{m}"] = round(val, 4)

        return summary_row
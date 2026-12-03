from typing import Dict, Any, List
import pandas as pd


class RunMetricsCalculator:
    """Извлекает единые средние значения всех откликов из прогона."""

    @staticmethod
    def calculate_means(artifacts) -> Dict[str, float]:
        summary_row = {}

        # 1. Аддитивные и финальные отклики (из summary)
        summary_row["total_serviced"] = artifacts.summary.get("total_serviced", 0)
        summary_row["finished_model_1"] = artifacts.summary.get("finished_model_1", 0)
        summary_row["finished_model_2"] = artifacts.summary.get("finished_model_2", 0)
        summary_row["preemptions_model_2"] = artifacts.summary.get("preemptions_model_2", 0)
        summary_row["run_duration"] = artifacts.summary.get("run_duration", 0.0)

        # 2. Непрерывные отклики (Time-Weighted Averages)
        ts_data = artifacts.timeseries
        if ts_data and len(ts_data) > 1:
            df_ts = pd.DataFrame(ts_data).sort_values("timestamp")
            # Расчет длительностей интервалов dt
            dt = df_ts["timestamp"].diff().fillna(0.0)
            total_time = df_ts["timestamp"].iloc[-1] - df_ts["timestamp"].iloc[0]

            continuous_cols = [
                "body_queue_length", "body_busy_places",
                "paint_queue_length", "paint_busy_places"
            ]
            for col in continuous_cols:
                if col in df_ts.columns and total_time > 0:
                    # Интеграл: sum(значение * dt) / T
                    time_weighted_mean = (df_ts[col] * dt).sum() / total_time
                    summary_row[f"mean_{col}"] = round(time_weighted_mean, 4)

        # 3. Дискретные отклики (Выборочные средние)
        cars_data = artifacts.cars
        if cars_data:
            df_cars = pd.DataFrame(cars_data)
            summary_row["mean_time_in_system_all"] = round(df_cars["time_in_system"].mean(), 4)
            summary_row["mean_body_wait_time"] = round(df_cars["body_wait_time"].mean(), 4)
            summary_row["mean_paint_wait_time"] = round(df_cars["paint_wait_time"].mean(), 4)

            # Средние по типам авто
            for m in [1, 2]:
                m_df = df_cars[df_cars["model_type"] == m]
                val = m_df["time_in_system"].mean() if not m_df.empty else 0.0
                summary_row[f"mean_time_in_system_m{m}"] = round(val, 4)

        return summary_row
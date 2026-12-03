"""
experiment_runner.py - Диспетчер параметрического анализа.
"""
import copy
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Type, Any
import numpy as np
import pandas as pd

from core.base import ISimulationModel
from utils.metrics_summary import RunMetricsCalculator


class ParametricExperimentRunner:
    """Управляет проведением серии прогонов с изменением параметров."""

    def __init__(self, config_path: str, model_cls: Type[ISimulationModel]):
        self.config_path = Path(config_path)
        self.model_cls = model_cls
        with open(self.config_path, "r", encoding="utf-8") as f:
            self.base_config = json.load(f)

        self.sweep_cfg = self.base_config.get("parameter_sweep", {})
        if not self.sweep_cfg:
            raise ValueError("Секция 'parameter_sweep' не найдена в конфигурации!")

        self.target_path = self.sweep_cfg["target_param"]
        self.start = float(self.sweep_cfg["start"])
        self.stop = float(self.sweep_cfg["stop"])
        self.step = float(self.sweep_cfg["step"])
        self.replications = int(self.sweep_cfg.get("replications_per_step", 1))

        self.exp_dir = self._init_exp_dir()
        # Тихий логгер для массовых прогонов
        self.silent_logger = logging.getLogger("ExperimentSilent")
        self.silent_logger.handlers.clear()
        self.silent_logger.addHandler(logging.NullHandler())

    def _init_exp_dir(self) -> Path:
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        param_clean_name = self.target_path.replace(".", "_")
        target_dir = Path("./data/experiments") / f"{timestamp}_sweep_{param_clean_name}"
        target_dir.mkdir(parents=True, exist_ok=True)
        with open(target_dir / "sweep_config.json", "w", encoding="utf-8") as f:
            json.dump(self.base_config, f, indent=2, ensure_ascii=False)
        return target_dir

    def _set_nested_val(self, d: dict, path: str, value: Any):
        """Устанавливает значение в словаре по точечному пути (a.b.c)."""
        keys = path.split(".")
        for k in keys[:-1]:
            d = d[k]
        d[keys[-1]] = value

    def run_sweep(self) -> Path:
        values_range = np.arange(self.start, self.stop + self.step / 2, self.step)
        print(f"[*] Старт параметрического анализа: {self.target_path}")
        print(f"[*] Диапазон: [{self.start} ... {self.stop}], шаг: {self.step}, точек: {len(values_range)}")
        print(f"[*] Репликаций на точку: {self.replications}")

        all_runs_data = []
        base_seed = self.base_config["simulation"]["seed"]

        for val in values_range:
            val_rounded = round(float(val), 4)
            print(f"\n---> Тестирование: {self.target_path} = {val_rounded}")

            for rep in range(self.replications):
                run_cfg = copy.deepcopy(self.base_config)
                # Подменяем варьируемый параметр
                self._set_nested_val(run_cfg, self.target_path, val_rounded)
                # Меняем зерно для каждой репликации
                run_cfg["simulation"]["seed"] = base_seed + rep * 1000 + int(val_rounded * 10)
                # Отключаем детальный трейсинг
                run_cfg["logging"]["trace_enabled"] = False

                model = self.model_cls(run_cfg, self.silent_logger)
                artifacts = model.build_and_run()

                # Сбор средних характеристик прогона
                run_metrics = RunMetricsCalculator.calculate_means(artifacts)
                run_metrics["param_value"] = val_rounded
                run_metrics["replication"] = rep
                all_runs_data.append(run_metrics)

        # Формируем итоговый датафрейм
        df_raw = pd.DataFrame(all_runs_data)
        df_raw.to_csv(self.exp_dir / "raw_replications.csv", index=False)

        # Усредняем по репликациям для каждой точки параметра
        df_grouped = df_raw.groupby("param_value").mean().drop(columns=["replication"]).reset_index()
        summary_csv = self.exp_dir / "experiment_summary.csv"
        df_grouped.to_csv(summary_csv, index=False)

        print(f"\n[+] Эксперимент завершен. Результаты сохранены в: {summary_csv}")
        return summary_csv
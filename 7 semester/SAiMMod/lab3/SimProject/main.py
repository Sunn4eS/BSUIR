import argparse

from models.sto_model import AutoRepairShopModel
from utils.experiment_plots import ExperimentPlotter
from engine.experiment_runner import ParametricExperimentRunner
from engine.runner import SimulationRunner


def parse_args():
    parser = argparse.ArgumentParser(description="SimPy Simulation & Experiment Platform")
    # можно вставить свой конфиг (не проверяется)
    parser.add_argument(
        "--config",
        type=str,
        default="config/config.json",
        help="Путь к конфигурационному JSON-файлу",
    )
    # режим работы
    parser.add_argument(
        "--mode",
        type=str,
        choices=["single", "sweep"],
        default="single",
        help="Режим: single (одиночный прогон) или sweep (серия экспериментов)",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    if args.mode == "single":
        # Одиночный прогон
        runner = SimulationRunner(args.config, AutoRepairShopModel)
        runner.execute()
    elif args.mode == "sweep":
        # Параметрический анализ
        exp_runner = ParametricExperimentRunner(args.config, AutoRepairShopModel)
        summary_csv = exp_runner.run_sweep()
        # Построение графиков
        ExperimentPlotter.plot_dependencies(summary_csv, exp_runner.target_path)


if __name__ == "__main__":
    main()
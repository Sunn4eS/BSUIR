import argparse

from models.sto_model import AutoRepairShopModel
from utils.experiment_plots import ExperimentPlotter
from utils.lab3_plots import Lab3Plotter
from utils.lab3_report import Lab3ReportGenerator
from utils.lab4_plots import Lab4Plotter
from utils.lab4_report import Lab4ReportGenerator
from engine.experiment_runner import ParametricExperimentRunner
from engine.lab3_runner import Lab3ExperimentRunner
from engine.lab4_runner import Lab4ExperimentRunner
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
        choices=["single", "sweep", "lab3", "lab4"],
        default="single",
        help="Режим: single (одиночный прогон), sweep (параметрический анализ), lab3 (ЛР3) или lab4 (ЛР4)",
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
    elif args.mode == "lab3":
        # Комплексное исследование свойств ИМ (ЛР №3)
        lab3_runner = Lab3ExperimentRunner(args.config, AutoRepairShopModel)
        output_dir, results = lab3_runner.run_all()
        Lab3Plotter.plot_all(output_dir, results)
        Lab3ReportGenerator.generate(output_dir, results)
    elif args.mode == "lab4":
        # Постановка экспериментов с ИМ (ЛР №4)
        lab4_runner = Lab4ExperimentRunner(args.config, AutoRepairShopModel)
        output_dir, results = lab4_runner.run_all()
        Lab4Plotter.plot_all(output_dir, results)
        Lab4ReportGenerator.generate(output_dir, results)


if __name__ == "__main__":
    main()
"""
experiment_plots.py - Построение графиков зависимостей Y = f(X).
"""
from pathlib import Path
import matplotlib.pyplot as plt
import pandas as pd


class ExperimentPlotter:
    """Строит графики зависимостей откликов от варьируемого параметра."""

    @staticmethod
    def plot_dependencies(summary_csv: Path, target_param_name: str) -> None:
        df = pd.read_csv(summary_csv)
        if df.empty:
            return

        graphs_dir = summary_csv.parent / "graphs"
        graphs_dir.mkdir(parents=True, exist_ok=True)

        x_col = "param_value"
        metric_cols = [c for c in df.columns if c != x_col]

        plt.style.use("seaborn-v0_8-whitegrid" if "seaborn-v0_8-whitegrid" in plt.style.available else "default")

        for col in metric_cols:
            fig, ax = plt.subplots(figsize=(9, 5), dpi=120)

            # Линия тренда + маркеры точек эксперимента
            ax.plot(
                df[x_col], df[col],
                marker="o", linewidth=2, markersize=6,
                color="#1A73E8", label=f"Среднее {col}"
            )

            clean_param = target_param_name.split(".")[-1]
            ax.set_title(f"Зависимость отклика '{col}' от {clean_param}", fontsize=12, pad=10)
            ax.set_xlabel(f"Варьируемый параметр ({target_param_name})", fontsize=10)
            ax.set_ylabel(f"Значение отклика: {col}", fontsize=10)
            ax.grid(True, linestyle="--", alpha=0.6)
            ax.legend(loc="best")

            fig.tight_layout()
            out_img = graphs_dir / f"dep_{col}.png"
            fig.savefig(out_img, dpi=150)
            plt.close(fig)

        print(f"[+] Все графики зависимостей ({len(metric_cols)} шт.) сохранены в: {graphs_dir}")
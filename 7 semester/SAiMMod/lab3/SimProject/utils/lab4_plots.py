"""
lab4_plots.py - Построение диаграмм для всех 4 задач ЛР №4.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401
import numpy as np
import pandas as pd


class Lab4Plotter:
    """Генератор диаграмм по результатам экспериментов ЛР №4."""

    @staticmethod
    def _configure_style() -> None:
        style = "seaborn-v0_8-whitegrid" if "seaborn-v0_8-whitegrid" in plt.style.available else "default"
        plt.style.use(style)
        plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial"]
        plt.rcParams["axes.unicode_minus"] = False
        plt.rcParams["axes.edgecolor"] = "#CCCCCC"
        plt.rcParams["axes.linewidth"] = 0.8

    @staticmethod
    def plot_all(output_dir: Path, results: dict[str, Any]) -> Path:
        Lab4Plotter._configure_style()
        graphs_dir = output_dir / "graphs"
        graphs_dir.mkdir(parents=True, exist_ok=True)

        target_label = results["meta"]["target_response_label"]

        Lab4Plotter._plot_task1(output_dir, graphs_dir, results["task1_approximation"], target_label)
        Lab4Plotter._plot_task2(output_dir, graphs_dir, results["task2_nonstationary"], target_label)
        Lab4Plotter._plot_task3(output_dir, graphs_dir, results["task3_dispatching"], target_label)
        Lab4Plotter._plot_task4(output_dir, graphs_dir, results["task4_two_factor"], target_label)

        print(f"[+] Все 4 комплекта диаграмм ЛР №4 сохранены в: {graphs_dir.resolve()}")
        return graphs_dir

    @staticmethod
    def _plot_task1(
        output_dir: Path,
        graphs_dir: Path,
        res: dict[str, Any],
        target_label: str,
    ) -> None:
        df_lvl = pd.read_csv(output_dir / "task1_levels.csv")
        df_dense = pd.read_csv(output_dir / "task1_dense_curves.csv")
        df_res = pd.read_csv(output_dir / "task1_residuals.csv")
        df_app = pd.read_csv(output_dir / "task1_approximations.csv")

        fig = plt.figure(figsize=(14, 9), dpi=140)
        gs = fig.add_gridspec(2, 2, width_ratios=[1.25, 1.0])

        # (:, 0) Экспериментальные точки + кривые аппроксимации
        ax_main = fig.add_subplot(gs[:, 0])
        ax_main.errorbar(
            df_lvl["param_value"],
            df_lvl["mean"],
            yerr=df_lvl["half_width"],
            fmt="o",
            color="#111111",
            ecolor="#555555",
            elinewidth=1.4,
            capsize=4,
            markersize=6,
            zorder=6,
            label=f"Эксперимент ±95% ДИ (R={res['replications_per_level']})",
        )

        app_map = {r["model_name"]: r for r in res["approximations"]}
        curves = [
            ("linear", "Линейная", "#DB4437", "--", 1.8),
            ("quadratic", "Квадратичная (полином 2 ст.)", "#F4B400", "-.", 1.9),
            ("exponential", "Экспоненциальная", "#7B1FA2", ":", 2.0),
            ("pk_rational", "Дробно-рациональная (Поллачека–Хинчина)", "#0F9D58", "-", 2.6),
        ]
        for col_name, model_name, color, ls, lw in curves:
            r_info = app_map[model_name]
            ax_main.plot(
                df_dense["x"],
                df_dense[col_name],
                color=color,
                linestyle=ls,
                linewidth=lw,
                label=f"{model_name} (R²={r_info['r2']:.4f})",
            )

        ax_main.set_title(
            f"Зависимость отклика «{target_label}» от параметра\n«{res['param_label']}» ({res['n_levels']} уровней)",
            fontsize=11,
        )
        ax_main.set_xlabel(f"{res['param_label']} ({res['param_path']})", fontsize=10)
        ax_main.set_ylabel(target_label, fontsize=10)
        ax_main.legend(fontsize=8.5, loc="upper left")

        # (0, 1) График остатков
        ax_resid = fig.add_subplot(gs[0, 1])
        ax_resid.axhline(0.0, color="#333333", linewidth=1.0)
        ax_resid.plot(df_res["param_value"], df_res["resid_linear"], marker="s", color="#DB4437", linewidth=1.5, label="Линейная")
        ax_resid.plot(df_res["param_value"], df_res["resid_quadratic"], marker="^", color="#F4B400", linewidth=1.5, label="Квадратичная")
        ax_resid.plot(df_res["param_value"], df_res["resid_pk_rational"], marker="o", color="#0F9D58", linewidth=2.0, label="Дробно-рац. (П-Х)")
        ax_resid.set_title("Остатки аппроксимации (y − ŷ)", fontsize=10.5)
        ax_resid.set_xlabel(res["param_label"], fontsize=9.5)
        ax_resid.set_ylabel("Ошибка y − ŷ", fontsize=9.5)
        ax_resid.legend(fontsize=8, loc="best")

        # (1, 1) Сравнение моделей по RMSE и R²_adj
        ax_cmp = fig.add_subplot(gs[1, 1])
        df_sorted = df_app.sort_values("rmse", ascending=False).reset_index(drop=True)
        y_pos = np.arange(len(df_sorted))
        colors_bar = [
            "#0F9D58" if m == res["best_model"]["model_name"] else ("#DB4437" if k == "Линейная" else "#4285F4")
            for m, k in zip(df_sorted["model_name"], df_sorted["kind"])
        ]
        bars = ax_cmp.barh(y_pos, df_sorted["rmse"], color=colors_bar, alpha=0.85, height=0.58)
        ax_cmp.set_yticks(y_pos)
        short_names = [
            m.replace(" (полином 2 ст.)", " (2 ст.)")
             .replace(" (полином 3 ст.)", " (3 ст.)")
             .replace(" (Поллачека–Хинчина)", " (П-Х)")
            for m in df_sorted["model_name"]
        ]
        ax_cmp.set_yticklabels(short_names, fontsize=8.8)
        ax_cmp.set_xlim(0, float(df_sorted["rmse"].max()) * 1.48)
        for bar, (_, r) in zip(bars, df_sorted.iterrows()):
            ax_cmp.text(
                bar.get_width() + 0.012,
                bar.get_y() + bar.get_height() / 2,
                f"RMSE={r['rmse']:.4f} | AICc={r['aicc']:.1f}",
                va="center",
                fontsize=8,
            )
        ax_cmp.set_title("Сравнение моделей аппроксимации по RMSE и AICc", fontsize=10.5)
        ax_cmp.set_xlabel("Среднеквадратичная ошибка (RMSE, меньше — лучше)", fontsize=9.5)

        best = res["best_model"]
        fig.suptitle(
            f"Задача 1. Линейная и нелинейная аппроксимация (лучшая: {best['model_name']}, R²={best['r2']:.5f})",
            fontsize=12.5,
            fontweight="bold",
        )
        fig.tight_layout(rect=[0, 0, 1, 0.95])
        fig.savefig(graphs_dir / "task1_approximation.png", dpi=150)
        plt.close(fig)

    @staticmethod
    def _plot_task2(
        output_dir: Path,
        graphs_dir: Path,
        res: dict[str, Any],
        target_label: str,
    ) -> None:
        df = pd.read_csv(output_dir / "task2_trajectory.csv")
        t = df["t_mid"].to_numpy(dtype=float)
        sched = res["resource_schedule"]
        tests = res["tests"]
        tail_start = float(res["tail_start"])

        fig = plt.figure(figsize=(14, 9.2), dpi=140)
        gs = fig.add_gridspec(2, 2, height_ratios=[1.05, 1.0])

        # (0, :) Полная траектория на [0; T]
        ax_full = fig.add_subplot(gs[0, :])
        ax_full.plot(t, df["no_add_mean"], color="#DB4437", linewidth=2.2,
                     label=f"Без добавления ресурсов (1 камера, ρ={tests['rho_paint_1_chamber']:.2f} > 1)")
        ax_full.fill_between(t, df["no_add_mean"] - df["no_add_hw95"], df["no_add_mean"] + df["no_add_hw95"],
                             color="#DB4437", alpha=0.14)

        ax_full.plot(t, df["ctrl_mean"], color="#0F9D58", linewidth=2.4,
                     label="С поэтапным добавлением камер (1 → 2 → 3)")
        ax_full.fill_between(t, df["ctrl_mean"] - df["ctrl_hw95"], df["ctrl_mean"] + df["ctrl_hw95"],
                             color="#0F9D58", alpha=0.18)

        ax_full.plot(t, df["ref_mean"], color="#1A73E8", linestyle="--", linewidth=1.6,
                     label=f"Стационарный эталон (сразу 3 камеры, ρ={tests['rho_paint_3_chambers']:.2f} < 1)")

        for idx, ev in enumerate(sched):
            ev_t = float(ev["time"])
            cap_after = 1 + idx + 1
            rho_after = tests["rho_paint_2_chambers"] if cap_after == 2 else tests["rho_paint_3_chambers"]
            ax_full.axvline(ev_t, color="#333333", linestyle="-.", linewidth=1.3)
            ax_full.text(
                ev_t + 85,
                float(df["no_add_mean"].max()) * (0.58 - idx * 0.16),
                f"t={ev_t:.0f}: +1 камера (→{cap_after}, ρ={rho_after:.2f})",
                fontsize=8.5,
                bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="#999999", alpha=0.92),
            )

        ax_full.set_title(
            f"Динамика отклика «{target_label}» при нестационарном старте и добавлении ресурсов (M={res['replications']})",
            fontsize=11,
        )
        ax_full.set_xlabel("Модельное время t", fontsize=9.5)
        ax_full.set_ylabel(target_label, fontsize=9.5)
        ax_full.legend(fontsize=8.5, loc="upper left")

        # (1, 0) Детальный переход к стационарности на [1000; T]
        ax_zoom = fig.add_subplot(gs[1, 0])
        mask_z = t >= 600.0
        ax_zoom.plot(t[mask_z], df.loc[mask_z, "ctrl_mean"], color="#0F9D58", linewidth=2.2,
                     label="Ансамблевое среднее (с добавлением)")
        ax_zoom.plot(t[mask_z], df.loc[mask_z, "ctrl_rep0"], color="#A5D6A7", linewidth=1.1, alpha=0.85,
                     label="Одиночный прогон #1")
        ax_zoom.plot(t[mask_z], df.loc[mask_z, "ref_mean"], color="#1A73E8", linestyle="--", linewidth=1.8,
                     label="Стационарный эталон")
        for ev in sched:
            ax_zoom.axvline(float(ev["time"]), color="#333333", linestyle="-.", linewidth=1.2)
        ax_zoom.axvline(tail_start, color="#7B1FA2", linestyle=":", linewidth=1.5,
                        label=f"Выход на стационар t ≥ {tail_start:.0f}")
        ax_zoom.set_title("Рассасывание накопленной очереди после ввода 3-й камеры", fontsize=10.5)
        ax_zoom.set_xlabel("Модельное время t", fontsize=9.5)
        ax_zoom.set_ylabel(target_label, fontsize=9.5)
        ax_zoom.legend(fontsize=8, loc="upper right")

        # (1, 1) Крупный план стационарного хвоста [tail_start; T]
        ax_tail = fig.add_subplot(gs[1, 1])
        mask_t = t >= tail_start
        ax_tail.plot(t[mask_t], df.loc[mask_t, "ctrl_mean"], color="#0F9D58", linewidth=2.0,
                     label=f"Стабилизированный хвост (ȳ={tests['ctrl_tail_stats']['mean']:.3f})")
        ax_tail.fill_between(
            t[mask_t],
            df.loc[mask_t, "ctrl_mean"] - df.loc[mask_t, "ctrl_hw95"],
            df.loc[mask_t, "ctrl_mean"] + df.loc[mask_t, "ctrl_hw95"],
            color="#0F9D58",
            alpha=0.18,
        )
        ax_tail.plot(t[mask_t], df.loc[mask_t, "ref_mean"], color="#1A73E8", linestyle="--", linewidth=1.8,
                     label=f"Стационарный эталон (ȳ={tests['ref_tail_stats']['mean']:.3f})")
        ax_tail.set_ylim(0, max(float(df.loc[mask_t, "ctrl_mean"].max()), float(df.loc[mask_t, "ref_mean"].max())) * 2.1)
        ax_tail.set_title(
            f"Стационарный участок [{tail_start:.0f}; {res['sim_time']:.0f}]:\n"
            f"тренд p={tests['ctrl_tail_slope']['p_value']:.3f}, тест Уэлча vs эталон p={tests['tail_vs_ref_welch_p']:.3f}",
            fontsize=10,
        )
        ax_tail.set_xlabel("Модельное время t", fontsize=9.5)
        ax_tail.set_ylabel(target_label, fontsize=9.5)
        ax_tail.legend(fontsize=8.2, loc="upper right")

        fig.suptitle(
            "Задача 2. Переход из нестационарного состояния в стационарное при добавлении ресурсов",
            fontsize=12.5,
            fontweight="bold",
        )
        fig.tight_layout(rect=[0, 0, 1, 0.95])
        fig.savefig(graphs_dir / "task2_nonstationary_control.png", dpi=150)
        plt.close(fig)

    @staticmethod
    def _plot_task3(
        output_dir: Path,
        graphs_dir: Path,
        res: dict[str, Any],
        target_label: str,
    ) -> None:
        df_sum = pd.read_csv(output_dir / "task3_alternatives_summary.csv")
        x = np.arange(len(df_sum))
        short_labels = df_sum["short_label"].tolist()
        colors = ["#5F6368", "#1A73E8", "#0F9D58"]

        fig, axes = plt.subplots(2, 2, figsize=(13.5, 9.2), dpi=140)

        # (0, 0) Целевой отклик: длина очереди на покраску
        ax = axes[0, 0]
        means_q = df_sum["paint_queue_length_mean"].to_numpy()
        hw_q = df_sum["paint_queue_length_hw95"].to_numpy()
        pcts_q = df_sum["paint_queue_length_pct_vs_base"].to_numpy()
        bars = ax.bar(x, means_q, yerr=hw_q, capsize=5, color=colors, alpha=0.88, width=0.52)
        ax.set_ylim(0, float(np.max(means_q + hw_q)) * 1.25)
        for bar, m, h, pct in zip(bars, means_q, hw_q, pcts_q):
            delta_txt = f" ({pct:+.1f}%)" if abs(pct) > 1e-6 else " (база)"
            ax.text(bar.get_x() + bar.get_width() / 2, m + h + 0.02, f"{m:.4f}{delta_txt}",
                    ha="center", va="bottom", fontsize=8.5, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(short_labels, fontsize=8.8)
        p_val_str = f"{res['anova_target_p']:.2e}" if res["anova_target_p"] < 1e-4 else f"{res['anova_target_p']:.4f}"
        ax.set_title(f"Целевой отклик: «{target_label}» (ANOVA p={p_val_str})", fontsize=10.5)
        ax.set_ylabel(target_label)

        # (0, 1) Время в системе по моделям
        ax = axes[0, 1]
        w = 0.24
        m_all = df_sum["mean_time_in_system_all_mean"].to_numpy()
        m_1 = df_sum["mean_time_in_system_m1_mean"].to_numpy()
        m_2 = df_sum["mean_time_in_system_m2_mean"].to_numpy()
        b1 = ax.bar(x - w, m_all, width=w, color="#4285F4", label="Все авто")
        b2 = ax.bar(x, m_1, width=w, color="#0F9D58", label="Модель 1 (VIP)")
        b3 = ax.bar(x + w, m_2, width=w, color="#F4B400", label="Модель 2")
        ax.set_ylim(0, float(np.max(m_2)) * 1.22)
        for grp in (b1, b2, b3):
            for bar in grp:
                val = bar.get_height()
                ax.text(bar.get_x() + bar.get_width() / 2, val + 0.35, f"{val:.1f}",
                        ha="center", va="bottom", fontsize=7.6)
        ax.set_xticks(x)
        ax.set_xticklabels(short_labels, fontsize=8.8)
        ax.set_title("Среднее время пребывания автомобиля в СТО", fontsize=10.5)
        ax.set_ylabel("Время в системе")
        ax.legend(fontsize=8.2, loc="upper right")

        # (1, 0) Время ожидания покраски: среднее и 95-й перцентиль
        ax = axes[1, 0]
        w = 0.32
        pw_mean = df_sum["mean_paint_wait_time_mean"].to_numpy()
        pw_p95 = df_sum["p95_paint_wait_time_mean"].to_numpy()
        b_m = ax.bar(x - w / 2, pw_mean, width=w, color="#1A73E8", label="Среднее ожидание")
        b_p = ax.bar(x + w / 2, pw_p95, width=w, color="#E67C73", label="95-й перцентиль (хвост)")
        ax.set_ylim(0, float(np.max(pw_p95)) * 1.2)
        for grp in (b_m, b_p):
            for bar in grp:
                val = bar.get_height()
                ax.text(bar.get_x() + bar.get_width() / 2, val + 0.4, f"{val:.2f}",
                        ha="center", va="bottom", fontsize=8)
        ax.set_xticks(x)
        ax.set_xticklabels(short_labels, fontsize=8.8)
        ax.set_title("Время ожидания перед покрасочной камерой (среднее vs P95)", fontsize=10.5)
        ax.set_ylabel("Время ожидания")
        ax.legend(fontsize=8.2, loc="upper right")

        # (1, 1) Частота вытеснений Модели 2 на кузовном ремонте
        ax = axes[1, 1]
        pre = df_sum["preemptions_rate_mean"].to_numpy()
        pre_hw = df_sum["preemptions_rate_hw95"].to_numpy()
        bars_p = ax.bar(x, pre, yerr=pre_hw, capsize=5, color=["#5F6368", "#1A73E8", "#0F9D58"], alpha=0.88, width=0.52)
        ax.set_ylim(0, max(1.0, float(np.max(pre + pre_hw))) * 1.25)
        for bar, val, hw in zip(bars_p, pre, pre_hw):
            ax.text(bar.get_x() + bar.get_width() / 2, val + hw + 0.28, f"{val:.2f}",
                    ha="center", va="bottom", fontsize=8.8, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(short_labels, fontsize=8.8)
        ax.set_title("Частота прерываний Модели 2 (на 1000 ед. времени)", fontsize=10.5)
        ax.set_ylabel("Вытеснений / 1000 ед. вр.")

        fig.suptitle(
            f"Задача 3. Сравнение альтернативных правил диспетчеризации (CRN, R={res['replications']})",
            fontsize=12.5,
            fontweight="bold",
        )
        fig.tight_layout(rect=[0, 0, 1, 0.95])
        fig.savefig(graphs_dir / "task3_dispatching_comparison.png", dpi=150)
        plt.close(fig)

    @staticmethod
    def _plot_task4(
        output_dir: Path,
        graphs_dir: Path,
        res: dict[str, Any],
        target_label: str,
    ) -> None:
        df_grid = pd.read_csv(output_dir / "task4_grid_summary.csv")
        fa_levels = np.array(res["factor_a"]["levels"], dtype=float)
        fb_levels = np.array(res["factor_b"]["levels"], dtype=float)
        na, nb = len(fa_levels), len(fb_levels)

        pivot_k = df_grid.pivot(index="factor_a", columns="factor_b", values="criterion_K_mean").to_numpy()
        pivot_lq = df_grid.pivot(index="factor_a", columns="factor_b", values="paint_queue_mean").to_numpy()

        X2, X1 = np.meshgrid(fb_levels, fa_levels)

        fig = plt.figure(figsize=(14.5, 10), dpi=140)
        gs = fig.add_gridspec(2, 2)

        # (0, 0) 3D поверхность комплексного критерия K
        ax3d_k = fig.add_subplot(gs[0, 0], projection="3d")
        surf_k = ax3d_k.plot_surface(X1, X2, pivot_k, cmap="YlOrRd", edgecolor="#444444", linewidth=0.4, alpha=0.92)
        ax3d_k.scatter(X1, X2, pivot_k, color="black", s=16, zorder=5)
        ax3d_k.view_init(elev=25, azim=-132)
        ax3d_k.set_title("Поверхность комплексного критерия K(X₁, X₂)", fontsize=10.5, pad=8)
        ax3d_k.set_xlabel(res["factor_a"]["short_label"], fontsize=8.8, labelpad=6)
        ax3d_k.set_ylabel(res["factor_b"]["short_label"], fontsize=8.8, labelpad=6)
        ax3d_k.set_zlabel("Критерий K", fontsize=8.8, labelpad=4)
        fig.colorbar(surf_k, ax=ax3d_k, shrink=0.58, pad=0.08)

        # (0, 1) Тепловая карта + изолинии K(X₁, X₂)
        ax_hm = fig.add_subplot(gs[0, 1])
        ax_hm.grid(False)
        im = ax_hm.imshow(pivot_k, origin="lower", cmap="YlOrRd", aspect="auto")
        for i in range(na):
            for j in range(nb):
                val = pivot_k[i, j]
                txt_col = "white" if val > pivot_k.max() * 0.58 else "black"
                ax_hm.text(j, i, f"{val:.2f}", ha="center", va="center", color=txt_col, fontsize=8.8, fontweight="bold")
        ax_hm.set_xticks(np.arange(nb))
        ax_hm.set_xticklabels([f"{v:.2f}" for v in fb_levels], fontsize=9)
        ax_hm.set_yticks(np.arange(na))
        ax_hm.set_yticklabels([f"{v:.1f}" for v in fa_levels], fontsize=9)
        ax_hm.set_xlabel(res["factor_b"]["label"], fontsize=9.5)
        ax_hm.set_ylabel(res["factor_a"]["label"], fontsize=9.5)
        ax_hm.set_title("Матрица значений комплексного критерия K (номинал = 1.00)", fontsize=10.5)
        fig.colorbar(im, ax=ax_hm, fraction=0.046, pad=0.04)

        # (1, 0) 3D поверхность целевого отклика paint_queue_length
        ax3d_lq = fig.add_subplot(gs[1, 0], projection="3d")
        surf_lq = ax3d_lq.plot_surface(X1, X2, pivot_lq, cmap="viridis", edgecolor="#333333", linewidth=0.4, alpha=0.92)
        ax3d_lq.scatter(X1, X2, pivot_lq, color="black", s=16, zorder=5)
        ax3d_lq.view_init(elev=25, azim=-132)
        ax3d_lq.set_title(f"Поверхность отклика «{target_label}»", fontsize=10.5, pad=8)
        ax3d_lq.set_xlabel(res["factor_a"]["short_label"], fontsize=8.8, labelpad=6)
        ax3d_lq.set_ylabel(res["factor_b"]["short_label"], fontsize=8.8, labelpad=6)
        ax3d_lq.set_zlabel("Очередь на покраску", fontsize=8.8, labelpad=4)
        fig.colorbar(surf_lq, ax=ax3d_lq, shrink=0.58, pad=0.08)

        # (1, 1) Вклад факторов по двухфакторной ANOVA (η²)
        ax_an = fig.add_subplot(gs[1, 1])
        anova_k = res["anova_criterion"]
        anova_lq = res["anova_paint_queue"]
        labels_src = [
            f"Фактор A:\n{res['factor_a']['short_label']}",
            f"Фактор B:\n{res['factor_b']['short_label']}",
            "Взаимодействие\nA × B",
            "Случайная\nошибка",
        ]
        eta_k = [r["eta2_pct"] for r in anova_k]
        eta_lq = [r["eta2_pct"] for r in anova_lq]
        y_p = np.arange(len(labels_src))[::-1]
        h = 0.34
        b_k = ax_an.barh(y_p + h / 2, eta_k, height=h, color="#D93025", alpha=0.88, label="Комплексный критерий K")
        b_lq = ax_an.barh(y_p - h / 2, eta_lq, height=h, color="#1A73E8", alpha=0.85, label=f"Отклик «{target_label}»")
        ax_an.set_yticks(y_p)
        ax_an.set_yticklabels(labels_src, fontsize=8.8)
        ax_an.set_xlim(0, max(max(eta_k), max(eta_lq)) * 1.28)
        for bar, val in zip(b_k, eta_k):
            ax_an.text(val + 0.6, bar.get_y() + bar.get_height() / 2, f"{val:.1f}%", va="center", fontsize=8.3, fontweight="bold")
        for bar, val in zip(b_lq, eta_lq):
            ax_an.text(val + 0.6, bar.get_y() + bar.get_height() / 2, f"{val:.1f}%", va="center", fontsize=8.3)
        ax_an.set_title(
            f"Значимость факторов (ANOVA η²): доминирует {res['factor_a']['short_label']} ({res['eta2_dominance_ratio']}×)",
            fontsize=10.2,
        )
        ax_an.set_xlabel("Доля объясненной дисперсии η², %")
        ax_an.legend(fontsize=8.2, loc="lower right")

        fig.suptitle(
            f"Задача 4. Двухфакторный эксперимент ({na}×{nb}, R={res['replications_per_cell']}) и поверхность комплексного критерия K",
            fontsize=12.5,
            fontweight="bold",
        )
        fig.tight_layout(rect=[0, 0, 1, 0.95])
        fig.savefig(graphs_dir / "task4_criterion_surface.png", dpi=150)
        plt.close(fig)

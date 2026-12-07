"""
lab3_plots.py - Построение графиков для всех 6 задач ЛР №3.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats


class Lab3Plotter:
    """Генератор диаграмм по результатам исследований ЛР №3."""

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
        Lab3Plotter._configure_style()
        graphs_dir = output_dir / "graphs"
        graphs_dir.mkdir(parents=True, exist_ok=True)

        target_col = results["meta"]["target_response"]
        target_label = results["meta"]["target_response_label"]

        Lab3Plotter._plot_task1(output_dir, graphs_dir, results["task1_normality"], target_col, target_label)
        Lab3Plotter._plot_task2(output_dir, graphs_dir, results["task2_estimates"], target_col, target_label)
        Lab3Plotter._plot_task3(output_dir, graphs_dir, results["task3_precision"], target_label)
        Lab3Plotter._plot_task4(output_dir, graphs_dir, results["task4_transient"], target_label)
        Lab3Plotter._plot_task5(output_dir, graphs_dir, results["task5_continuous"], target_col, target_label)
        Lab3Plotter._plot_task6(output_dir, graphs_dir, results["task6_sensitivity"], target_label)

        print(f"[+] Все 6 комплектов диаграмм ЛР №3 сохранены в: {graphs_dir.resolve()}")
        return graphs_dir

    @staticmethod
    def _plot_task1(
        output_dir: Path,
        graphs_dir: Path,
        res: dict[str, Any],
        target_col: str,
        target_label: str,
    ) -> None:
        df_long = pd.read_csv(output_dir / "task1_long_runs.csv")
        df_short = pd.read_csv(output_dir / "task1_short_runs.csv")
        df_bins = pd.read_csv(output_dir / "task1_chi2_bins.csv")

        vals_l = df_long[target_col].to_numpy(dtype=float)
        vals_s = df_short[target_col].to_numpy(dtype=float)
        sl = res["long_runs"]
        ss = res["short_runs"]

        fig, axes = plt.subplots(2, 2, figsize=(13, 9), dpi=140)

        # (0, 0) Короткие прогоны
        ax = axes[0, 0]
        ax.hist(vals_s, bins=15, density=True, color="#E67C73", alpha=0.72, edgecolor="white", label="Эмпирическая плотность")
        xs = np.linspace(vals_s.min(), vals_s.max(), 200)
        ax.plot(xs, stats.norm.pdf(xs, ss["mean"], ss["std"]), "k--", linewidth=1.8, label="Нормальная аппроксимация")
        verdict_s = "Нормальна" if ss["is_normal"] else "Отвергнута (асимметрия)"
        ax.set_title(
            f"Короткие прогоны (T={res['short_sim_time']:.0f}, N={ss['n']})\n"
            f"χ²={ss['chi2_stat']:.2f} vs χ²_кр={ss['chi2_crit']:.2f}, p={ss['p_value']:.4f} → {verdict_s}",
            fontsize=10,
        )
        ax.set_xlabel(target_label)
        ax.set_ylabel("Плотность вероятности")
        ax.legend(fontsize=8)

        # (0, 1) Длинные прогоны
        ax = axes[0, 1]
        ax.hist(vals_l, bins=15, density=True, color="#4285F4", alpha=0.72, edgecolor="white", label="Эмпирическая плотность")
        xl = np.linspace(vals_l.min(), vals_l.max(), 200)
        ax.plot(xl, stats.norm.pdf(xl, sl["mean"], sl["std"]), color="#0F9D58", linewidth=2.2, label=f"N({sl['mean']:.3f}, {sl['std']:.3f}²)")
        verdict_l = "Принята (нормальна)" if sl["is_normal"] else "Отвергнута"
        ax.set_title(
            f"Длинные прогоны (T={res['long_sim_time']:.0f}, N={sl['n']})\n"
            f"χ²={sl['chi2_stat']:.2f} vs χ²_кр={sl['chi2_crit']:.2f}, p={sl['p_value']:.4f} → {verdict_l}",
            fontsize=10,
        )
        ax.set_xlabel(target_label)
        ax.set_ylabel("Плотность вероятности")
        ax.legend(fontsize=8)

        # (1, 0) Наблюдаемые vs ожидаемые частоты (длинные прогоны)
        ax = axes[1, 0]
        x_idx = np.arange(len(df_bins))
        w = 0.36
        ax.bar(x_idx - w / 2, df_bins["observed"], width=w, color="#4285F4", label="Наблюдаемое O_s")
        ax.bar(x_idx + w / 2, df_bins["expected"], width=w, color="#F4B400", label="Ожидаемое E_s (Гаусс)")
        ax.axhline(5.0, color="red", linestyle=":", linewidth=1.2, label="Порог E_s = 5")
        ax.set_xticks(x_idx)
        ax.set_xticklabels([f"#{i}" for i in df_bins["bin_id"]], fontsize=8)
        ax.set_title(f"Сопоставление частот по интервалам χ² (k={sl['k_bins']}, df={sl['df']})", fontsize=10)
        ax.set_xlabel("Объединенные интервалы группировки")
        ax.set_ylabel("Частота (кол-во прогонов)")
        ax.legend(fontsize=8)

        # (1, 1) Normal Q-Q plot
        ax = axes[1, 1]
        (osm, osr), (slope, intercept, r_val) = stats.probplot(vals_l, dist="norm")
        ax.scatter(osm, osr, color="#4285F4", s=18, alpha=0.8, label="Выборочные квантили")
        ax.plot(osm, slope * osm + intercept, color="#DB4437", linewidth=1.8, label=f"Теоретическая прямая (R²={r_val**2:.4f})")
        ax.set_title("Q-Q график нормальности (длинные прогоны)", fontsize=10)
        ax.set_xlabel("Теоретические квантили N(0, 1)")
        ax.set_ylabel(f"Упорядоченные значения ({target_label})")
        ax.legend(fontsize=8)

        fig.suptitle(f"Задача 1. Проверка нормальности распределения отклика «{target_label}» (α={res['alpha']})", fontsize=13, fontweight="bold")
        fig.tight_layout(rect=[0, 0, 1, 0.96])
        fig.savefig(graphs_dir / "task1_normality.png", dpi=150)
        plt.close(fig)

    @staticmethod
    def _plot_task2(
        output_dir: Path,
        graphs_dir: Path,
        res: dict[str, Any],
        target_col: str,
        target_label: str,
    ) -> None:
        df_runs = pd.read_csv(output_dir / "task2_replications.csv")
        df_est = pd.read_csv(output_dir / "task2_estimates.csv")
        p_est = res["primary_estimate"]

        col_name = f"exact_{target_col}" if f"exact_{target_col}" in df_runs.columns else f"mean_{target_col}"
        y_vals = df_runs[col_name].to_numpy(dtype=float)
        x_vals = np.arange(1, len(y_vals) + 1)

        fig, axes = plt.subplots(1, 2, figsize=(13, 5.2), dpi=140)

        ax = axes[0]
        ax.scatter(x_vals, y_vals, s=36, color="#1A73E8", zorder=3, label="Значение в прогоне")
        ax.axhline(p_est["mean"], color="#0F9D58", linewidth=2.0, label=f"Среднее ȳ = {p_est['mean']:.4f}")
        ax.axhspan(p_est["ci_low"], p_est["ci_high"], color="#0F9D58", alpha=0.16,
                   label=f"95% ДИ: [{p_est['ci_low']:.4f}; {p_est['ci_high']:.4f}] (±{p_est['rel_error_pct']:.2f}%)")
        ax.axhline(p_est["ci_low"], color="#0F9D58", linestyle="--", linewidth=1.0)
        ax.axhline(p_est["ci_high"], color="#0F9D58", linestyle="--", linewidth=1.0)
        ax.set_xticks(x_vals)
        ax.set_title(f"Отклик «{target_label}» по 20 повторным прогонам", fontsize=11)
        ax.set_xlabel("Номер прогона")
        ax.set_ylabel(target_label)
        ax.legend(fontsize=8, loc="best")

        # Сравнительные ДИ для непрерывных откликов системы
        ax = axes[1]
        cont_subset = df_est[df_est["response"].isin([
            "mean_paint_queue_length",
            "mean_body_queue_length",
            "mean_paint_busy_places",
            "mean_body_busy_places",
        ])].copy()
        name_map = {
            "mean_paint_queue_length": "Очередь на покраску",
            "mean_body_queue_length": "Очередь на кузовной ремонт",
            "mean_paint_busy_places": "Занятость покраски",
            "mean_body_busy_places": "Занятые посты кузова",
        }
        labels = [name_map.get(r, r) for r in cont_subset["response"]]
        y_pos = np.arange(len(cont_subset))
        means = cont_subset["mean"].to_numpy()
        hw = cont_subset["half_width"].to_numpy()
        ax.errorbar(means, y_pos, xerr=hw, fmt="o", color="#D93025", ecolor="#1A73E8", elinewidth=2.2, capsize=5, markersize=6)
        for yp, m, h, rel in zip(y_pos, means, hw, cont_subset["rel_error_pct"]):
            ax.text(m + h + 0.04, yp, f"{m:.3f} ± {h:.3f} ({rel:.1f}%)", va="center", fontsize=8.5)
        ax.set_yticks(y_pos)
        ax.set_yticklabels(labels, fontsize=9)
        ax.set_xlim(left=0, right=float(np.max(means + hw)) * 1.45)
        ax.set_title("95% доверительные интервалы непрерывных откликов (n=20)", fontsize=11)
        ax.set_xlabel("Точечная оценка ± полуширина ДИ")

        fig.suptitle(f"Задача 2. Точечные и интервальные оценки (N={res['n_replications']}, α={res['alpha']})", fontsize=13, fontweight="bold")
        fig.tight_layout(rect=[0, 0, 1, 0.94])
        fig.savefig(graphs_dir / "task2_confidence_interval.png", dpi=150)
        plt.close(fig)

    @staticmethod
    def _plot_task3(
        output_dir: Path,
        graphs_dir: Path,
        res: dict[str, Any],
        target_label: str,
    ) -> None:
        df = pd.read_csv(output_dir / "task3_precision_curve.csv")
        n = df["n_runs"].to_numpy(dtype=int)
        rel = df["rel_error_pct"].to_numpy(dtype=float)
        mean = df["mean"].to_numpy(dtype=float)
        ci_low = df["ci_low"].to_numpy(dtype=float)
        ci_high = df["ci_high"].to_numpy(dtype=float)
        target_pct = res["target_rel_error_pct"]

        fig, axes = plt.subplots(1, 2, figsize=(13, 5.2), dpi=140)

        ax = axes[0]
        ax.plot(n, rel, color="#1A73E8", linewidth=2.0, label="Эмпирическая погрешность δ(n)")
        # Теоретическая огибающая ~ const / sqrt(n) по финальной оценке СКО
        final = res["final_estimate"]
        theor_rel = np.array([
            stats.t.ppf(0.975, ni - 1) * final["std"] / np.sqrt(ni) / final["mean"] * 100.0
            for ni in n
        ])
        ax.plot(n, theor_rel, color="#F4B400", linestyle="--", linewidth=1.6, label="Теоретическая кривая ~ 1/√n")
        ax.axhline(target_pct, color="#DB4437", linestyle="--", linewidth=1.5, label=f"Целевой порог {target_pct:.1f}%")

        n_emp = res["n_empirical_stable"] or res["n_empirical_first_cross"]
        n_th = res["n_theor_from_pilot20"]
        if n_emp is not None:
            idx = int(np.where(n == n_emp)[0][0])
            ax.axvline(n_emp, color="#0F9D58", linestyle=":", linewidth=1.6)
            ax.scatter([n_emp], [rel[idx]], color="#0F9D58", zorder=5, s=55,
                       label=f"Достижение ≤5%: n_эмп = {n_emp} (теор. по 20 прогонам = {n_th})")
        ax.set_title("Зависимость относительной погрешности от числа прогонов", fontsize=11)
        ax.set_xlabel("Количество повторных прогонов n")
        ax.set_ylabel("Относительная погрешность δ(n), %")
        ax.legend(fontsize=8, loc="upper right")

        ax = axes[1]
        ax.plot(n, mean, color="#1A73E8", linewidth=2.0, label="Накопленное среднее ȳ(n)")
        ax.fill_between(n, ci_low, ci_high, color="#1A73E8", alpha=0.18, label="95% доверительная полоса")
        if n_emp is not None:
            ax.axvline(n_emp, color="#0F9D58", linestyle=":", linewidth=1.5, label=f"n* = {n_emp}")
        ax.set_title(f"Стабилизация оценки и 95% ДИ отклика «{target_label}»", fontsize=11)
        ax.set_xlabel("Количество повторных прогонов n")
        ax.set_ylabel(target_label)
        ax.legend(fontsize=8, loc="best")

        fig.suptitle("Задача 3. Оценка зависимости точности имитации от количества прогонов", fontsize=13, fontweight="bold")
        fig.tight_layout(rect=[0, 0, 1, 0.94])
        fig.savefig(graphs_dir / "task3_precision_vs_runs.png", dpi=150)
        plt.close(fig)

    @staticmethod
    def _plot_task4(
        output_dir: Path,
        graphs_dir: Path,
        res: dict[str, Any],
        target_label: str,
    ) -> None:
        df_prof = pd.read_csv(output_dir / "task4_transient_profile.csv")
        df_comp = pd.read_csv(output_dir / "task4_duration_comparison.csv")
        t0 = res["warmup_used"]
        ref_mean = res["ref_stationary_mean"]

        fig = plt.figure(figsize=(13, 9), dpi=140)
        gs = fig.add_gridspec(2, 2, height_ratios=[1.0, 1.0])

        # (0, 0) Ансамблевый профиль в модельном времени
        ax1 = fig.add_subplot(gs[0, 0])
        t_mid = df_prof["t_mid"]
        ax1.plot(t_mid, df_prof["ensemble_mean"], color="#90CAF9", linewidth=1.2, label=f"Среднее по ансамблю (M={res['n_replications']})")
        ax1.plot(t_mid, df_prof["welch_smooth"], color="#1A73E8", linewidth=2.2, label="Сглаживание Уэлча")
        ax1.axhline(ref_mean, color="#0F9D58", linestyle="--", linewidth=1.6, label=f"Стационарное плато ({ref_mean:.4f})")
        ax1.axvline(t0, color="#DB4437", linestyle="-.", linewidth=1.8, label=f"Конец переходного периода $t_0$={t0:.0f}")
        ax1.axvspan(0, t0, color="#DB4437", alpha=0.08)
        ax1.set_title("Изменение отклика в модельном времени (метод Уэлча)", fontsize=10.5)
        ax1.set_xlabel("Модельное время t")
        ax1.set_ylabel(target_label)
        ax1.legend(fontsize=8, loc="best")

        # (0, 1) Накопленное среднее от 0 и от t0
        ax2 = fig.add_subplot(gs[0, 1])
        ax2.plot(t_mid, df_prof["cum_mean_from_0"], color="#E67C73", linewidth=2.0, label="Накопленное среднее с t=0 (смещенное)")
        mask_t0 = df_prof["cum_mean_from_t0"].notna()
        ax2.plot(t_mid[mask_t0], df_prof.loc[mask_t0, "cum_mean_from_t0"], color="#0F9D58", linewidth=2.2, label=f"Накопленное среднее с $t_0$={t0:.0f} (без разгона)")
        ax2.axhline(ref_mean, color="#333333", linestyle="--", linewidth=1.3, label=f"Эталон ({ref_mean:.4f})")
        ax2.axvline(t0, color="#DB4437", linestyle="-.", linewidth=1.4)
        ax2.set_title("Сходимость накопленного среднего при исключении [0; $t_0$]", fontsize=10.5)
        ax2.set_xlabel("Модельное время T")
        ax2.set_ylabel(f"Накопленное среднее ({target_label})")
        ax2.legend(fontsize=8, loc="lower right")

        # (1, :) Относительное смещение vs длительность прогона T
        ax3 = fig.add_subplot(gs[1, :])
        durations = df_comp["duration_T"].to_numpy(dtype=float)
        bias_no = np.abs(df_comp["no_trunc_bias_pct"].to_numpy(dtype=float))
        bias_tr = np.abs(df_comp["trunc_bias_pct"].to_numpy(dtype=float))
        x_i = np.arange(len(durations))
        w = 0.35
        ax3.bar(x_i - w / 2, bias_no, width=w, color="#DB4437", alpha=0.85, label="Без исключения переходного периода [0; T]")
        ax3.bar(x_i + w / 2, bias_tr, width=w, color="#0F9D58", alpha=0.85, label=f"С исключением переходного периода [$t_0$={t0:.0f}; T]")
        ax3.axhline(res["bias_tol_pct"], color="#1A73E8", linestyle="--", linewidth=1.6, label=f"Допустимый порог смещения ({res['bias_tol_pct']:.1f}%)")
        for xi, b0, b1 in zip(x_i, bias_no, bias_tr):
            ax3.text(xi - w / 2, b0 + 0.3, f"{b0:.1f}%", ha="center", va="bottom", fontsize=8)
            ax3.text(xi + w / 2, b1 + 0.3, f"{b1:.1f}%", ha="center", va="bottom", fontsize=8)
        ax3.set_xticks(x_i)
        ax3.set_xticklabels([f"T={int(d)}" for d in durations], fontsize=9)
        factor_txt = f" (ускорение в {res['run_time_reduction_factor']:.1f}×)" if res.get("run_time_reduction_factor") else ""
        ax3.set_title(f"Проверка гипотезы об уменьшении времени прогона: модуль смещения |Bias|{factor_txt}", fontsize=11)
        ax3.set_xlabel("Общая длительность прогона T")
        ax3.set_ylabel("Модуль относительного смещения, %")
        ax3.legend(fontsize=9, loc="upper right")

        fig.suptitle(f"Задача 4. Анализ переходного периода отклика «{target_label}»", fontsize=13, fontweight="bold")
        fig.tight_layout(rect=[0, 0, 1, 0.96])
        fig.savefig(graphs_dir / "task4_transient_analysis.png", dpi=150)
        plt.close(fig)

    @staticmethod
    def _plot_task5(
        output_dir: Path,
        graphs_dir: Path,
        res: dict[str, Any],
        target_col: str,
        target_label: str,
    ) -> None:
        df_batches = pd.read_csv(output_dir / "task5_continuous_batches.csv")
        df_acf = pd.read_csv(output_dir / "task5_acf_by_batch_len.csv")
        df_t2 = pd.read_csv(output_dir / "task2_replications.csv")

        fig = plt.figure(figsize=(13, 9), dpi=140)
        gs = fig.add_gridspec(2, 2)

        # (0, 0) Батч-средние непрерывного прогона
        ax1 = fig.add_subplot(gs[0, 0])
        b_id = df_batches["batch_id"]
        b_vals = df_batches[target_col]
        cs = res["continuous_stats"]
        ax1.scatter(b_id, b_vals, marker="s", s=34, color="#0F9D58", zorder=3, label="Батчи непрерывного прогона")
        ax1.axhline(cs["mean"], color="#0F9D58", linestyle="--", linewidth=1.8, label=f"Среднее ȳ={cs['mean']:.4f}")
        ax1.axhspan(cs["ci_low"], cs["ci_high"], color="#0F9D58", alpha=0.14, label=f"95% ДИ [{cs['ci_low']:.4f}; {cs['ci_high']:.4f}]")
        ax1.set_xticks(b_id)
        ax1.set_title(f"Непрерывный прогон: K={res['n_batches']} интервалов по B={res['batch_len']:.0f}", fontsize=10.5)
        ax1.set_xlabel("Номер батча")
        ax1.set_ylabel(target_label)
        ax1.legend(fontsize=8)

        # (0, 1) Автокорреляция r1 vs длина батча B
        ax2 = fig.add_subplot(gs[0, 1])
        x_b = np.arange(len(df_acf))
        ax2.plot(x_b, df_acf["lag1_acf"], marker="o", color="#1A73E8", linewidth=2.0, label="Автокорреляция лага 1 (r₁)")
        ax2.fill_between(x_b, -df_acf["crit_bound"], df_acf["crit_bound"], color="#F4B400", alpha=0.25, label="Доверительная полоса ±1.96/√K (белый шум)")
        ax2.axhline(0.0, color="#666666", linewidth=0.9)
        ax2.set_xticks(x_b)
        ax2.set_xticklabels([f"{int(b)}" for b in df_acf["batch_len"]], fontsize=8.5, rotation=20)
        ax2.set_title("Затухание автокорреляции r₁ при увеличении длины батча B", fontsize=10.5)
        ax2.set_xlabel("Длина батча B")
        ax2.set_ylabel("Коэффициент автокорреляции r₁")
        ax2.legend(fontsize=8)

        # (1, :) Сравнение распределений и ДИ: повторные vs непрерывный
        ax3 = fig.add_subplot(gs[1, :])
        col_t2 = f"exact_{target_col}" if f"exact_{target_col}" in df_t2.columns else f"mean_{target_col}"
        rep_vals = df_t2[col_t2].to_numpy(dtype=float)
        rs = res["repeated_stats"]

        bp = ax3.boxplot([rep_vals, b_vals.to_numpy(dtype=float)], vert=False, patch_artist=True, widths=0.42,
                         tick_labels=["Повторные прогоны (N=20)", "Непрерывный прогон (K=20 батчей)"])
        bp["boxes"][0].set_facecolor("#BBDEFB")
        bp["boxes"][1].set_facecolor("#C8E6C9")

        # Наносим среднее и 95% ДИ поверх boxplot
        ax3.errorbar([rs["mean"], cs["mean"]], [1.3, 2.3], xerr=[rs["half_width"], cs["half_width"]],
                     fmt="D", color="#D93025", ecolor="#D93025", elinewidth=2.2, capsize=5, label="Среднее и 95% ДИ")
        ax3.set_title(
            f"Сопоставление методов: t-тест средних p={res['welch_ttest_p']:.4f}, "
            f"F-тест дисперсий p={res['fisher_F_p']:.4f}, r₁={res['lag1_acf_main']:.3f} → "
            f"{'Гипотеза подтверждена' if res['hypothesis_confirmed'] else 'Гипотеза требует длиннее батч'}",
            fontsize=10.5,
        )
        ax3.set_xlabel(target_label)
        ax3.set_ylim(0.5, 2.7)
        ax3.legend(fontsize=9, loc="upper right")

        fig.suptitle(f"Задача 5. Проверка гипотезы о постановке опыта с непрерывным прогоном", fontsize=13, fontweight="bold")
        fig.tight_layout(rect=[0, 0, 1, 0.96])
        fig.savefig(graphs_dir / "task5_continuous_run.png", dpi=150)
        plt.close(fig)

    @staticmethod
    def _plot_task6(
        output_dir: Path,
        graphs_dir: Path,
        res: dict[str, Any],
        target_label: str,
    ) -> None:
        df_sum = pd.read_csv(output_dir / "task6_sensitivity_summary.csv")

        fig, ax = plt.subplots(figsize=(10.5, 5.4), dpi=140)

        df_sorted = df_sum.sort_values("abs_elasticity", ascending=True).reset_index(drop=True)
        y_pos = np.arange(len(df_sorted))
        bars = ax.barh(y_pos, df_sorted["abs_elasticity"], color="#1A73E8", alpha=0.85, height=0.58)
        ax.set_yticks(y_pos)
        ax.set_yticklabels(df_sorted["param_label"], fontsize=9.5)
        max_e = float(df_sorted["abs_elasticity"].max())
        ax.set_xlim(0, max_e * 1.48)
        for bar, (_, r) in zip(bars, df_sorted.iterrows()):
            tol_str = f"дост. δX ≤ ±{r['sufficient_tol_lin_pct']:.2f}%" if pd.notna(r["sufficient_tol_lin_pct"]) else ""
            ax.text(bar.get_width() + 0.08, bar.get_y() + bar.get_height() / 2,
                    f"|S|={r['abs_elasticity']:.2f} ({tol_str})", va="center", fontsize=8.8)
        ax.set_title(f"Модуль эластичности $|S_X|$ и достаточная точность («{target_label}»)", fontsize=10.5)
        ax.set_xlabel("Модуль коэффициента чувствительности (эластичности) $|S_X|$")

        fig.suptitle("Задача 6. Анализ чувствительности и достаточной точности задания переменных", fontsize=12.5, fontweight="bold")
        fig.tight_layout(rect=[0.01, 0, 0.99, 0.93])
        fig.savefig(graphs_dir / "task6_sensitivity.png", dpi=150)
        plt.close(fig)

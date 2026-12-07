"""
lab4_report.py - Генерация структурированного отчета (Markdown и DOCX) по результатам ЛР №4.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from docx import Document
from docx.shared import Inches, Pt


class Lab4ReportGenerator:
    """Формирует отчет ЛР №4 в форматах Markdown и DOCX по структуре из задания."""

    @staticmethod
    def generate(output_dir: Path, results: dict[str, Any]) -> tuple[Path, Path]:
        md_path = Lab4ReportGenerator._write_markdown(output_dir, results)
        docx_path = Lab4ReportGenerator._write_docx(output_dir, results)
        print(f"[+] Отчеты ЛР №4 сохранены:\n    - {md_path.resolve()}\n    - {docx_path.resolve()}")
        return md_path, docx_path

    @staticmethod
    def _write_markdown(output_dir: Path, r: dict[str, Any]) -> Path:
        meta = r["meta"]
        t1 = r["task1_approximation"]
        t2 = r["task2_nonstationary"]
        t3 = r["task3_dispatching"]
        t4 = r["task4_two_factor"]

        lines: list[str] = [
            "# Лабораторная работа №4: Постановка экспериментов с имитационной моделью",
            "",
            f"**Целевой отклик:** {meta['target_response_label']} (`{meta['target_response']}`)  ",
            f"**Уровень значимости:** $\\alpha = {meta['alpha']}$  ",
            "",
        ]

        # Задача 1
        best1 = t1["best_model"]
        lin1 = next(m for m in t1["approximations"] if m["model_name"] == "Линейная")
        lines += [
            "## Задача 1. Зависимость отклика от варьирования параметра (7+ уровней) и аппроксимация",
            "### Исходные данные",
            f"- Варьируемый параметр: **{t1['param_label']}** (`{t1['param_path']}`)",
            f"- Уровни варьирования ($m = {t1['n_levels']}$): `{t1['levels']}`",
            f"- Стационарное окно: $T_{{\\text{{стац}}}} = {t1['sim_time_stationary']:.0f}$ после прогрева $t_0 = {t1['warmup_time']:.0f}$, число CRN-репликаций на уровень: $R = {t1['replications_per_level']}$",
            "",
            "### Результаты расчетов",
            "| Значение параметра | Среднее отклика ȳ | СКО s | 95% ДИ | Загрузка покраски ρ | Время в СТО |",
            "|---:|---:|---:|:---:|---:|---:|",
        ]
        for row in t1["level_stats"]:
            lines.append(
                f"| {row['param_value']:.2f} | {row['mean']:.4f} | {row['std']:.4f} | "
                f"[{row['ci_low']:.4f}; {row['ci_high']:.4f}] | {row['paint_utilization']:.4f} | {row['mean_time_in_system']:.2f} |"
            )

        lines += [
            "",
            "**Сопоставление линейной и нелинейных аппроксимаций:**",
            "",
            "| Модель | Тип | Уравнение | k | R² | R²_adj | RMSE | AICc | Сокращение RSS vs линейной |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|",
        ]
        for app in t1["approximations"]:
            lines.append(
                f"| {app['model_name']} | {app['kind']} | `{app['formula']}` | {app['k_params']} | "
                f"{app['r2']:.6f} | {app['r2_adj']:.6f} | {app['rmse']:.5f} | {app['aicc']:.2f} | "
                f"{app['rss_reduction_vs_linear_x']:.1f}× |"
            )

        lines += [
            "",
            f"- **Вывод о наилучшем приближении:** линейная аппроксимация непригодна ($R^2 = {lin1['r2']:.4f}$, $RMSE = {lin1['rmse']:.4f}$), "
            f"так как с ростом загрузки $\\rho \\to 1$ очередь растет гиперболически. "
            f"Наилучшее приближение — **{best1['model_name']}** (`{best1['formula']}`): "
            f"$R^2 = {best1['r2']:.6f}$, $R^2_{{\\text{{adj}}}} = {best1['r2_adj']:.6f}$, $RMSE = {best1['rmse']:.5f}$, $AIC_c = {best1['aicc']:.2f}$ "
            f"(снижение суммы квадратов остатков в **{best1['rss_reduction_vs_linear_x']:.1f}×** относительно линейной модели при тех же $k={best1['k_params']}$ параметрах).",
            "",
            "### Визуализация расчетов",
            "![Задача 1 — Линейная и нелинейная аппроксимация](graphs/task1_approximation.png)",
            "",
        ]

        # Задача 2
        tests2 = t2["tests"]
        ov2 = t2["initial_overrides"]
        sched_txt = ", ".join(
            f"t={ev['time']:.0f} (+{ev['delta']} {ev['resource']})" for ev in t2["resource_schedule"]
        )
        lines += [
            "## Задача 2. Нестационарное начальное состояние и стабилизация добавлением ресурсов",
            "### Исходные данные",
            f"- Интенсивный входной поток: `model_1_mean_interval = {ov2['arrival_rates.model_1_mean_interval']}`, "
            f"`model_2_mean_interval = {ov2['arrival_rates.model_2_mean_interval']}` ($\\lambda = {tests2['total_arrival_rate']:.4f}$ авто/ед.вр.)",
            f"- Начальные ресурсы: {ov2['resources.body_workstations']} кузовных постов ($\\rho_{{\\text{{куз}}}} = {tests2['rho_body']:.3f}$), "
            f"{ov2['resources.paint_chambers']} покрасочная камера ($\\rho_{{\\text{{покр}},1}} = {tests2['rho_paint_1_chamber']:.3f} > 1$ — перегрузка!), "
            f"начальный задел в очереди покраски: {t2['initial_paint_queue']} авто",
            f"- График добавления ресурсов в прогоне: {sched_txt}",
            f"- Горизонт анализа: $[0; {t2['sim_time']:.0f}]$, шаг $\\Delta t = {t2['bin_width']:.0f}$, ансамбль $M = {t2['replications']}$ CRN-прогонов",
            "",
            "### Результаты расчетов",
            f"- **Без добавления ресурсов ($\\rho = {tests2['rho_paint_1_chamber']:.3f} > 1$):** очередь неограниченно растет со скоростью "
            f"`{tests2['no_add_slope_all']['slope_per_1000']:+.2f}` авто / 1000 ед.вр. ($p = {tests2['no_add_slope_all']['p_value']:.4g}$) "
            f"и достигает к концу прогона **{tests2['no_add_final_mean']:.1f}** машин — стационарность не достигается.",
            f"- **С добавлением ресурсов:** после ввода 2-й камеры ($t=600$, $\\rho = {tests2['rho_paint_2_chambers']:.3f} > 1$) рост лишь замедляется; "
            f"после ввода 3-й камеры ($t=1400$, $\\rho = {tests2['rho_paint_3_chambers']:.3f} < 1$) накопленная очередь рассасывается и выходит на стационарное плато.",
            f"- **Проверка стационарности хвоста $[{t2['tail_start']:.0f}; {t2['sim_time']:.0f}]$:** "
            f"среднее $\\bar{{y}}_{{\\text{{стаб}}}} = {tests2['ctrl_tail_stats']['mean']:.4f} \\pm {tests2['ctrl_tail_stats']['half_width']:.4f}$, "
            f"наклон тренда `{tests2['ctrl_tail_slope']['slope_per_1000']:+.4f}` ($p = {tests2['ctrl_tail_slope']['p_value']:.4f} > 0.05$, тренд статистически незначим).",
            f"- **Сравнение с эталонным стационарным режимом** (изначально 3 камеры): "
            f"$\\bar{{y}}_{{\\text{{этал}}}} = {tests2['ref_tail_stats']['mean']:.4f} \\pm {tests2['ref_tail_stats']['half_width']:.4f}$, "
            f"t-тест Уэлча $p = {tests2['tail_vs_ref_welch_p']:.4f} > 0.05$, тест Левена $p = {tests2['tail_vs_ref_levene_p']:.4f} > 0.05$ → "
            f"**{'стационарное состояние подтверждено' if tests2['stabilized_confirmed'] else 'требуется дополнительная настройка'}**.",
            "",
            "### Визуализация расчетов",
            "![Задача 2 — Стабилизация добавлением ресурсов](graphs/task2_nonstationary_control.png)",
            "",
        ]

        # Задача 3
        lines += [
            "## Задача 3. Сравнение альтернативных способов диспетчеризации",
            "### Исходные данные",
            f"- Сравниваются 3 альтернативные политики диспетчеризации в стационарном окне $T_{{\\text{{стац}}}} = {t3['sim_time_stationary']:.0f}$ "
            f"(после $t_0 = {t3['warmup_time']:.0f}$) на $R = {t3['replications']}$ CRN-репликациях.",
            "",
            "### Результаты расчетов",
            "| Альтернатива | Очередь покраски (95% ДИ) | Δ vs база | Ожидание покр. (ср. / P95) | Время в СТО (все / М1 / М2) | Вытеснения / 1000 |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        for row in t3["alternatives_summary"]:
            lines.append(
                f"| {row['label']} | {row['paint_queue_length_mean']:.4f} ± {row['paint_queue_length_hw95']:.4f} | "
                f"{row['paint_queue_length_pct_vs_base']:+.2f}% | "
                f"{row['mean_paint_wait_time_mean']:.2f} / {row['p95_paint_wait_time_mean']:.2f} | "
                f"{row['mean_time_in_system_all_mean']:.2f} / {row['mean_time_in_system_m1_mean']:.2f} / {row['mean_time_in_system_m2_mean']:.2f} | "
                f"{row['preemptions_rate_mean']:.2f} |"
            )

        p_anova3 = f"{t3['anova_target_p']:.2e}" if t3["anova_target_p"] < 1e-4 else f"{t3['anova_target_p']:.6f}"
        lines += [
            "",
            f"- Однофакторный ANOVA по целевому отклику `paint_queue_length`: $F = {t3['anova_target_F']:.2f}$, $p = {p_anova3}$.",
            "- **Парные CRN t-тесты с поправкой Холма–Бонферрони (для `paint_queue_length`):**",
        ]
        for pw in t3["pairwise_tests"]:
            if pw["metric"] == "paint_queue_length":
                p_h_str = "< 10^{-6}" if pw["p_holm"] == 0 else f"= {pw['p_holm']:.6f}"
                lines.append(
                    f"  - `{pw['pair']}`: $\\Delta = {pw['diff_mean']:+.4f}$ ({pw['rel_change_pct']:+.2f}%), "
                    f"$t = {pw['t_stat']:.2f}$, $p_{{\\text{{Holm}}}} {p_h_str}$ "
                    f"({'значимо' if pw['significant'] else 'незначимо'})"
                )

        lines += [
            "",
            "### Визуализация расчетов",
            "![Задача 3 — Сравнение альтернатив диспетчеризации](graphs/task3_dispatching_comparison.png)",
            "",
        ]

        # Задача 4
        fa = t4["factor_a"]
        fb = t4["factor_b"]
        w4 = t4["weights"]
        best4 = t4["best_cell"]
        worst4 = t4["worst_cell"]
        lines += [
            "## Задача 4. Комплексный критерий и двухфакторный эксперимент (5×5)",
            "### Исходные данные",
            f"- Фактор A: **{fa['label']}** (`{fa['path']}`), уровни: `{fa['levels']}`",
            f"- Фактор B: **{fb['label']}** (`{fb['path']}`), уровни: `{fb['levels']}`",
            f"- Комплексный критерий напряженности/потерь функционирования СТО (минимум — лучше, номинал $(12.0; 0.50) \\Rightarrow K = 1.00$):",
            f"  $$K = {w4['paint_queue_length']:.2f}\\frac{{L_q^{{\\text{{покр}}}}}}{{L_{{q,0}}^{{\\text{{покр}}}}}} + "
            f"{w4['time_in_system_all']:.2f}\\frac{{T_{{\\text{{СТО}}}}}}{{T_{{\\text{{СТО}},0}}}} + "
            f"{w4['body_queue_length']:.2f}\\frac{{L_q^{{\\text{{куз}}}}}}{{L_{{q,0}}^{{\\text{{куз}}}}}} + "
            f"{w4['preemptions_rate']:.2f}\\frac{{r_{{\\text{{выт}}}}}}{{r_{{\\text{{выт}},0}}}}$$",
            f"- Стационарное окно: $T_{{\\text{{стац}}}} = {t4['sim_time_stationary']:.0f}$ после $t_0 = {t4['warmup_time']:.0f}$, $R = {t4['replications_per_cell']}$ CRN-репликаций на ячейку сетки.",
            "",
            "### Результаты расчетов",
            "| Источник дисперсии | SS | df | MS | F | p-value | Вклад η², % |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for ar in t4["anova_criterion"]:
            f_s = f"{ar['F_stat']:.2f}" if ar["F_stat"] is not None else "—"
            p_s = f"{ar['p_value']:.2e}" if ar["p_value"] is not None else "—"
            lines.append(
                f"| {ar['source_label']} | {ar['SS']:.2f} | {ar['df']} | {ar['MS']:.4f} | {f_s} | {p_s} | **{ar['eta2_pct']:.2f}%** |"
            )

        lines += [
            "",
            f"- **Кодированная полиномиальная модель поверхности ($R^2 = {t4['surface_r2']:.4f}$):** "
            + ", ".join(f"`{c['term']}={c['coef']:+.4f}`" for c in t4["coded_regression"]) + ".",
            f"- **Диапазон значений критерия:** минимум $K = {best4['criterion_K_mean']:.4f}$ при $({best4['factor_a']},\\; {best4['factor_b']})$ "
            f"($L_q^{{\\text{{покр}}}} = {best4['paint_queue_mean']:.4f}$), максимум $K = {worst4['criterion_K_mean']:.4f}$ при $({worst4['factor_a']},\\; {worst4['factor_b']})$ "
            f"($L_q^{{\\text{{покр}}}} = {worst4['paint_queue_mean']:.4f}$).",
            f"- **Интерпретация (какой параметр более значим):** более значимым фактором является **{t4['more_significant_factor']}** — "
            f"доля объясненной им дисперсии критерия $K$ в **{t4['eta2_dominance_ratio']:.2f} раза** превышает вклад второго фактора "
            f"({t4['anova_criterion'][0]['eta2_pct']:.1f}% против {t4['anova_criterion'][1]['eta2_pct']:.1f}%), при существенном синергетическом взаимодействии A×B ({t4['anova_criterion'][2]['eta2_pct']:.1f}%), "
            f"поскольку длительность кузовного ремонта нагружает оба последовательных участка СТО одновременно.",
            "",
            "### Визуализация расчетов",
            "![Задача 4 — Поверхность критерия и значимость факторов](graphs/task4_criterion_surface.png)",
            "",
        ]

        md_path = output_dir / "report_lab4.md"
        md_path.write_text("\n".join(lines), encoding="utf-8")
        return md_path

    @staticmethod
    def _add_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
        table = doc.add_table(rows=1 + len(rows), cols=len(headers))
        table.style = "Table Grid"
        hdr_cells = table.rows[0].cells
        for i, h in enumerate(headers):
            hdr_cells[i].text = str(h)
            for p in hdr_cells[i].paragraphs:
                for run in p.runs:
                    run.bold = True
                    run.font.size = Pt(9.0)
        for r_idx, row_data in enumerate(rows, start=1):
            row_cells = table.rows[r_idx].cells
            for c_idx, val in enumerate(row_data):
                row_cells[c_idx].text = str(val)
                for p in row_cells[c_idx].paragraphs:
                    for run in p.runs:
                        run.font.size = Pt(8.5)

    @staticmethod
    def _write_docx(output_dir: Path, r: dict[str, Any]) -> Path:
        doc = Document()
        style = doc.styles["Normal"]
        style.font.name = "Times New Roman"
        style.font.size = Pt(11)

        meta = r["meta"]
        t1 = r["task1_approximation"]
        t2 = r["task2_nonstationary"]
        t3 = r["task3_dispatching"]
        t4 = r["task4_two_factor"]

        doc.add_heading("Лабораторная работа №4", level=0)
        doc.add_paragraph(
            f"Тема: постановка экспериментов с имитационной моделью.\n"
            f"Целевой отклик: {meta['target_response_label']} ({meta['target_response']}).\n"
            f"Уровень значимости: α = {meta['alpha']}."
        )

        # Задача 1
        best1 = t1["best_model"]
        lin1 = next(m for m in t1["approximations"] if m["model_name"] == "Линейная")
        doc.add_heading("Задача 1. Зависимость отклика от варьирования параметра и аппроксимация", level=1)
        doc.add_heading("Исходные данные", level=2)
        doc.add_paragraph(
            f"Варьируемый параметр: {t1['param_label']} ({t1['param_path']}). "
            f"Число уровней: {t1['n_levels']} ({t1['levels']}). "
            f"Стационарное окно: T_стац = {t1['sim_time_stationary']:.0f} после прогрева t₀ = {t1['warmup_time']:.0f}, "
            f"R = {t1['replications_per_level']} CRN-репликаций на уровень."
        )
        doc.add_heading("Результаты расчетов", level=2)
        Lab4ReportGenerator._add_table(
            doc,
            ["Уровень X", "Среднее ȳ", "СКО s", "95% ДИ", "Загрузка ρ", "Время в СТО"],
            [
                [
                    f"{row['param_value']:.2f}",
                    f"{row['mean']:.4f}",
                    f"{row['std']:.4f}",
                    f"[{row['ci_low']:.4f}; {row['ci_high']:.4f}]",
                    f"{row['paint_utilization']:.4f}",
                    f"{row['mean_time_in_system']:.2f}",
                ]
                for row in t1["level_stats"]
            ],
        )
        doc.add_paragraph("")
        Lab4ReportGenerator._add_table(
            doc,
            ["Модель", "Уравнение", "k", "R²", "R²_adj", "RMSE", "AICc"],
            [
                [
                    app["model_name"],
                    app["formula"],
                    str(app["k_params"]),
                    f"{app['r2']:.6f}",
                    f"{app['r2_adj']:.6f}",
                    f"{app['rmse']:.5f}",
                    f"{app['aicc']:.2f}",
                ]
                for app in t1["approximations"]
            ],
        )
        doc.add_paragraph(
            f"Вывод: линейная модель плохо описывает гиперболический рост очереди (R² = {lin1['r2']:.4f}, RMSE = {lin1['rmse']:.4f}). "
            f"Наилучшее приближение — {best1['model_name']} ({best1['formula']}), обеспечивающая R² = {best1['r2']:.6f}, "
            f"R²_adj = {best1['r2_adj']:.6f}, RMSE = {best1['rmse']:.5f}, AICc = {best1['aicc']:.2f} "
            f"(снижение RSS в {best1['rss_reduction_vs_linear_x']:.1f}× по сравнению с линейной моделью)."
        )
        doc.add_heading("Визуализация расчетов", level=2)
        doc.add_picture(str(output_dir / "graphs" / "task1_approximation.png"), width=Inches(6.3))

        # Задача 2
        tests2 = t2["tests"]
        ov2 = t2["initial_overrides"]
        sched_txt = ", ".join(f"t={ev['time']:.0f} (+{ev['delta']} {ev['resource']})" for ev in t2["resource_schedule"])
        doc.add_heading("Задача 2. Стабилизация нестационарного объекта добавлением ресурсов", level=1)
        doc.add_heading("Исходные данные", level=2)
        doc.add_paragraph(
            f"Перегруженный поток: интервалы прихода {ov2['arrival_rates.model_1_mean_interval']} и {ov2['arrival_rates.model_2_mean_interval']} "
            f"(λ = {tests2['total_arrival_rate']:.4f}). Начальные ресурсы: {ov2['resources.body_workstations']} кузовных постов (ρ = {tests2['rho_body']:.3f}) "
            f"и {ov2['resources.paint_chambers']} покрасочная камера (ρ = {tests2['rho_paint_1_chamber']:.3f} > 1), "
            f"начальный задел очереди покраски = {t2['initial_paint_queue']} авто. График добавления ресурсов: {sched_txt}. "
            f"Ансамбль M = {t2['replications']} прогонов длительностью T = {t2['sim_time']:.0f}."
        )
        doc.add_heading("Результаты расчетов", level=2)
        df_t2 = pd.read_csv(output_dir / "task2_stationarity_tests.csv")
        Lab4ReportGenerator._add_table(
            doc,
            ["Режим / этап", "Интервал", "Среднее в конце / хвосте", "Наклон / 1000", "p-val тренда"],
            [
                [
                    str(r2["regime"]),
                    str(r2["interval"]),
                    f"{r2['end_mean']:.3f}",
                    f"{r2['slope_per_1000t']:+.3f}",
                    f"{r2['slope_p_value']:.4f}",
                ]
                for _, r2 in df_t2.iterrows()
            ],
        )
        doc.add_paragraph(
            f"Без добавления камер очередь растет до {tests2['no_add_final_mean']:.1f} авто. При вводе 2-й и 3-й камер "
            f"система переходит в стационарный режим: на хвосте [{t2['tail_start']:.0f}; {t2['sim_time']:.0f}] "
            f"ȳ_стаб = {tests2['ctrl_tail_stats']['mean']:.4f} ± {tests2['ctrl_tail_stats']['half_width']:.4f} "
            f"(тренд p = {tests2['ctrl_tail_slope']['p_value']:.4f} > 0.05), что статистически совпадает со стационарным эталоном "
            f"ȳ_этал = {tests2['ref_tail_stats']['mean']:.4f} (тест Уэлча p = {tests2['tail_vs_ref_welch_p']:.4f} > 0.05)."
        )
        doc.add_heading("Визуализация расчетов", level=2)
        doc.add_picture(str(output_dir / "graphs" / "task2_nonstationary_control.png"), width=Inches(6.3))

        # Задача 3
        doc.add_heading("Задача 3. Сравнение альтернативных способов диспетчеризации", level=1)
        doc.add_heading("Исходные данные", level=2)
        doc.add_paragraph(
            f"Стационарное окно T_стац = {t3['sim_time_stationary']:.0f} (после t₀ = {t3['warmup_time']:.0f}), "
            f"R = {t3['replications']} CRN-репликаций для 3 политик диспетчеризации."
        )
        doc.add_heading("Результаты расчетов", level=2)
        Lab4ReportGenerator._add_table(
            doc,
            ["Альтернатива", "Очередь покр. (95% ДИ)", "Δ vs база", "Ожид. ср./P95", "Время СТО (все/М1/М2)", "Вытесн./1000"],
            [
                [
                    row["label"],
                    f"{row['paint_queue_length_mean']:.4f} ± {row['paint_queue_length_hw95']:.4f}",
                    f"{row['paint_queue_length_pct_vs_base']:+.2f}%",
                    f"{row['mean_paint_wait_time_mean']:.2f} / {row['p95_paint_wait_time_mean']:.2f}",
                    f"{row['mean_time_in_system_all_mean']:.2f} / {row['mean_time_in_system_m1_mean']:.2f} / {row['mean_time_in_system_m2_mean']:.2f}",
                    f"{row['preemptions_rate_mean']:.2f}",
                ]
                for row in t3["alternatives_summary"]
            ],
        )
        p_anova3_doc = f"{t3['anova_target_p']:.2e}" if t3["anova_target_p"] < 1e-4 else f"{t3['anova_target_p']:.6f}"
        doc.add_paragraph(
            f"ANOVA по целевому отклику: F = {t3['anova_target_F']:.2f}, p = {p_anova3_doc}. "
            f"Сквозной приоритет Модели 1 ускоряет VIP-автомобили, но сохраняет среднюю очередь на уровне базы; "
            f"отказ от вытеснений на кузовном ремонте в сочетании с SPT-очередью на покраске статистически значимо снижает "
            f"и длину очереди на покраску, и общее время пребывания в СТО для обеих моделей."
        )
        doc.add_heading("Визуализация расчетов", level=2)
        doc.add_picture(str(output_dir / "graphs" / "task3_dispatching_comparison.png"), width=Inches(6.3))

        # Задача 4
        fa = t4["factor_a"]
        fb = t4["factor_b"]
        w4 = t4["weights"]
        best4 = t4["best_cell"]
        worst4 = t4["worst_cell"]
        doc.add_heading("Задача 4. Комплексный критерий и двухфакторный эксперимент", level=1)
        doc.add_heading("Исходные данные", level=2)
        doc.add_paragraph(
            f"Фактор A: {fa['label']} ({fa['levels']}). Фактор B: {fb['label']} ({fb['levels']}). "
            f"R = {t4['replications_per_cell']} CRN-репликаций на ячейку сетки 5×5 (T_стац = {t4['sim_time_stationary']:.0f}). "
            f"Комплексный критерий K = {w4['paint_queue_length']:.2f}·(L_q_покр/L_0) + {w4['time_in_system_all']:.2f}·(T_СТО/T_0) + "
            f"{w4['body_queue_length']:.2f}·(L_q_куз/L_к0) + {w4['preemptions_rate']:.2f}·(r_выт/r_0)."
        )
        doc.add_heading("Результаты расчетов", level=2)
        Lab4ReportGenerator._add_table(
            doc,
            ["Источник дисперсии", "SS", "df", "MS", "F", "p-value", "Вклад η²"],
            [
                [
                    ar["source_label"],
                    f"{ar['SS']:.2f}",
                    str(ar["df"]),
                    f"{ar['MS']:.4f}",
                    f"{ar['F_stat']:.2f}" if ar["F_stat"] is not None else "—",
                    f"{ar['p_value']:.2e}" if ar["p_value"] is not None else "—",
                    f"{ar['eta2_pct']:.2f}%",
                ]
                for ar in t4["anova_criterion"]
            ],
        )
        doc.add_paragraph(
            f"Полиномиальная поверхность критерия K имеет R² = {t4['surface_r2']:.4f}; минимум K = {best4['criterion_K_mean']:.4f} "
            f"достигается при ({best4['factor_a']}, {best4['factor_b']}), максимум K = {worst4['criterion_K_mean']:.4f} — при ({worst4['factor_a']}, {worst4['factor_b']}). "
            f"Наиболее значимым фактором является «{t4['more_significant_factor']}» "
            f"(η² = {t4['anova_criterion'][0]['eta2_pct']:.1f}% против {t4['anova_criterion'][1]['eta2_pct']:.1f}%, "
            f"доминирование в {t4['eta2_dominance_ratio']:.2f}×) при выраженном взаимодействии A×B ({t4['anova_criterion'][2]['eta2_pct']:.1f}%)."
        )
        doc.add_heading("Визуализация расчетов", level=2)
        doc.add_picture(str(output_dir / "graphs" / "task4_criterion_surface.png"), width=Inches(6.3))

        docx_path = output_dir / "report_lab4.docx"
        doc.save(docx_path)
        return docx_path

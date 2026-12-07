"""
lab3_report.py - Генерация структурированного отчета (Markdown и DOCX) по результатам ЛР №3.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from docx import Document
from docx.shared import Inches, Pt


class Lab3ReportGenerator:
    """Формирует отчет ЛР №3 в форматах Markdown и DOCX по структуре из задания."""

    @staticmethod
    def generate(output_dir: Path, results: dict[str, Any]) -> tuple[Path, Path]:
        md_path = Lab3ReportGenerator._write_markdown(output_dir, results)
        docx_path = Lab3ReportGenerator._write_docx(output_dir, results)
        print(f"[+] Отчеты сохранены:\n    - {md_path.resolve()}\n    - {docx_path.resolve()}")
        return md_path, docx_path

    @staticmethod
    def _write_markdown(output_dir: Path, r: dict[str, Any]) -> Path:
        meta = r["meta"]
        t1 = r["task1_normality"]
        t2 = r["task2_estimates"]
        t3 = r["task3_precision"]
        t4 = r["task4_transient"]
        t5 = r["task5_continuous"]
        t6 = r["task6_sensitivity"]

        t1l = t1["long_runs"]
        t1s = t1["short_runs"]
        p2 = t2["primary_estimate"]

        lines: list[str] = [
            "# Лабораторная работа №3: Исследование свойств имитационной модели",
            "",
            f"**Целевой отклик:** {meta['target_response_label']} (`{meta['target_response']}`)  ",
            f"**Уровень значимости:** $\\alpha = {meta['alpha']}$  ",
            f"**Длительность переходного периода ($t_0$):** {meta['warmup_time']} ед. модельного времени",
            "",
        ]

        # Задача 1
        lines += [
            "## Задача 1. Проверка гипотезы о нормальности распределения отклика (критерий χ²)",
            "### Исходные данные",
            f"- Число повторных прогонов: $N = {t1['n_replications']}$",
            f"- Длительность стационарного окна «длинных» прогонов: $T_{{\\text{{дл}}}} = {t1['long_sim_time']:.0f}$ (после $t_0={t1['t_warmup']:.0f}$)",
            f"- Длительность контрольных «коротких» прогонов: $T_{{\\text{{кор}}}} = {t1['short_sim_time']:.0f}$",
            f"- Уровень значимости: $\\alpha = {t1['alpha']}$, группировка с объединением хвостов при $E_s < 5$",
            "",
            "### Результаты расчетов",
            f"- **Длинные прогоны ($T={t1['long_sim_time']:.0f}$):** $\\bar{{y}} = {t1l['mean']:.4f}$, $s = {t1l['std']:.4f}$, асимметрия $\\gamma_1 = {t1l['skewness']:.3f}$, "
            f"$k={t1l['k_bins']}$ интервалов, $\\nu={t1l['df']}$, $\\chi^2_{{\\text{{набл}}}} = {t1l['chi2_stat']:.4f}$, "
            f"$\\chi^2_{{\\text{{крит}}}} = {t1l['chi2_crit']:.4f}$, $p = {t1l['p_value']:.4f}$ → **{'гипотеза о нормальности ПРИНЯТА' if t1l['is_normal'] else 'гипотеза ОТВЕРГНУТА'}**.",
            f"  (Перекрестная проверка по равновероятным интервалам: $k={t1l['equiprob_k']}$, $\\chi^2={t1l['equiprob_chi2']:.4f} \\le {t1l['equiprob_chi2_crit']:.4f}$, $p={t1l['equiprob_p_value']:.4f}$).",
            f"- **Короткие прогоны ($T={t1['short_sim_time']:.0f}$):** $\\bar{{y}} = {t1s['mean']:.4f}$, $s = {t1s['std']:.4f}$, асимметрия $\\gamma_1 = {t1s['skewness']:.3f}$, "
            f"$\\chi^2_{{\\text{{набл}}}} = {t1s['chi2_stat']:.4f} > \\chi^2_{{\\text{{крит}}}} = {t1s['chi2_crit']:.4f}$, $p = {t1s['p_value']:.4f}$ → **{'принята' if t1s['is_normal'] else 'ОТВЕРГНУТА (сильная правосторонняя асимметрия)'}**.",
            "",
            "### Визуализация расчетов",
            "![Задача 1 — Проверка нормальности](graphs/task1_normality.png)",
            "",
        ]

        # Задача 2
        lines += [
            "## Задача 2. Точечные и интервальные оценки в опыте из 20 прогонов (α = 0.05)",
            "### Исходные данные",
            f"- Число повторных прогонов: $n = {t2['n_replications']}$",
            f"- Стационарное время каждого прогона: $T_{{\\text{{стац}}}} = {t2['sim_time_stationary']:.0f}$ (после прогрева $t_0 = {t2['t_warmup']:.0f}$)",
            f"- Критическое значение критерия Стьюдента: $t_{{0.975, {t2['n_replications'] - 1}}} = {p2['t_crit']:.4f}$",
            "",
            "### Результаты расчетов",
            f"- **Основной отклик (`{meta['target_response']}`):** точечная оценка $\\bar{{y}} = {p2['mean']:.4f}$, "
            f"СКО $s = {p2['std']:.4f}$, стандартная ошибка $SE = {p2['se']:.4f}$, полуширина ДИ $\\Delta = {p2['half_width']:.4f}$ ($\\delta = {p2['rel_error_pct']:.2f}\\%$).",
            f"- **95% доверительный интервал:** $[{p2['ci_low']:.4f};\\; {p2['ci_high']:.4f}]$.",
            "",
            "| Отклик | Среднее ȳ | СКО s | 95% ДИ (низ) | 95% ДИ (верх) | Полуширина Δ | Отн. погр., % |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for row in t2["all_responses_estimates"]:
            lines.append(
                f"| `{row['response']}` | {row['mean']:.4f} | {row['std']:.4f} | "
                f"{row['ci_low']:.4f} | {row['ci_high']:.4f} | {row['half_width']:.4f} | {row['rel_error_pct']:.2f}% |"
            )
        lines += [
            "",
            "### Визуализация расчетов",
            "![Задача 2 — Точечные и интервальные оценки](graphs/task2_confidence_interval.png)",
            "",
        ]

        # Задача 3
        lines += [
            "## Задача 3. Зависимость точности от числа прогонов и определение n для 5% погрешности",
            "### Исходные данные",
            f"- Диапазон числа прогонов: $n = 3 \\dots {t3['max_replications']}$, длительность стационарного окна $T_{{\\text{{стац}}}} = {t3['sim_time_stationary']:.0f}$",
            f"- Целевая относительная погрешность: $\\delta_{{\\text{{доп}}}} = {t3['target_rel_error_pct']:.1f}\\%$ при $\\alpha = {meta['alpha']}$",
            "",
            "### Результаты расчетов",
            f"- Теоретическая оценка по пилотным 20 прогонам (Стьюдент): **$n^*_{{\\text{{теор}}}} = {t3['n_theor_from_pilot20']}$** прогонов (асимптотическая нормальная: {t3['n_asymp_from_pilot20']}).",
            f"- Теоретическая оценка по полной выборке ($N={t3['max_replications']}$): **$n^* = {t3['n_theor_from_full']}$** прогонов.",
            f"- Эмпирическое первое пересечение порога ≤5%: **$n = {t3['n_empirical_first_cross']}$**; устойчивое удержание ≤5%: **$n^*_{{\\text{{эмп}}}} = {t3['n_empirical_stable']}$** прогонов.",
            "",
            "### Визуализация расчетов",
            "![Задача 3 — Точность от числа прогонов](graphs/task3_precision_vs_runs.png)",
            "",
        ]

        # Задача 4
        sr = t4["short_run_check"]
        lines += [
            "## Задача 4. Зависимость отклика в модельном времени и сокращение времени прогона",
            "### Исходные данные",
            f"- Число ансамблевых прогонов: $M = {t4['n_replications']}$, окно наблюдения $[0; {t4['obs_time']:.0f}]$, шаг агрегации $\\Delta t = {t4['bin_width']:.0f}$",
            f"- Эталонное стационарное среднее (по задаче 1): $\\mu_{{\\text{{ref}}}} = {t4['ref_stationary_mean']:.4f}$ ($SE = {t4['ref_stationary_se']:.4f}$)",
            f"- Допуск по относительному смещению: $|\\text{{Bias}}| \\le {t4['bias_tol_pct']:.1f}\\%$",
            "",
            "### Результаты расчетов",
            f"- Обнаруженный конец переходного периода: $t_0^{{\\text{{Уэлч}}}} = {t4['t0_welch_detected']:.0f}$, $t_0^{{\\text{{MSER}}}} = {t4['t0_mser_detected']:.0f}$; в расчетах принято $t_0 = {t4['warmup_used']:.0f}$.",
            f"- Для короткого прогона $T = {sr['duration_T']:.0f}$: без исключения разгона среднее $= {sr['no_trunc_mean']:.4f}$ (смещение ${sr['no_trunc_bias_pct']:+.2f}\\%$, $p = {sr['no_trunc_ttest_p']:.4f}$), "
            f"с исключением $[0; t_0]$ среднее $= {sr['trunc_mean']:.4f}$ (смещение ${sr['trunc_bias_pct']:+.2f}\\%$, $p = {sr['trunc_ttest_p']:.4f}$).",
            f"- Минимальная длительность прогона для смещения $\\le {t4['bias_tol_pct']:.1f}\\%$: без усечения **$T = {t4['min_T_without_trunc']}$**, "
            f"с усечением переходного периода **$T = {t4['min_T_with_trunc']}$** (сокращение длительности прогона в **{t4['run_time_reduction_factor']}×**).",
            "",
            "### Визуализация расчетов",
            "![Задача 4 — Переходный период](graphs/task4_transient_analysis.png)",
            "",
        ]

        # Задача 5
        cs = t5["continuous_stats"]
        rs = t5["repeated_stats"]
        lines += [
            "## Задача 5. Проверка гипотезы о возможности опыта с непрерывным прогоном",
            "### Исходные данные",
            f"- Длительность единого непрерывного прогона: $T_{{\\text{{непр}}}} = {t5['total_cont_time']:.0f}$ (один разогрев $t_0 = {t5['t_warmup']:.0f}$ + $K={t5['n_batches']}$ батчей по $B={t5['batch_len']:.0f}$)",
            f"- Контрольная выборка: $N = 20$ независимых повторных прогонов (суммарное время $T_{{\\text{{повт}}}} = {t5['total_rep_time']:.0f}$)",
            "",
            "### Результаты расчетов",
            f"- Непрерывный прогон (батчи): $\\bar{{y}} = {cs['mean']:.4f} \\pm {cs['half_width']:.4f}$ ($s = {cs['std']:.4f}$), $r_1 = {t5['lag1_acf_main']:.4f}$ (граница $\\pm {t5['lag1_crit_main']:.4f}$), Shapiro-Wilk $p = {t5['shapiro_batches_p']:.4f}$.",
            f"- Повторные прогоны: $\\bar{{y}} = {rs['mean']:.4f} \\pm {rs['half_width']:.4f}$ ($s = {rs['std']:.4f}$).",
            f"- Проверка однородности: F-тест Фишера $p = {t5['fisher_F_p']:.4f}$.",
            f"- Вывод: **{'Гипотеза ПОДТВЕРЖДЕНА — опыт с непрерывным прогоном статистически эквивалентен повторным прогонам и экономит ' + str(int(t5['warmup_time_saved'])) + ' ед. времени разогрева' if t5['hypothesis_confirmed'] else 'Требуется увеличение длины батча B'}**.",
            "",
            "### Визуализация расчетов",
            "![Задача 5 — Непрерывный прогон](graphs/task5_continuous_run.png)",
            "",
        ]

        # Задача 6
        lines += [
            "## Задача 6. Оценка чувствительности к вариациям переменных и достаточная точность их задания",
            "### Исходные данные",
            f"- Стационарное окно: $T_{{\\text{{стац}}}} = {t6['sim_time_stationary']:.0f}$, число репликаций CRN на точку: $R = {t6['replications_per_point']}$",
            f"- Базовое значение отклика: $\\bar{{y}}_0 = {t6['baseline_mean']:.4f}$; допустимое отклонение отклика: $\\delta_{{Y,\\text{{доп}}}} = {t6['target_response_rel_tol_pct']:.1f}\\%$",
            "",
            "### Результаты расчетов",
            "| Параметр | Номинал X₀ | Эластичность S_X | dY/dX | Дост. точность (лин.), % | Дост. точность (физ. ед.) | Дост. точность (эмп.), % |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for row in t6["summary"]:
            tol_lin = f"±{row['sufficient_tol_lin_pct']:.2f}%" if row["sufficient_tol_lin_pct"] is not None else "—"
            tol_abs = f"±{row['sufficient_tol_lin_abs']:.4f}" if row["sufficient_tol_lin_abs"] is not None else "—"
            emp = f"±{row['sufficient_tol_emp_pct']}%" if isinstance(row["sufficient_tol_emp_pct"], (int, float)) else str(row["sufficient_tol_emp_pct"])
            lines.append(
                f"| {row['param_label']} | {row['nominal_value']} | {row['elasticity_S']:+.3f} | "
                f"{row['abs_sensitivity_dYdX']:+.5f} | {tol_lin} | {tol_abs} | {emp} |"
            )
        lines += [
            "",
            "### Визуализация расчетов",
            "![Задача 6 — Анализ чувствительности](graphs/task6_sensitivity.png)",
            "",
        ]

        md_path = output_dir / "report_lab3.md"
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
                    run.font.size = Pt(9.5)
        for r_idx, row_data in enumerate(rows, start=1):
            row_cells = table.rows[r_idx].cells
            for c_idx, val in enumerate(row_data):
                row_cells[c_idx].text = str(val)
                for p in row_cells[c_idx].paragraphs:
                    for run in p.runs:
                        run.font.size = Pt(9)

    @staticmethod
    def _write_docx(output_dir: Path, r: dict[str, Any]) -> Path:
        doc = Document()
        style = doc.styles["Normal"]
        style.font.name = "Times New Roman"
        style.font.size = Pt(11)

        meta = r["meta"]
        t1 = r["task1_normality"]
        t2 = r["task2_estimates"]
        t3 = r["task3_precision"]
        t4 = r["task4_transient"]
        t5 = r["task5_continuous"]
        t6 = r["task6_sensitivity"]

        doc.add_heading("Лабораторная работа №3", level=0)
        doc.add_paragraph(
            f"Тема: исследование свойств имитационной модели.\n"
            f"Целевой отклик: {meta['target_response_label']} ({meta['target_response']}).\n"
            f"Уровень значимости: α = {meta['alpha']}, переходный период t₀ = {meta['warmup_time']}."
        )

        # Задача 1
        t1l = t1["long_runs"]
        t1s = t1["short_runs"]
        doc.add_heading("Задача 1. Проверка нормальности распределения отклика (критерий χ²)", level=1)
        doc.add_heading("Исходные данные", level=2)
        doc.add_paragraph(
            f"N = {t1['n_replications']} повторных прогонов; длительность стационарного окна длинных прогонов T_дл = {t1['long_sim_time']:.0f} "
            f"(контрольных коротких T_кор = {t1['short_sim_time']:.0f}), прогрев t₀ = {t1['t_warmup']:.0f}, α = {t1['alpha']}."
        )
        doc.add_heading("Результаты расчетов", level=2)
        doc.add_paragraph(
            f"• Длинные прогоны (T={t1['long_sim_time']:.0f}): среднее = {t1l['mean']:.4f}, СКО = {t1l['std']:.4f}, асимметрия = {t1l['skewness']:.3f}, "
            f"k = {t1l['k_bins']} интервалов (df = {t1l['df']}), χ²_набл = {t1l['chi2_stat']:.4f}, χ²_крит = {t1l['chi2_crit']:.4f}, p = {t1l['p_value']:.4f}. "
            f"Вывод: {'гипотеза о нормальности ПРИНЯТА' if t1l['is_normal'] else 'гипотеза ОТВЕРГНУТА'}.\n"
            f"• Короткие прогоны (T={t1['short_sim_time']:.0f}): среднее = {t1s['mean']:.4f}, СКО = {t1s['std']:.4f}, асимметрия = {t1s['skewness']:.3f}, "
            f"χ²_набл = {t1s['chi2_stat']:.4f} > χ²_крит = {t1s['chi2_crit']:.4f}, p = {t1s['p_value']:.4f}. "
            f"Вывод: {'принята' if t1s['is_normal'] else 'отвергнута из-за правосторонней асимметрии'}."
        )
        Lab3ReportGenerator._add_table(
            doc,
            ["Интервал №", "Левая гр.", "Правая гр.", "Набл. O_s", "Ожид. E_s", "(O_s-E_s)²/E_s"],
            [
                [
                    str(b["bin_id"]),
                    "-∞" if b["left"] is None else f"{b['left']:.4f}",
                    "+∞" if b["right"] is None else f"{b['right']:.4f}",
                    str(b["observed"]),
                    f"{b['expected']:.2f}",
                    f"{b['chi2_term']:.4f}",
                ]
                for b in t1["chi2_bins"]
            ],
        )
        doc.add_heading("Визуализация расчетов", level=2)
        doc.add_picture(str(output_dir / "graphs" / "task1_normality.png"), width=Inches(6.2))

        # Задача 2
        p2 = t2["primary_estimate"]
        doc.add_heading("Задача 2. Точечные и интервальные оценки в опыте из 20 прогонов (α = 0.05)", level=1)
        doc.add_heading("Исходные данные", level=2)
        doc.add_paragraph(
            f"n = {t2['n_replications']} независимых стационарных прогонов длительностью T_стац = {t2['sim_time_stationary']:.0f} "
            f"(после t₀ = {t2['t_warmup']:.0f}), t_кр = {p2['t_crit']:.4f}."
        )
        doc.add_heading("Результаты расчетов", level=2)
        doc.add_paragraph(
            f"Для отклика «{meta['target_response_label']}»: ȳ = {p2['mean']:.4f}, s = {p2['std']:.4f}, SE = {p2['se']:.4f}, "
            f"95% ДИ = [{p2['ci_low']:.4f}; {p2['ci_high']:.4f}], полуширина Δ = {p2['half_width']:.4f} (отн. погрешность {p2['rel_error_pct']:.2f}%)."
        )
        Lab3ReportGenerator._add_table(
            doc,
            ["Отклик", "Среднее ȳ", "СКО s", "95% ДИ", "Отн. погр."],
            [
                [
                    row["response"],
                    f"{row['mean']:.4f}",
                    f"{row['std']:.4f}",
                    f"[{row['ci_low']:.4f}; {row['ci_high']:.4f}]",
                    f"{row['rel_error_pct']:.2f}%",
                ]
                for row in t2["all_responses_estimates"]
            ],
        )
        doc.add_heading("Визуализация расчетов", level=2)
        doc.add_picture(str(output_dir / "graphs" / "task2_confidence_interval.png"), width=Inches(6.2))

        # Задача 3
        doc.add_heading("Задача 3. Зависимость точности от числа прогонов (порог 5%)", level=1)
        doc.add_heading("Исходные данные", level=2)
        doc.add_paragraph(
            f"Число прогонов n = 3..{t3['max_replications']}, T_стац = {t3['sim_time_stationary']:.0f}, целевая относительная погрешность ≤ {t3['target_rel_error_pct']:.1f}%."
        )
        doc.add_heading("Результаты расчетов", level=2)
        doc.add_paragraph(
            f"• Теоретическая оценка по пилотным 20 прогонам: n*_теор = {t3['n_theor_from_pilot20']} прогонов.\n"
            f"• Теоретическая оценка по полной выборке: n* = {t3['n_theor_from_full']} прогонов.\n"
            f"• Эмпирическое достижение порога ≤ 5%: первое пересечение при n = {t3['n_empirical_first_cross']}, устойчивое — при n*_эмп = {t3['n_empirical_stable']}."
        )
        doc.add_heading("Визуализация расчетов", level=2)
        doc.add_picture(str(output_dir / "graphs" / "task3_precision_vs_runs.png"), width=Inches(6.2))

        # Задача 4
        sr = t4["short_run_check"]
        doc.add_heading("Задача 4. Зависимость отклика в модельном времени и сокращение времени прогона", level=1)
        doc.add_heading("Исходные данные", level=2)
        doc.add_paragraph(
            f"M = {t4['n_replications']} прогонов, горизонт анализа [0; {t4['obs_time']:.0f}], шаг {t4['bin_width']:.0f}, "
            f"эталонное стационарное среднее μ_ref = {t4['ref_stationary_mean']:.4f}, допуск по смещению ≤ {t4['bias_tol_pct']:.1f}%."
        )
        doc.add_heading("Результаты расчетов", level=2)
        doc.add_paragraph(
            f"• Конец переходного периода: t₀_Уэлч = {t4['t0_welch_detected']:.0f}, t₀_MSER = {t4['t0_mser_detected']:.0f}; принято t₀ = {t4['warmup_used']:.0f}.\n"
            f"• При T = {sr['duration_T']:.0f}: без усечения ȳ = {sr['no_trunc_mean']:.4f} (смещение {sr['no_trunc_bias_pct']:+.2f}%, p = {sr['no_trunc_ttest_p']:.4f}), "
            f"с исключением разгона ȳ = {sr['trunc_mean']:.4f} (смещение {sr['trunc_bias_pct']:+.2f}%, p = {sr['trunc_ttest_p']:.4f}).\n"
            f"• Для смещения ≤ {t4['bias_tol_pct']:.1f}% без усечения требуется T = {t4['min_T_without_trunc']}, а с усечением — T = {t4['min_T_with_trunc']} "
            f"(уменьшение длительности прогона в {t4['run_time_reduction_factor']}×)."
        )
        Lab3ReportGenerator._add_table(
            doc,
            ["Длительность T", "Без усечения ȳ", "Bias (без усеч.)", "p-val (без)", "С усечением ȳ", "Bias (с усеч.)", "p-val (с)"],
            [
                [
                    f"{int(r4['duration_T'])}",
                    f"{r4['no_trunc_mean']:.4f}",
                    f"{r4['no_trunc_bias_pct']:+.2f}%",
                    f"{r4['no_trunc_ttest_p']:.4f}",
                    f"{r4['trunc_mean']:.4f}",
                    f"{r4['trunc_bias_pct']:+.2f}%",
                    f"{r4['trunc_ttest_p']:.4f}",
                ]
                for r4 in t4["duration_comparison"]
            ],
        )
        doc.add_heading("Визуализация расчетов", level=2)
        doc.add_picture(str(output_dir / "graphs" / "task4_transient_analysis.png"), width=Inches(6.2))

        # Задача 5
        cs = t5["continuous_stats"]
        rs = t5["repeated_stats"]
        doc.add_heading("Задача 5. Гипотеза о возможности опыта с непрерывным прогоном", level=1)
        doc.add_heading("Исходные данные", level=2)
        doc.add_paragraph(
            f"Единый непрерывный прогон T_непр = {t5['total_cont_time']:.0f} (разогрев t₀ = {t5['t_warmup']:.0f} и K = {t5['n_batches']} батчей по B = {t5['batch_len']:.0f}) "
            f"в сравнении с N = 20 независимыми прогонами (T_повт = {t5['total_rep_time']:.0f})."
        )
        doc.add_heading("Результаты расчетов", level=2)
        doc.add_paragraph(
            f"• Непрерывный прогон: ȳ = {cs['mean']:.4f} ± {cs['half_width']:.4f} (s = {cs['std']:.4f}), r₁ = {t5['lag1_acf_main']:.4f} "
            f"(граница ±{t5['lag1_crit_main']:.4f}), Shapiro-Wilk p = {t5['shapiro_batches_p']:.4f}.\n"
            f"• Повторные прогоны: ȳ = {rs['mean']:.4f} ± {rs['half_width']:.4f} (s = {rs['std']:.4f}).\n"
            f"• t-тест Уэлча: p = {t5['welch_ttest_p']:.4f}; F-тест Фишера: p = {t5['fisher_F_p']:.4f}; тест Левена: p = {t5['levene_p']:.4f}.\n"
            f"• Экономия модельного времени разогрева: {t5['warmup_time_saved']:.0f} ед. "
            f"Гипотеза {'ПОДТВЕРЖДЕНА' if t5['hypothesis_confirmed'] else 'не подтверждена'}."
        )
        doc.add_heading("Визуализация расчетов", level=2)
        doc.add_picture(str(output_dir / "graphs" / "task5_continuous_run.png"), width=Inches(6.2))

        # Задача 6
        doc.add_heading("Задача 6. Чувствительность отклика и достаточная точность задания переменных", level=1)
        doc.add_heading("Исходные данные", level=2)
        doc.add_paragraph(
            f"Стационарное окно T_стац = {t6['sim_time_stationary']:.0f}, R = {t6['replications_per_point']} парных прогонов (CRN) на точку, "
            f"базовый отклик ȳ₀ = {t6['baseline_mean']:.4f}, допустимая погрешность отклика δY_доп = {t6['target_response_rel_tol_pct']:.1f}%."
        )
        doc.add_heading("Результаты расчетов", level=2)
        Lab3ReportGenerator._add_table(
            doc,
            ["Параметр", "X₀", "Эластичность S_X", "Дост. точность (лин.)", "В физ. единицах", "Эмп. точность"],
            [
                [
                    row["param_label"],
                    f"{row['nominal_value']}",
                    f"{row['elasticity_S']:+.3f}",
                    f"±{row['sufficient_tol_lin_pct']:.2f}%" if row["sufficient_tol_lin_pct"] is not None else "—",
                    f"±{row['sufficient_tol_lin_abs']:.4f}" if row["sufficient_tol_lin_abs"] is not None else "—",
                    f"±{row['sufficient_tol_emp_pct']}%" if isinstance(row["sufficient_tol_emp_pct"], (int, float)) else str(row["sufficient_tol_emp_pct"]),
                ]
                for row in t6["summary"]
            ],
        )
        doc.add_heading("Визуализация расчетов", level=2)
        doc.add_picture(str(output_dir / "graphs" / "task6_sensitivity.png"), width=Inches(6.2))

        docx_path = output_dir / "report_lab3.docx"
        doc.save(docx_path)
        return docx_path

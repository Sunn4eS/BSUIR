"""
metrics.py - Сбор, агрегирование и сериализация откликов симуляции.
"""

import csv
from pathlib import Path
from typing import Any, Union, List, Dict


class MetricsExporter:
    """Отвечает за надежное сохранение артефактов эксперимента на диск."""

    @staticmethod
    def export_csv(
        file_path: Path, 
        data: Union[List[Dict[str, Any]], Dict[str, Any]]
    ) -> None:
        """
        Сохраняет данные в CSV-файл.
        Принимает как список словарей list[dict], так и одиночный dict.
        """
        if not data:
            return

        # 1. Защита от передачи одиночного dict вместо list[dict]
        if isinstance(data, dict):
            data = [data]

        if len(data) == 0 or not isinstance(data[0], dict):
            return

        # 2. Создание папки, если ее нет
        file_path.parent.mkdir(parents=True, exist_ok=True)

        # 3. Безопасный сбор всех уникальных заголовков с сохранением порядка
        fieldnames = []
        seen = set()
        for row in data:
            for k in row.keys():
                if k not in seen:
                    seen.add(k)
                    fieldnames.append(k)

        # 4. Запись в CSV
        with open(file_path, mode="w", newline="", encoding="utf-8") as f:
            # extrasaction="ignore" гарантирует защиту от непредвиденных ключей
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(data)
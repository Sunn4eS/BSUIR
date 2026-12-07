"""
sto_model.py - Имитационная модель СТО на базе библиотеки SimPy.
"""

import logging
import random
import simpy
from typing import Any
from core.base import ISimulationModel, SimulationArtifacts


class _DynamicResource(simpy.Resource):
    """Ресурс SimPy с поддержкой динамического наращивания емкости в ходе прогона."""

    def add_capacity(self, delta: int = 1) -> None:
        if delta <= 0:
            return
        self._capacity += delta
        for _ in range(delta):
            self._trigger_put(None)


class _DynamicPriorityResource(simpy.PriorityResource):
    """Приоритетный ресурс SimPy с поддержкой динамического наращивания емкости."""

    def add_capacity(self, delta: int = 1) -> None:
        if delta <= 0:
            return
        self._capacity += delta
        for _ in range(delta):
            self._trigger_put(None)


class _DynamicPreemptiveResource(simpy.PreemptiveResource):
    """Вытесняющий ресурс SimPy с поддержкой динамического наращивания емкости."""

    def add_capacity(self, delta: int = 1) -> None:
        if delta <= 0:
            return
        self._capacity += delta
        for _ in range(delta):
            self._trigger_put(None)


class AutoRepairShopModel(ISimulationModel):
    """
    Модель авторемонтного участка:
    - 3 поста кузовного ремонта с приоритетным вытеснением (Модель 1 > Модель 2).
    - 1 покрасочная камера с очередью FIFO.
    """

    def __init__(self, config: dict[str, Any], logger, collect_responses: bool = True):
        self.cfg = config
        self.logger = logger
        self.collect_responses = collect_responses
        self._trace_enabled = logger.isEnabledFor(logging.INFO)

        # Инициализация независимых RNG-потоков для воспроизводимости
        base_seed = self.cfg["simulation"]["seed"]
        self.rng_arr_1 = random.Random(base_seed + 101)
        self.rng_arr_2 = random.Random(base_seed + 102)
        self.rng_body = random.Random(base_seed + 103)
        self.rng_paint = random.Random(base_seed + 104)
        self.rng_init = random.Random(base_seed + 105)

        # Политики диспетчеризации (по умолчанию полностью совпадают с ЛР №2/3)
        disp_cfg = self.cfg.get("dispatching", {})
        self.body_policy: str = disp_cfg.get("body_policy", "preempt_m1")
        self.paint_policy: str = disp_cfg.get("paint_policy", "fifo")

        # Окружение и ресурсы
        self.env: simpy.Environment = None
        self.body_shop: _DynamicPreemptiveResource = None
        self.paint_shop: _DynamicResource | _DynamicPriorityResource = None

        # Управление завершением и последовательный счетчик для детерминизма очередей
        self.accepting_arrivals: bool = True
        self.active_cars_count: int = 0
        self._paint_seq: int = 0

        # Контейнеры откликов
        self.timeseries_log: list[dict[str, Any]] = []
        self.cars_log: list[dict[str, Any]] = []

        # Аддитивные счетчики
        self.finished_model_1: int = 0
        self.finished_model_2: int = 0
        self.preemptions_model_2: int = 0

    def _sample_truncated_normal(
        self, rng: random.Random, mean: float, std: float, min_val: float = 0.1
    ) -> float:
        """Нормальное распределение с нижней границей отсечения (T > 0)."""
        val = rng.gauss(mean, std)
        return max(min_val, val)

    def _record_continuous_state(self) -> None:
        """Срез непрерывных и накопленных аддитивных откликов во времени."""
        self.timeseries_log.append({
            "timestamp": round(self.env.now, 6),
            # Непрерывные отклики
            "body_queue_length": len(self.body_shop.queue),
            "body_busy_places": self.body_shop.count,
            "paint_queue_length": len(self.paint_shop.queue),
            "paint_busy_places": self.paint_shop.count,
            # Аддитивные отклики (накопительные счетчики во времени)
            "cum_finished_model_1": self.finished_model_1,
            "cum_finished_model_2": self.finished_model_2,
            "cum_total_serviced": self.finished_model_1 + self.finished_model_2,
            "cum_preemptions_model_2": self.preemptions_model_2,
        })

    def _arrival_process(self, model_type: int) -> simpy.events.Process:
        """
        Поток приходов. Следующий приход планируется внутри текущего шага
        в полном соответствии с требованиями ТЗ.
        """
        rng = self.rng_arr_1 if model_type == 1 else self.rng_arr_2
        rate_key = f"model_{model_type}_mean_interval"
        mean_interval = self.cfg["arrival_rates"][rate_key]
        car_seq = 0

        while True:
            # Расчет межприходного времени (экспоненциальный закон)
            interval = rng.expovariate(1.0 / mean_interval)
            yield self.env.timeout(interval)

            if not self.accepting_arrivals:
                # Остановка генерации при включенном режиме дообслуживания
                break

            car_seq += 1
            car_id = f"Car_M{model_type}_{car_seq}"
            self.env.process(self._car_lifecycle(car_id, model_type))

    def _resolve_body_dispatch(self, model_type: int, work_time: float) -> tuple[float | int, bool]:
        """Определить приоритет и флаг вытеснения для кузовного цеха согласно выбранной политике."""
        if self.body_policy == "preempt_m1":
            return (0 if model_type == 1 else 1), (model_type == 1)
        if self.body_policy == "non_preempt_m1":
            return (0 if model_type == 1 else 1), False
        if self.body_policy == "spt":
            return work_time, False
        if self.body_policy == "fifo":
            return 0, False
        raise ValueError(f"Неизвестная политика кузовного цеха: {self.body_policy}")

    def _car_lifecycle(self, car_id: str, model_type: int, skip_body: bool = False) -> simpy.events.Process:
        """Жизненный цикл автомобиля на СТО."""
        self.active_cars_count += 1
        arrival_time = self.env.now
        if self._trace_enabled:
            self.logger.info(f"[{arrival_time:8.2f}] ВХОД: {car_id} прибыл на СТО.")

        cfg_body = self.cfg["service_times"]["body_repair"]
        body_wait_total = 0.0
        car_preemptions = 0

        if not skip_body:
            # --- 1. ЭТАП КУЗОВНОГО РЕМОНТА ---
            work_remaining = self._sample_truncated_normal(
                self.rng_body, cfg_body["mean"], cfg_body["std"]
            )
            total_nominal_body_time = work_remaining
            priority, can_preempt = self._resolve_body_dispatch(model_type, total_nominal_body_time)

            while work_remaining > 0:
                queue_start = self.env.now
                req = self.body_shop.request(priority=priority, preempt=can_preempt)
                self._record_continuous_state()

                with req:
                    yield req
                    body_wait_total += (self.env.now - queue_start)
                    self._record_continuous_state()
                    if self._trace_enabled:
                        self.logger.info(
                            f"[{self.env.now:8.2f}] КУЗОВ: {car_id} занял пост. "
                            f"Осталось времени работы: {work_remaining:.2f}"
                        )

                    service_start = self.env.now
                    try:
                        yield self.env.timeout(work_remaining)
                        # Успешное окончание кузовного ремонта
                        work_remaining = 0.0
                        if self._trace_enabled:
                            self.logger.info(f"[{self.env.now:8.2f}] КУЗОВ: {car_id} завершил ремонт.")
                    except simpy.Interrupt:
                        # Прерывание Модели 2 прибывшей Моделью 1
                        worked_duration = self.env.now - service_start
                        work_remaining -= worked_duration
                        car_preemptions += 1
                        self.preemptions_model_2 += 1
                        self._record_continuous_state()
                        if self._trace_enabled:
                            self.logger.warning(
                                f"[{self.env.now:8.2f}] ВЫТЕСНЕНИЕ! {car_id} прерван Моделью 1. "
                                f"Недоделано: {work_remaining:.2f}. Возврат в очередь."
                            )
                self._record_continuous_state()
        else:
            # Заявка из начального задела в очереди покраски при t = 0
            total_nominal_body_time = self._sample_truncated_normal(
                self.rng_init, cfg_body["mean"], cfg_body["std"]
            )

        # --- 2. ЭТАП ПОКРАСКИ ---
        paint_queue_start = self.env.now
        if self._trace_enabled:
            self.logger.info(f"[{self.env.now:8.2f}] ПОКРАСКА: {car_id} встал в общую очередь.")

        cfg_paint = self.cfg["service_times"]["paint"]
        paint_mean = total_nominal_body_time * cfg_paint["mean_ratio"]
        pre_sampled_paint_duration: float | None = None

        if self.paint_policy == "fifo":
            paint_req = self.paint_shop.request()
        else:
            self._paint_seq += 1
            seq_id = self._paint_seq
            if self.paint_policy == "priority_m1":
                p_key = (0 if model_type == 1 else 1, seq_id)
            elif self.paint_policy == "spt":
                pre_sampled_paint_duration = self._sample_truncated_normal(
                    self.rng_paint, paint_mean, cfg_paint["std"]
                )
                p_key = (pre_sampled_paint_duration, seq_id)
            elif self.paint_policy == "spt_est":
                p_key = (paint_mean, seq_id)
            else:
                raise ValueError(f"Неизвестная политика покрасочной камеры: {self.paint_policy}")
            paint_req = self.paint_shop.request(priority=p_key)

        self._record_continuous_state()

        with paint_req:
            yield paint_req
            paint_wait_time = self.env.now - paint_queue_start
            self._record_continuous_state()
            if self._trace_enabled:
                self.logger.info(f"[{self.env.now:8.2f}] ПОКРАСКА: {car_id} заехал в камеру.")

            # Среднее пропорционально фактическому времени кузовного ремонта
            paint_duration = (
                pre_sampled_paint_duration
                if pre_sampled_paint_duration is not None
                else self._sample_truncated_normal(self.rng_paint, paint_mean, cfg_paint["std"])
            )

            yield self.env.timeout(paint_duration)
            if self._trace_enabled:
                self.logger.info(f"[{self.env.now:8.2f}] ПОКРАСКА: {car_id} завершена.")

        self._record_continuous_state()

        # --- 3. ВЫХОД И ФИКСАЦИЯ ДИСКРЕТНЫХ ОТКЛИКОВ ---
        exit_time = self.env.now
        total_time_in_sys = exit_time - arrival_time
        if self._trace_enabled:
            self.logger.info(
                f"[{exit_time:8.2f}] ВЫХОД: {car_id} покинул СТО. "
                f"Времени в системе: {total_time_in_sys:.2f}"
            )

        if model_type == 1:
            self.finished_model_1 += 1
        else:
            self.finished_model_2 += 1

        self.cars_log.append({
            "car_id": car_id,
            "model_type": model_type,
            "arrival_time": round(arrival_time, 4),
            "exit_time": round(exit_time, 4),
            "time_in_system": round(total_time_in_sys, 4),
            "body_wait_time": round(body_wait_total, 4),
            "body_work_time": round(total_nominal_body_time, 4),
            "paint_wait_time": round(paint_wait_time, 4),
            "paint_work_time": round(paint_duration, 4),
            "preemptions": car_preemptions,
        })

        self.active_cars_count -= 1
        self._record_continuous_state()

    def _cutoff_manager(self, horizon: float) -> simpy.events.Process:
        """Процесс прекращения доступа на СТО по достижении горизонта."""
        yield self.env.timeout(horizon)
        self.accepting_arrivals = False
        self.logger.info(
            f"\n{'='*70}\n[{self.env.now:8.2f}] ДОСТИГНУТ ГОРИЗОНТ СИМУЛЯЦИИ! "
            f"Вход закрыт, начинается дообслуживание...\n{'='*70}"
        )

    def _resource_schedule_manager(self, schedule: list[dict[str, Any]]) -> simpy.events.Process:
        """Планировщик динамического добавления ресурсов в течение прогона."""
        for event in sorted(schedule, key=lambda item: float(item["time"])):
            target_t = float(event["time"])
            delta = int(event["delta"])
            res_name = event["resource"]
            delay = target_t - self.env.now
            if delay > 0:
                yield self.env.timeout(delay)

            if res_name == "paint_chambers":
                self.paint_shop.add_capacity(delta)
                new_cap = self.paint_shop.capacity
            elif res_name == "body_workstations":
                self.body_shop.add_capacity(delta)
                new_cap = self.body_shop.capacity
            else:
                raise ValueError(f"Неизвестный ресурс в resource_schedule: {res_name}")

            self._record_continuous_state()
            if self._trace_enabled:
                self.logger.info(
                    f"[{self.env.now:8.2f}] РЕСУРС: {res_name} увеличен на +{delta} (емкость: {new_cap})."
                )

    def _spawn_initial_state(self) -> None:
        """Инициализация начальной загрузки очередей при t = 0 (если задано в конфигурации)."""
        init_cfg = self.cfg.get("simulation", {}).get("initial_state", {})
        if not init_cfg:
            return
        init_paint = int(init_cfg.get("paint_queue_cars", 0))
        init_body = int(init_cfg.get("body_queue_cars", 0))
        m1_int = float(self.cfg["arrival_rates"]["model_1_mean_interval"])
        m2_int = float(self.cfg["arrival_rates"]["model_2_mean_interval"])
        p_m1 = (1.0 / m1_int) / ((1.0 / m1_int) + (1.0 / m2_int))

        for i in range(init_body):
            mt = 1 if self.rng_init.random() < p_m1 else 2
            self.env.process(self._car_lifecycle(f"InitBody_{i + 1}", mt, skip_body=False))
        for i in range(init_paint):
            mt = 1 if self.rng_init.random() < p_m1 else 2
            self.env.process(self._car_lifecycle(f"InitPaint_{i + 1}", mt, skip_body=True))

    def build_and_run(self) -> SimulationArtifacts:
        """Конфигурирование графа процессов SimPy и запуск."""
        self.env = simpy.Environment()

        # Создание ресурсов
        self.body_shop = _DynamicPreemptiveResource(
            self.env, capacity=self.cfg["resources"]["body_workstations"]
        )
        if self.paint_policy == "fifo":
            self.paint_shop = _DynamicResource(
                self.env, capacity=self.cfg["resources"]["paint_chambers"]
            )
        else:
            self.paint_shop = _DynamicPriorityResource(
                self.env, capacity=self.cfg["resources"]["paint_chambers"]
            )

        # Начальное состояние системы (t = 0)
        self._record_continuous_state()
        self._spawn_initial_state()

        # Запуск параллельных генераторов приходов
        self.env.process(self._arrival_process(model_type=1))
        self.env.process(self._arrival_process(model_type=2))

        resource_schedule = self.cfg.get("simulation", {}).get("resource_schedule", [])
        if resource_schedule:
            self.env.process(self._resource_schedule_manager(resource_schedule))

        sim_time = float(self.cfg["simulation"]["sim_time"])
        drain_mode = bool(self.cfg["simulation"]["drain_mode"])

        if drain_mode:
            # 1. Запускаем таймер прекращения приема
            self.env.process(self._cutoff_manager(sim_time))
            # 2. Выполняем симуляцию до полного опустошения очередей и освобождения постов
            self.env.run()
        else:
            self.env.run(until=sim_time)

        # Финальный срез непрерывных откликов
        self._record_continuous_state()

        final_duration = round(self.env.now, 4)
        summary = {
            "run_duration": final_duration,
            "finished_model_1": self.finished_model_1,
            "finished_model_2": self.finished_model_2,
            "total_serviced": self.finished_model_1 + self.finished_model_2,
            "preemptions_model_2": self.preemptions_model_2,
            "drain_mode_applied": drain_mode,
        }

        responses = []
        if self.collect_responses:
            from core.responses_builder import ResponsesBuilder

            responses.extend(
                ResponsesBuilder.from_timeseries(
                    self.timeseries_log,
                    [
                        ("body_queue_length", "timestamp", "body_queue_length"),
                        ("body_busy_places", "timestamp", "body_busy_places"),
                        ("paint_queue_length", "timestamp", "paint_queue_length"),
                        ("paint_busy_places", "timestamp", "paint_busy_places"),
                    ],
                )
            )

            responses.extend(
                ResponsesBuilder.from_additive_timeseries(
                    self.timeseries_log,
                    [
                        ("finished_model_1_cum", "timestamp", "cum_finished_model_1"),
                        ("finished_model_2_cum", "timestamp", "cum_finished_model_2"),
                        ("total_serviced_cum", "timestamp", "cum_total_serviced"),
                        ("preemptions_model_2_cum", "timestamp", "cum_preemptions_model_2"),
                    ],
                )
            )

            responses.extend(
                ResponsesBuilder.from_cars_discrete_fixed(
                    self.cars_log,
                    x_col="exit_time",
                    y_col="time_in_system",
                    filter_col="model_type",
                    specs=[
                        ("time_in_system_all", None),
                        ("time_in_system_model1", 1),
                        ("time_in_system_model2", 2),
                    ],
                )
            )

        return SimulationArtifacts(
            summary=summary,
            timeseries=self.timeseries_log,
            cars=self.cars_log,
            responses=responses,
        )
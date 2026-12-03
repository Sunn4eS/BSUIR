"""
interfaces.py - Базовые интерфейсы и контракты системы симуляции.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from core.responses import ResponseSpec


@dataclass(frozen=True)
class SimulationArtifacts:
    summary: dict[str, Any]
    timeseries: list[dict[str, Any]]
    cars: list[dict[str, Any]] 
    responses: tuple[ResponseSpec, ...] | list[ResponseSpec] = ()


class ISimulationModel(ABC):

    @abstractmethod
    def build_and_run(self) -> SimulationArtifacts:

        pass
"""Virtual smart-meter telemetry and anomaly scenario simulator.

Provides stream generation, anomaly injection, and causal sliding-window
streaming processors for GridGuard AI.
"""

from src.simulator.anomaly_injector import AnomalyScenario, StreamAnomalyInjector
from src.simulator.stream_generator import StreamReading, VirtualStreamGenerator
from src.simulator.stream_processor import CausalStreamProcessor, StreamingAssessment

__all__ = [
    "StreamReading",
    "VirtualStreamGenerator",
    "AnomalyScenario",
    "StreamAnomalyInjector",
    "CausalStreamProcessor",
    "StreamingAssessment",
]

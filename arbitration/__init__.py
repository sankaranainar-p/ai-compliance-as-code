"""
arbitration — Reconciling findings from multiple compliance detectors.
"""

from arbitration.cost_router import (
    CostSensitiveRejectRouter,
    LearnedFeatureRouter,
    RoutingDecision,
)
from arbitration.fixed_confidence import FixedConfidenceMerge
from arbitration.oracle import OracleDecision, OracleRouter, simulate_oracle_instance
from arbitration.strategy import ArbitrationStrategy

__all__ = [
    "ArbitrationStrategy",
    "FixedConfidenceMerge",
    "LearnedFeatureRouter",
    "CostSensitiveRejectRouter",
    "RoutingDecision",
    "OracleRouter",
    "OracleDecision",
    "simulate_oracle_instance",
]

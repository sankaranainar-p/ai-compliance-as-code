"""
arbitration/oracle.py — Clairvoyant Oracle Upper Bound (Policy 2).

Restricts the Oracle's action space strictly to binary choice:
    A_oracle in {S, L} (symbolic, neural)
Guarantees an abstention rate of strictly 0.0% (Defect B4 Resolution).
The oracle clairvoyantly selects the best automated expert and never
defers to human review.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

from api.schemas import ComplianceFinding
from arbitration.strategy import ArbitrationStrategy
from audit.sink import AuditSink, NullAuditSink

logger = logging.getLogger("arbitration.oracle")


def calculate_instance_loss(
    predicted: Sequence[int],
    ground_truth: Sequence[int],
    c_fn: float = 1.0,
    c_fp: float = 0.1,
) -> float:
    """Calculate regulatory compliance error loss between predicted and ground truth sets."""
    p_set = set(predicted)
    g_set = set(ground_truth)
    fn_count = len(g_set - p_set)
    fp_count = len(p_set - g_set)
    return (fn_count * c_fn) + (fp_count * c_fp)


def simulate_oracle_instance(
    rec: Dict[str, Any],
    c_fn: float = 1.0,
    c_fp: float = 0.1,
    c_h: float = 0.25,
    c_l: float = 0.01,
    c_s: float = 0.0,
    epsilon_h: float = 0.02,
    **kwargs: Any,
) -> Tuple[List[int], float, str]:
    """Evaluate clairvoyant Oracle Upper Bound strictly over binary action space {S, L}.

    Policy 2 serves as the theoretical ceiling of automated expert selection.
    Abstention to human review is strictly prohibited: abstention rate is 0.0%.

    Args:
        rec: Instance record containing ground_truth, static_record, and llm_record.
        c_fn: False-negative statutory penalty (default: 1.0).
        c_fp: False-positive triage penalty (default: 0.1).
        c_h: Human review cost (ignored; oracle never defers).
        c_l: Neural token invocation cost (default: 0.01).
        c_s: Symbolic execution cost (default: 0.0).
        epsilon_h: Human error rate (ignored).

    Returns:
        (predicted_articles, realized_loss, action_name in {"symbolic", "neural"})
    """
    gt = rec.get("ground_truth", [])
    s_pred = rec.get("static_record", {}).get("predicted", [])
    l_pred = rec.get("llm_record", {}).get("predicted", [])

    s_loss = c_s + calculate_instance_loss(s_pred, gt, c_fn=c_fn, c_fp=c_fp)
    l_loss = c_l + calculate_instance_loss(l_pred, gt, c_fn=c_fn, c_fp=c_fp)

    # Binary action space: argmin_{a in {S, L}} loss(a, Y)
    # If tie, default to symbolic (c_s = 0.0 <= c_l = 0.01)
    if s_loss <= l_loss:
        action = "symbolic"
        chosen_preds = list(s_pred)
        chosen_loss = s_loss
    else:
        action = "neural"
        chosen_preds = list(l_pred)
        chosen_loss = l_loss

    assert action in ("symbolic", "neural"), f"Oracle action must be strictly binary, got {action}"
    return chosen_preds, chosen_loss, action


@dataclass
class OracleDecision:
    """Clairvoyant oracle routing decision."""

    action: Literal["symbolic", "neural"]
    status: Literal["completed"]
    loss_s: float
    loss_l: float
    selected_loss: float
    findings: List[ComplianceFinding]
    abstention_rate: float = 0.0


class OracleRouter(ArbitrationStrategy):
    """Policy 2: Clairvoyant Oracle Router selecting between S and L with 0.0% abstention."""

    def __init__(
        self,
        c_fn: float = 1.0,
        c_fp: float = 0.1,
        c_l: float = 0.01,
        c_s: float = 0.0,
        audit_sink: Optional[AuditSink] = None,
    ) -> None:
        self.c_fn = float(c_fn)
        self.c_fp = float(c_fp)
        self.c_l = float(c_l)
        self.c_s = float(c_s)
        self.audit_sink: AuditSink = audit_sink if audit_sink is not None else NullAuditSink()
        self.last_decision: Optional[OracleDecision] = None

    def decide(
        self,
        static_findings: Sequence[ComplianceFinding],
        llm_findings: Sequence[ComplianceFinding],
        ground_truth_rules: Optional[Sequence[str]] = None,
        **kwargs: Any,
    ) -> OracleDecision:
        """Clairvoyantly select the best automated detector findings."""
        s_rules = {f.rule_id for f in static_findings}
        l_rules = {f.rule_id for f in llm_findings}

        if ground_truth_rules is not None:
            gt_set = set(ground_truth_rules)
            fn_s = len(gt_set - s_rules)
            fp_s = len(s_rules - gt_set)
            loss_s = self.c_s + (fn_s * self.c_fn) + (fp_s * self.c_fp)

            fn_l = len(gt_set - l_rules)
            fp_l = len(l_rules - gt_set)
            loss_l = self.c_l + (fn_l * self.c_fn) + (fp_l * self.c_fp)
        else:
            loss_s = self.c_s
            loss_l = self.c_l

        if loss_s <= loss_l:
            action: Literal["symbolic", "neural"] = "symbolic"
            chosen_findings = list(static_findings)
            selected_loss = loss_s
        else:
            action = "neural"
            chosen_findings = list(llm_findings)
            selected_loss = loss_l

        decision = OracleDecision(
            action=action,
            status="completed",
            loss_s=round(loss_s, 4),
            loss_l=round(loss_l, 4),
            selected_loss=round(selected_loss, 4),
            findings=chosen_findings,
            abstention_rate=0.0,
        )
        self.last_decision = decision
        return decision

    def arbitrate(
        self,
        static_findings: Sequence[ComplianceFinding],
        llm_findings: Sequence[ComplianceFinding],
        **kwargs: Any,
    ) -> List[ComplianceFinding]:
        decision = self.decide(static_findings, llm_findings, **kwargs)
        return decision.findings

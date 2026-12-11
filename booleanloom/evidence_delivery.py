"""Evidence-station numeric delivery using the frozen Boolean Loom query.

Raw evidence assignments never leave the evidence station.  This module turns
them into exact numeric records containing quality, conditional prediction,
and the prediction derivative with respect to one old prior coordinate.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Mapping

from .apply import apply
from .evidence import event
from .literal import Literal
from .manager import Manager
from .order import Order
from .prior import prepare
from .rational_io import RationalError, as_fraction
from .walk import postorder


@dataclass(frozen=True)
class ConditionalNumeric:
    joint: Fraction
    quality: Fraction
    prediction: Fraction | None
    prediction_derivative: Fraction | None
    joint_derivative: Fraction
    quality_derivative: Fraction


def differentiated_mass(
    manager: Manager,
    root: int,
    prior: tuple[Fraction, ...],
    trainable_level: int,
) -> tuple[Fraction, Fraction]:
    """Return exact mass and its derivative wrt one prior coordinate."""
    masses: dict[int, Fraction] = {0: Fraction(0), 1: Fraction(1)}
    derivatives: dict[int, Fraction] = {0: Fraction(0), 1: Fraction(0)}
    for key in postorder(manager, root):
        node = manager.node(key)
        rate = prior[node.level]
        mass_low = masses[node.low]
        mass_high = masses[node.high]
        deriv_low = derivatives[node.low]
        deriv_high = derivatives[node.high]
        masses[key] = (1 - rate) * mass_low + rate * mass_high
        d_rate = Fraction(1) if node.level == trainable_level else Fraction(0)
        d_one_minus_rate = -d_rate
        derivatives[key] = (
            d_one_minus_rate * mass_low
            + (1 - rate) * deriv_low
            + d_rate * mass_high
            + rate * deriv_high
        )
    return masses[root], derivatives[root]


def conditional_numeric_with_derivative(
    manager: Manager,
    root: int,
    evidence: Mapping[str, bool],
    prior: Mapping[str, Any],
    trainable_variable: str,
) -> ConditionalNumeric:
    order = manager.order
    if trainable_variable not in order.names:
        raise RationalError(f"unknown trainable prior variable {trainable_variable!r}")
    prior_values = prepare(order, dict(prior))
    trainable_level = order.level(trainable_variable)
    facts = event(manager, dict(evidence))
    joint_root = apply(manager, "and", root, facts)
    quality, quality_derivative = differentiated_mass(
        manager, facts, prior_values, trainable_level
    )
    joint, joint_derivative = differentiated_mass(
        manager, joint_root, prior_values, trainable_level
    )
    if quality == 0:
        return ConditionalNumeric(
            joint=joint,
            quality=quality,
            prediction=None,
            prediction_derivative=None,
            joint_derivative=joint_derivative,
            quality_derivative=quality_derivative,
        )
    prediction = joint / quality
    prediction_derivative = (
        joint_derivative * quality - joint * quality_derivative
    ) / (quality * quality)
    return ConditionalNumeric(
        joint=joint,
        quality=quality,
        prediction=prediction,
        prediction_derivative=prediction_derivative,
        joint_derivative=joint_derivative,
        quality_derivative=quality_derivative,
    )


def parse_literal(value: Any) -> Literal:
    if isinstance(value, Literal):
        return value
    if isinstance(value, str):
        text = value.strip()
        positive = True
        if text[:1] in {"!", "~", "-"}:
            positive = False
            text = text[1:].strip()
        if not text:
            raise RationalError("empty literal")
        return Literal(text, positive)
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return Literal(str(value[0]), bool(value[1]))
    if isinstance(value, Mapping):
        name = value.get("name", value.get("variable"))
        positive = value.get("positive", value.get("is_positive", True))
        if isinstance(positive, str):
            positive = positive.strip().lower() not in {"false", "0", "no", "negative"}
        return Literal(str(name), bool(positive))
    raise RationalError(f"unsupported literal {value!r}")


def compile_rule_spec(spec: Mapping[str, Any]) -> tuple[Manager, int]:
    order_names = tuple(str(name) for name in spec["order"])
    order = Order(order_names)
    limit = int(spec.get("node_limit", 10_000))
    manager = Manager(order, limit=limit)
    from .compiler import compile_cnf

    clauses = []
    for clause in spec.get("clauses", []):
        if isinstance(clause, Mapping) and "literals" in clause:
            clause = clause["literals"]
        clauses.append(tuple(parse_literal(literal) for literal in clause))
    root = compile_cnf(manager, tuple(clauses))
    return manager, root


def build_evidence_packet(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Build the numeric packet that the closed evidence station delivers."""
    manager, root = compile_rule_spec(spec)
    prior = dict(spec["prior"])
    trainable = str(spec["trainable_variable"])
    records = []
    for index, observation in enumerate(spec.get("observations", [])):
        if not isinstance(observation, Mapping):
            raise RationalError(f"observation {index} must be an object")
        observation_id = observation.get("observation_id", observation.get("id", index))
        raw_evidence = observation.get("evidence", observation.get("assignments", {}))
        if not isinstance(raw_evidence, Mapping):
            raise RationalError(f"observation {observation_id!r} evidence must be an object")
        numeric = conditional_numeric_with_derivative(
            manager, root, raw_evidence, prior, trainable
        )
        weight_value = observation.get("weight", observation.get("observation_weight"))
        weight = (
            numeric.quality
            if weight_value is None
            else as_fraction(weight_value, f"weight[{observation_id}]")
        )
        record = {
            "observation_id": observation_id,
            "quality": str(numeric.quality),
            "evidence_quality": str(numeric.quality),
            "joint": str(numeric.joint),
            "joint_mass": str(numeric.joint),
            "quality_derivative": str(numeric.quality_derivative),
            "joint_derivative": str(numeric.joint_derivative),
            "weight": str(weight),
            "registered_weight": str(weight),
        }
        if numeric.prediction is not None:
            record["prediction"] = str(numeric.prediction)
            record["prediction_value"] = str(numeric.prediction)
            record["prediction_derivative"] = str(numeric.prediction_derivative)
            record["derivative"] = str(numeric.prediction_derivative)
        records.append(record)
    return {
        "packet_type": "boolean-loom-numeric-evidence/v1",
        "rule_version": spec.get("rule_version"),
        "prior_version": spec.get("prior_version"),
        "trainable_variable": trainable,
        "records": records,
    }


class RationalConditionalModel:
    """Frozen Boolean rule plus old prior, used only inside the evidence station."""

    def __init__(self, manager: Manager, root: int, prior: Mapping[str, Any], trainable_variable: str):
        self.manager = manager
        self.root = root
        self.prior = dict(prior)
        self.trainable_variable = trainable_variable

    def numeric(self, evidence: Mapping[str, bool]) -> ConditionalNumeric:
        return conditional_numeric_with_derivative(
            self.manager, self.root, evidence, self.prior, self.trainable_variable
        )

    def delivery_record(
        self,
        observation_id: Any,
        evidence: Mapping[str, bool],
        weight: Any = None,
    ) -> dict[str, Any]:
        numeric = self.numeric(evidence)
        resolved_weight = numeric.quality if weight is None else as_fraction(weight, "weight")
        record = {
            "observation_id": observation_id,
            "quality": str(numeric.quality),
            "evidence_quality": str(numeric.quality),
            "joint": str(numeric.joint),
            "weight": str(resolved_weight),
            "registered_weight": str(resolved_weight),
        }
        if numeric.prediction is not None:
            record["prediction"] = str(numeric.prediction)
            record["prediction_derivative"] = str(numeric.prediction_derivative)
            record["derivative"] = str(numeric.prediction_derivative)
        return record

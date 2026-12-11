"""Deterministic normalization and exact weighted-batch training math."""

from __future__ import annotations

import re
from collections import Counter
from fractions import Fraction
from typing import Any, Mapping

from .rational_io import (
    MAX_TRAINABLE_PRIOR,
    MIN_TRAINABLE_PRIOR,
    RationalError,
    as_fraction,
    canonical_json,
    digest,
    first_present,
    id_sort_key,
    jsonable,
)


class MissingShardsError(RationalError):
    def __init__(self, missing_evidence=(), missing_labels=()):
        self.missing_evidence = tuple(missing_evidence)
        self.missing_labels = tuple(missing_labels)
        super().__init__(
            f"missing evidence shards {self.missing_evidence}; "
            f"missing label shards {self.missing_labels}"
        )


class VersionConflictError(RationalError):
    pass


class LabelConflictError(RationalError):
    pass


class EvidenceConflictError(RationalError):
    pass


EVIDENCE_ID_KEYS = ("observation_id", "obs_id", "id", "observation")
QUALITY_KEYS = ("evidence_quality", "quality", "q", "evidence_mass", "quality_mass")
WEIGHT_KEYS = ("observation_weight", "registered_weight", "weight", "w", "sample_weight")
PREDICTION_KEYS = (
    "prediction",
    "predicted",
    "predicted_probability",
    "prediction_value",
    "probability",
    "p",
    "forecast",
)
DERIVATIVE_KEYS = (
    "prediction_derivative",
    "prediction_gradient",
    "derivative",
    "gradient",
    "dp_dtheta",
    "d_prediction_d_prior",
)
JOINT_KEYS = ("joint", "joint_mass", "joint_probability")
QUALITY_DERIVATIVE_KEYS = ("quality_derivative", "d_quality", "dq_dtheta")
JOINT_DERIVATIVE_KEYS = ("joint_derivative", "d_joint", "dj_dtheta")

WITHDRAW_OPERATIONS = {
    "withdraw",
    "withdrawn",
    "revoke",
    "revoked",
    "remove",
    "removed",
    "delete",
    "deleted",
    "unlabel",
    "unlabeled",
    "cancel",
    "cancelled",
    "retract",
    "retracted",
}
SET_OPERATIONS = {
    "label",
    "add",
    "set",
    "update",
    "correct",
    "correction",
    "annotate",
    "put",
    "upsert",
    "insert",
}


def _version_key(value: Any) -> tuple[int, Any]:
    if value is None:
        return (-1, None)
    if isinstance(value, bool):
        return (0, int(value))
    if isinstance(value, int):
        return (0, value)
    if hasattr(value, "numerator") and hasattr(value, "denominator"):
        return (0, as_fraction(value))
    text = str(value).strip()
    try:
        return (0, as_fraction(text))
    except RationalError:
        numbers = tuple(int(item) for item in re.findall(r"\d+", text))
        if numbers:
            return (1, numbers)
        return (2, text)


def _shard_records(shard: Any, kind: str) -> list[Mapping[str, Any]]:
    if isinstance(shard, list):
        return [item for item in shard if isinstance(item, Mapping)]
    if not isinstance(shard, Mapping):
        raise RationalError(f"{kind} shard must be an object or list")
    if "observation_id" in shard or "obs_id" in shard:
        return [shard]
    keys = (
        ("records", "observations", "items", "rows", "packets")
        if kind == "evidence"
        else ("reports", "events", "updates", "corrections", "items", "records", "labels")
    )
    for key in keys:
        value = shard.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, Mapping)]
        if isinstance(value, Mapping):
            return [
                {"observation_id": oid, **(item if isinstance(item, Mapping) else {"label": item})}
                for oid, item in value.items()
            ]
    raise RationalError(f"{kind} shard has no records")


def extract_evidence_shards(job: Mapping[str, Any]) -> list[tuple[str, list[Mapping[str, Any]]]]:
    shards: list[tuple[str, list[Mapping[str, Any]]]] = []
    for index, key in enumerate(
        ("evidence_shards", "evidence_packets", "evidence_batches", "evidence_shard")
    ):
        for shard_index, shard in enumerate(job.get(key) or []):
            shard_id = str(
                shard.get("shard_id") or shard.get("id") or f"evidence-{index}-{shard_index}"
            ) if isinstance(shard, Mapping) else f"evidence-{index}-{shard_index}"
            shards.append((shard_id, _shard_records(shard, "evidence")))
    for key in ("evidence", "evidence_records", "observations"):
        value = job.get(key)
        if isinstance(value, list):
            shards.append((f"evidence-{key}", [item for item in value if isinstance(item, Mapping)]))
    return shards


def extract_label_sources(job: Mapping[str, Any]) -> list[tuple[str, Any, list[Mapping[str, Any]]]]:
    sources: list[tuple[str, Any, list[Mapping[str, Any]]]] = []
    for index, key in enumerate(
        ("label_shards", "label_reports", "label_events", "label_batches", "label_shard")
    ):
        for shard_index, shard in enumerate(job.get(key) or []):
            if isinstance(shard, list):
                sources.append((f"label-{index}-{shard_index}", None,
                                [item for item in shard if isinstance(item, Mapping)]))
            elif isinstance(shard, Mapping):
                shard_id = str(shard.get("shard_id") or shard.get("id") or f"label-{index}-{shard_index}")
                shard_version = shard.get("label_version") or shard.get("version")
                sources.append((shard_id, shard_version, _shard_records(shard, "label")))
    for key in ("label_reports", "label_events", "label_updates"):
        value = job.get(key)
        if isinstance(value, list):
            sources.append((f"top-{key}", None, [item for item in value if isinstance(item, Mapping)]))
    labels = job.get("labels")
    if isinstance(labels, Mapping):
        records = [
            {"observation_id": oid, **(item if isinstance(item, Mapping) else {"label": item})}
            for oid, item in labels.items()
        ]
        sources.append(("top-labels", job.get("label_version"), records))
    elif isinstance(labels, list):
        sources.append(("top-labels", job.get("label_version"),
                        [item for item in labels if isinstance(item, Mapping)]))
    return sources


def expected_shard_ids(job: Mapping[str, Any], kind: str) -> list[str]:
    keys = (
        ("expected_evidence_shards", "expected_evidence_ids", "expected_evidence")
        if kind == "evidence"
        else ("expected_label_shards", "expected_label_ids", "expected_labels")
    )
    result: list[str] = []
    for key in keys:
        value = job.get(key)
        if isinstance(value, list):
            for item in value:
                result.append(str(item.get("shard_id") if isinstance(item, Mapping) else item))
        elif isinstance(value, str):
            result.append(value)
    if isinstance(job.get("expected_shards"), Mapping):
        value = job["expected_shards"].get(kind)
        if isinstance(value, list):
            result.extend(str(item) for item in value)
    return sorted(set(result))


def missing_shards(job: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    provided_evidence = {shard_id for shard_id, _ in extract_evidence_shards(job)}
    provided_labels = {source_id for source_id, _, _ in extract_label_sources(job)}
    missing_evidence = sorted(set(expected_shard_ids(job, "evidence")) - provided_evidence)
    missing_labels = sorted(set(expected_shard_ids(job, "label")) - provided_labels)
    return missing_evidence, missing_labels


def normalize_evidence(job: Mapping[str, Any]) -> list[dict[str, Any]]:
    groups: dict[Any, dict[str, Any]] = {}
    for shard_id, records in extract_evidence_shards(job):
        for position, record in enumerate(records):
            observation_id = first_present(record, EVIDENCE_ID_KEYS)
            if observation_id is None:
                raise RationalError(f"evidence record in {shard_id}#{position} lacks observation_id")
            quality = as_fraction(first_present(record, QUALITY_KEYS), "evidence_quality")
            if quality < 0:
                raise RationalError(f"negative evidence quality for {observation_id!r}")
            weight_value = first_present(record, WEIGHT_KEYS)
            weight = quality if weight_value is None else as_fraction(weight_value, "weight")
            prediction_value = first_present(record, PREDICTION_KEYS)
            prediction = None if prediction_value is None else as_fraction(prediction_value, "prediction")
            derivative_value = first_present(record, DERIVATIVE_KEYS)
            derivative = None if derivative_value is None else as_fraction(derivative_value, "derivative")
            joint_value = first_present(record, JOINT_KEYS)
            joint = None if joint_value is None else as_fraction(joint_value, "joint")
            qd_value = first_present(record, QUALITY_DERIVATIVE_KEYS)
            quality_derivative = None if qd_value is None else as_fraction(qd_value, "quality_derivative")
            jd_value = first_present(record, JOINT_DERIVATIVE_KEYS)
            joint_derivative = None if jd_value is None else as_fraction(jd_value, "joint_derivative")
            if prediction is None and joint is not None and quality > 0:
                prediction = joint / quality
            if derivative is None and joint_derivative is not None and quality_derivative is not None and quality > 0:
                derivative = (
                    joint_derivative * quality - joint * quality_derivative
                ) / (quality * quality)
            incoming = {
                "observation_id": observation_id,
                "quality": quality,
                "weight": weight,
                "prediction": prediction,
                "derivative": derivative,
                "joint": joint,
                "quality_derivative": quality_derivative,
                "joint_derivative": joint_derivative,
                "shard_ids": [shard_id],
            }
            existing = groups.get(observation_id)
            if existing is None:
                groups[observation_id] = incoming
                continue
            for field in ("quality", "weight", "prediction", "derivative", "joint",
                          "quality_derivative", "joint_derivative"):
                old_value = existing[field]
                new_value = incoming[field]
                if new_value is None:
                    continue
                if old_value is None:
                    existing[field] = new_value
                elif old_value != new_value:
                    raise EvidenceConflictError(
                        f"conflicting {field} for observation {observation_id!r}: "
                        f"{old_value} != {new_value}"
                    )
            existing["shard_ids"].append(shard_id)
    extra_derivatives = job.get("prediction_derivatives", job.get("derivatives"))
    if isinstance(extra_derivatives, Mapping):
        for key, value in extra_derivatives.items():
            target = groups.get(key)
            if target is None:
                target = next(
                    (row for row in groups.values() if str(row["observation_id"]) == str(key)),
                    None,
                )
            if target is not None and target["derivative"] is None:
                target["derivative"] = as_fraction(value, f"derivative[{key}]")
    return sorted(groups.values(), key=lambda row: id_sort_key(row["observation_id"]))


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes", "y"}
    return bool(value)


def parse_label_event(record: Mapping[str, Any], shard_id: str, shard_version: Any) -> dict[str, Any]:
    observation_id = first_present(record, EVIDENCE_ID_KEYS)
    if observation_id is None:
        raise RationalError(f"label report in {shard_id} lacks observation_id")
    operation_value = first_present(record, ("operation", "op", "action", "type", "event"))
    operation = str(operation_value).strip().lower() if operation_value is not None else ""
    withdrawn_flag = any(
        _as_bool(record[key])
        for key in ("withdrawn", "is_withdrawn", "deleted", "is_deleted", "revoked", "removed")
        if key in record and record[key] is not None
    )
    if "active" in record and record["active"] is not None:
        withdrawn_flag = withdrawn_flag or not _as_bool(record["active"])
    if "is_active" in record and record["is_active"] is not None:
        withdrawn_flag = withdrawn_flag or not _as_bool(record["is_active"])
    value_raw = first_present(
        record, ("label", "label_value", "value", "target", "y", "annotation", "answer")
    )
    is_withdrawal = withdrawn_flag or operation in WITHDRAW_OPERATIONS or (
        value_raw is None and operation in SET_OPERATIONS and False
    )
    if is_withdrawal:
        active = False
        value = None
    else:
        if value_raw is None:
            raise RationalError(f"label event for {observation_id!r} has no label value")
        active = True
        value = as_fraction(value_raw, f"label[{observation_id}]")
    revision_raw = first_present(
        record, ("revision", "version", "seq", "sequence", "label_revision", "report_version")
    )
    event_version = first_present(record, ("label_version", "version_id"))
    return {
        "observation_id": observation_id,
        "active": active,
        "value": value,
        "revision": revision_raw,
        "revision_key": _version_key(revision_raw),
        "label_version": event_version if event_version is not None else shard_version,
        "operation": operation or ("withdraw" if not active else "label"),
    }


def reconcile_labels(job: Mapping[str, Any]) -> tuple[dict[Any, dict[str, Any]], int, Any]:
    events: list[dict[str, Any]] = []
    for shard_id, shard_version, records in extract_label_sources(job):
        for record in records:
            events.append(parse_label_event(record, shard_id, shard_version))
    states: dict[Any, dict[str, Any]] = {}
    stale_reports = 0
    for event in events:
        observation_id = event["observation_id"]
        current = states.get(observation_id)
        if current is None:
            states[observation_id] = event
            continue
        if event["revision_key"] > current["revision_key"]:
            stale_reports += 1
            states[observation_id] = event
        elif event["revision_key"] < current["revision_key"]:
            stale_reports += 1
        else:
            same_state = current["active"] == event["active"] and current["value"] == event["value"]
            same_revision = str(current["revision"]) == str(event["revision"])
            if same_state and same_revision:
                continue
            raise LabelConflictError(
                f"conflicting same-version label reports for observation {observation_id!r}"
            )
    explicit_version = job.get("label_version") or job.get("label_version_id")
    versions = {
        str(event["label_version"])
        for event in events
        if event.get("label_version") is not None
    }
    if explicit_version is not None:
        label_version: Any = explicit_version
    elif len(versions) == 1:
        label_version = next(iter(versions))
    elif versions:
        label_version = sorted(versions)
    else:
        label_version = None
    return states, stale_reports, label_version


class LabelRegistry:
    """Stateful monotonic label book for incremental station reports.

    A lower-revision report is always ignored, so a late old shard cannot turn a
    withdrawal or correction back into an active label.
    """

    def __init__(self) -> None:
        self.states: dict[Any, dict[str, Any]] = {}
        self.stale_reports_ignored = 0
        self.conflicts: list[dict[str, Any]] = []

    def apply_event(self, event: Mapping[str, Any]) -> str:
        observation_id = event["observation_id"]
        current = self.states.get(observation_id)
        if current is None:
            self.states[observation_id] = dict(event)
            return "accepted"
        if event["revision_key"] > current["revision_key"]:
            self.states[observation_id] = dict(event)
            return "updated"
        if event["revision_key"] < current["revision_key"]:
            self.stale_reports_ignored += 1
            return "stale_ignored"
        same_state = current["active"] == event["active"] and current["value"] == event["value"]
        same_revision = str(current["revision"]) == str(event["revision"])
        if same_state and same_revision:
            return "duplicate"
        raise LabelConflictError(
            f"conflicting same-version label reports for observation {observation_id!r}"
        )

    def ingest_records(
        self,
        records: list[Mapping[str, Any]],
        shard_id: str = "label-registry",
        shard_version: Any = None,
    ) -> list[str]:
        outcomes = []
        for position, record in enumerate(records):
            event = parse_label_event(record, f"{shard_id}#{position}", shard_version)
            outcomes.append(self.apply_event(event))
        return outcomes

    def ingest_shard(self, shard: Mapping[str, Any] | list[Mapping[str, Any]]) -> list[str]:
        if isinstance(shard, list):
            return self.ingest_records(shard)
        shard_id = str(shard.get("shard_id") or shard.get("id") or "label-shard")
        shard_version = shard.get("label_version") or shard.get("version")
        return self.ingest_records(_shard_records(shard, "label"), shard_id, shard_version)

    def active_labels(self) -> dict[Any, Fraction]:
        return {
            observation_id: state["value"]
            for observation_id, state in self.states.items()
            if state["active"] and state["value"] is not None
        }


def clip_trainable_prior(value: Fraction) -> Fraction:
    return min(MAX_TRAINABLE_PRIOR, max(MIN_TRAINABLE_PRIOR, value))


def prepare_job(job: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(job, Mapping):
        raise RationalError("training job must be a JSON object")
    missing_evidence, missing_labels = missing_shards(job)
    if missing_evidence or missing_labels:
        raise MissingShardsError(missing_evidence, missing_labels)
    evidence = normalize_evidence(job)
    labels, stale_label_reports, label_version = reconcile_labels(job)
    prior_raw = job.get("prior", job.get("base_prior", job.get("old_prior")))
    if not isinstance(prior_raw, Mapping) or not prior_raw:
        raise RationalError("job requires the frozen old prior mapping")
    prior = {str(name): as_fraction(value, f"prior.{name}") for name, value in prior_raw.items()}
    trainable = job.get(
        "trainable_variable",
        job.get("trainable_prior", job.get("trainable", "theta")),
    )
    if isinstance(trainable, (list, tuple)):
        if len(trainable) != 1:
            raise RationalError("this implementation trains one scalar prior at a time")
        trainable = str(trainable[0])
    trainable = str(trainable)
    if trainable not in prior:
        raise RationalError(f"trainable prior {trainable!r} is absent from old prior")
    step_raw = job.get("step_size", job.get("learning_rate", job.get("lr", job.get("step"))))
    step_size = as_fraction(step_raw if step_raw is not None else Fraction(1, 10), "step_size")
    if step_size < 0:
        raise RationalError("step_size must be non-negative")
    return {
        "job": job,
        "evidence": evidence,
        "labels": labels,
        "stale_label_reports": stale_label_reports,
        "label_version": label_version,
        "prior": prior,
        "trainable": trainable,
        "step_size": step_size,
        "training_version": job.get("training_version")
        or job.get("train_version")
        or job.get("run_version")
        or job.get("version"),
        "rule_version": job.get("rule_version", job.get("rules_version")),
        "prior_version": job.get("prior_version", job.get("old_prior_version")),
    }


def compute_bundle(bundle: Mapping[str, Any]) -> dict[str, Any]:
    evidence: list[dict[str, Any]] = list(bundle["evidence"])
    labels: dict[Any, dict[str, Any]] = bundle["labels"]
    prior: dict[str, Fraction] = dict(bundle["prior"])
    trainable: str = bundle["trainable"]
    step_size: Fraction = bundle["step_size"]
    old_theta = prior[trainable]

    all_rows: list[dict[str, Any]] = []
    included_samples: list[dict[str, Any]] = []
    predictions: dict[str, Fraction] = {}
    counted_weights: dict[str, Fraction] = {}
    reason_counts = Counter()
    total_weight = Fraction(0)
    loss_numerator = Fraction(0)
    gradient_numerator = Fraction(0)

    for row in evidence:
        oid = row["observation_id"]
        oid_text = str(oid)
        quality: Fraction = row["quality"]
        weight: Fraction = row["weight"]
        prediction = row["prediction"]
        derivative = row["derivative"]
        state = labels.get(oid)

        if quality > 0 and prediction is None:
            raise RationalError(
                f"positive-quality observation {oid!r} lacks a numeric prediction"
            )

        if quality == 0:
            reason = "zero_quality"
        elif state is None:
            reason = "missing_label"
        elif not state["active"]:
            reason = "withdrawn_label"
        elif state["value"] is None:
            reason = "missing_label"
        elif weight <= 0:
            reason = "non_positive_weight"
        elif derivative is None:
            reason = "missing_prediction_derivative"
        else:
            reason = None
        reason_counts[reason or "included"] += 1

        label_value = state["value"] if state is not None and state["active"] else None
        common = {
            "observation_id": oid,
            "evidence_quality": quality,
            "quality": quality,
            "registered_weight": weight,
            "weight": weight,
            "prediction": prediction,
            "prediction_derivative": derivative,
            "label": label_value,
            "label_revision": state["revision"] if state is not None else None,
            "label_version": (
                (state.get("label_version") if state is not None else None)
                or bundle.get("label_version")
            ),
            "included": reason is None,
            "exclusion_reason": reason,
        }
        if quality > 0 and prediction is not None:
            predictions[oid_text] = prediction

        if reason is not None:
            common["counted_weight"] = None
            common["residual"] = None
            common["weighted_squared_error"] = None
            common["gradient_contribution"] = None
            all_rows.append(common)
            continue

        residual = prediction - label_value
        squared = residual * residual
        weighted_squared = weight * squared
        gradient_contribution = 2 * weight * residual * derivative
        total_weight += weight
        loss_numerator += weighted_squared
        gradient_numerator += gradient_contribution
        sample = {
            **common,
            "counted_weight": weight,
            "residual": residual,
            "weighted_squared_error": weighted_squared,
            "gradient_contribution": gradient_contribution,
        }
        all_rows.append(sample)
        included_samples.append(sample)
        counted_weights[oid_text] = weight

    empty_batch = not included_samples
    if empty_batch:
        loss = Fraction(0)
        gradient = Fraction(0)
        raw_theta = old_theta
        new_theta = old_theta
        clipped = False
        clamp_bypassed_for_empty = True
        new_prior = dict(prior)
    else:
        loss = loss_numerator / total_weight
        gradient = gradient_numerator / total_weight
        raw_theta = old_theta - step_size * gradient
        new_theta = clip_trainable_prior(raw_theta)
        clipped = new_theta != raw_theta
        clamp_bypassed_for_empty = False
        new_prior = dict(prior)
        new_prior[trainable] = new_theta

    result: dict[str, Any] = {
        "schema": "boolean-loom-rational-batch/v1",
        "training_version": bundle.get("training_version"),
        "rule_version": bundle.get("rule_version"),
        "prior_version": bundle.get("prior_version"),
        "label_version": bundle.get("label_version"),
        "trainable_variable": trainable,
        "step_size": step_size,
        "bounds": [MIN_TRAINABLE_PRIOR, MAX_TRAINABLE_PRIOR],
        "base_prior": dict(prior),
        "old_prior": dict(prior),
        "frozen_prior": {name: value for name, value in prior.items() if name != trainable},
        "predictions": predictions,
        "prediction_rows": [
            {
                "observation_id": row["observation_id"],
                "prediction": row["prediction"],
                "evidence_quality": row["evidence_quality"],
                "registered_weight": row["registered_weight"],
            }
            for row in all_rows
            if row["evidence_quality"] > 0 and row["prediction"] is not None
        ],
        "weights": counted_weights,
        "counted_weights": dict(counted_weights),
        "samples": included_samples,
        "sample_results": all_rows,
        "sample_count": len(included_samples),
        "positive_quality_count": sum(row["quality"] > 0 for row in evidence),
        "zero_quality_count": reason_counts["zero_quality"],
        "missing_label_count": reason_counts["missing_label"],
        "withdrawn_label_count": reason_counts["withdrawn_label"],
        "non_positive_weight_count": reason_counts["non_positive_weight"],
        "stale_label_reports_ignored": bundle.get("stale_label_reports", 0),
        "total_weight": total_weight,
        "weight_total": total_weight,
        "loss": loss,
        "weighted_mean_squared_error": loss,
        "gradient": gradient,
        "batch_gradient": gradient,
        "pre_clipping_gradient": gradient,
        "gradient_by_parameter": {trainable: gradient},
        "update_delta": -step_size * gradient,
        "unclipped_trainable_prior": raw_theta,
        "trainable_prior_before_clamp": raw_theta,
        "trainable_prior": new_theta,
        "new_prior": new_prior,
        "updated_prior": new_prior,
        "prior": new_prior,
        "parameter_clipped_to_bounds": clipped,
        "empty_training_set": empty_batch,
        "empty_batch_clamp_bypassed": clamp_bypassed_for_empty,
        "status": "empty_training_set" if empty_batch else "completed",
    }
    result["result_digest"] = digest({key: value for key, value in result.items() if key != "result_digest"})
    return result


def compute_job(job: Mapping[str, Any]) -> dict[str, Any]:
    return compute_bundle(prepare_job(job))


def canonical_result_digest(result: Mapping[str, Any]) -> str:
    return digest(result)


def canonical_result_text(result: Mapping[str, Any]) -> str:
    return canonical_json(result)


# Backwards-friendly descriptive aliases.
train_weighted_rational_batch = compute_job
run_rational_batch = compute_job
calculate_rational_batch = compute_job
run_batch = compute_job
train = compute_job


def merge_evidence_shards(shards: list[Any]) -> list[dict[str, Any]]:
    """Normalize and merge evidence shards by stable observation identifier."""
    return normalize_evidence({"evidence_shards": shards})


def merge_label_reports(
    reports: list[Mapping[str, Any]],
    shard_id: str = "label-reports",
) -> tuple[dict[Any, dict[str, Any]], int, Any]:
    """Reconcile a standalone collection of versioned label reports."""
    return reconcile_labels({"label_shards": [{"shard_id": shard_id, "reports": reports}]})


class RationalBatchTrainer:
    """Small state-free trainer built around one prepared immutable job."""

    def __init__(self, job: Mapping[str, Any]):
        self.bundle = prepare_job(job)

    def run(self) -> dict[str, Any]:
        return compute_bundle(self.bundle)

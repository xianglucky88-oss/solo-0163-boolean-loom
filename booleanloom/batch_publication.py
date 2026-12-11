"""One-shot training-version publication ledger and file-package loading."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from pathlib import Path
from typing import Any, Mapping

from .batch_core import MissingShardsError, compute_job, missing_shards
from .rational_io import canonical_json, jsonable, read_json_file


class PublicationLedger:
    """In-memory or JSON-file ledger keyed by immutable training version."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path is not None else None
        self._lock = threading.RLock()
        self._records: dict[str, dict[str, Any]] = {}
        if self.path is not None and self.path.exists():
            data = read_json_file(self.path)
            if not isinstance(data, Mapping) or not isinstance(data.get("versions"), Mapping):
                raise ValueError("invalid publication ledger")
            self._records = dict(data["versions"])

    def get(self, training_version: str) -> dict[str, Any] | None:
        with self._lock:
            record = self._records.get(str(training_version))
            return dict(record) if record is not None else None

    def publish(self, training_version: str, result: Mapping[str, Any]) -> dict[str, Any]:
        version = str(training_version)
        with self._lock:
            original_result = dict(result)
            stored_result = jsonable(original_result)
            canonical = canonical_json(stored_result)
            result_digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            existing = self._records.get(version)
            if existing is not None:
                old_canonical = existing.get("canonical")
                if old_canonical is None:
                    old_canonical = canonical_json(jsonable(existing.get("result", {})))
                if old_canonical == canonical:
                    return {
                        "training_version": version,
                        "published": False,
                        "status": "already_published",
                        "digest": existing.get("digest"),
                        "result": existing.get("result"),
                    }
                return {
                    "training_version": version,
                    "published": False,
                    "status": "version_conflict",
                    "digest": existing.get("digest"),
                    "result": existing.get("result"),
                    "incoming_digest": result_digest,
                    "retained_published_result": True,
                }
            record = {
                "training_version": version,
                "result": original_result,
                "digest": result_digest,
                "canonical": canonical,
            }
            self._records[version] = record
            self._save_locked()
            return {
                "training_version": version,
                "published": True,
                "status": "published",
                "digest": result_digest,
                "result": original_result,
            }

    def _save_locked(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(f".{self.path.name}.{os.getpid()}.tmp")
        serialized_versions = {
            version: {**record, "result": jsonable(record["result"])}
            for version, record in self._records.items()
        }
        payload = {"versions": serialized_versions}
        with temporary.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, sort_keys=True, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, self.path)


TrainingLedger = PublicationLedger
PublishStore = PublicationLedger
BatchPublisher = PublicationLedger
TrainingPublisher = PublicationLedger
VersionPublisher = PublicationLedger


def _shard_file_payload(path: Path, kind: str) -> dict[str, Any]:
    data = read_json_file(path)
    default_id = path.stem
    if isinstance(data, list):
        key = "records" if kind == "evidence" else "reports"
        return {"shard_id": default_id, key: data}
    if isinstance(data, Mapping):
        if kind == "label" and not any(
            key in data
            for key in ("reports", "events", "updates", "corrections", "items", "records", "labels")
        ) and "observation_id" not in data and "obs_id" not in data:
            return {"shard_id": default_id, "labels": dict(data)}
        if data.get("shard_id") is None and data.get("id") is None:
            data = dict(data)
            data["shard_id"] = default_id
        return dict(data)
    raise ValueError(f"shard file {path} must contain a JSON object or list")


def load_job_path(path: str | Path) -> dict[str, Any]:
    """Load a job JSON file or a directory containing manifest and shard files."""
    target = Path(path)
    if target.is_dir():
        manifest = None
        for name in ("job.json", "package.json", "manifest.json"):
            candidate = target / name
            if candidate.is_file():
                manifest = read_json_file(candidate)
                base = target
                break
        if manifest is None:
            raise FileNotFoundError(f"no job manifest in {target}")
    else:
        manifest = read_json_file(target)
        base = target.parent
    if not isinstance(manifest, Mapping):
        raise ValueError("training job must be a JSON object")
    job = dict(manifest)

    for file_key, shard_key, kind in (
        ("evidence_files", "evidence_shards", "evidence"),
        ("evidence_shard_files", "evidence_shards", "evidence"),
        ("label_files", "label_shards", "label"),
        ("label_shard_files", "label_shards", "label"),
    ):
        files = job.pop(file_key, None)
        if not isinstance(files, list):
            continue
        shards = job.setdefault(shard_key, [])
        for file_name in files:
            shards.append(_shard_file_payload(base / str(file_name), kind))

    for directory_key, directory_name, shard_key, kind in (
        ("evidence_dir", "evidence", "evidence_shards", "evidence"),
        ("label_dir", "labels", "label_shards", "label"),
    ):
        directory_value = job.pop(directory_key, None)
        directory = Path(directory_value) if directory_value else base / directory_name
        if directory.is_dir():
            shards = job.setdefault(shard_key, [])
            for file_path in sorted(directory.glob("*.json")):
                shards.append(_shard_file_payload(file_path, kind))
    return job


def submit_job(job: Mapping[str, Any], ledger: PublicationLedger | None = None) -> dict[str, Any]:
    """Check completeness, compute one deterministic step, and publish once."""
    version = job.get("training_version") or job.get("train_version") or job.get("run_version") or "default"
    missing_evidence, missing_labels = missing_shards(job)
    if missing_evidence or missing_labels:
        existing = ledger.get(str(version)) if ledger is not None else None
        return {
            "status": "missing_shards",
            "training_version": str(version),
            "missing_evidence_shards": missing_evidence,
            "missing_label_shards": missing_labels,
            "published": False,
            "retained_published_result": existing is not None,
            "result": existing["result"] if existing is not None else None,
        }
    result = compute_job(job)
    if ledger is None:
        return {
            "status": "completed",
            "training_version": str(version),
            "published": False,
            "result": result,
        }
    receipt = ledger.publish(str(version), result)
    return receipt


def run_training_job(job: Mapping[str, Any], ledger: PublicationLedger | None = None) -> dict[str, Any]:
    return submit_job(job, ledger)


run_training = run_training_job


def publish_training_version(
    ledger: PublicationLedger,
    training_version: str,
    result: Mapping[str, Any],
) -> dict[str, Any]:
    return ledger.publish(training_version, result)


__all__ = [
    "PublicationLedger",
    "TrainingLedger",
    "PublishStore",
    "BatchPublisher",
    "TrainingPublisher",
    "VersionPublisher",
    "load_job_path",
    "submit_job",
    "run_training_job",
    "run_training",
    "publish_training_version",
    "MissingShardsError",
]

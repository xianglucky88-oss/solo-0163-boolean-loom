"""Named entry point for the exact rational batch trainer."""

from .batch_core import (
    EvidenceConflictError,
    LabelConflictError,
    LabelRegistry,
    MissingShardsError,
    RationalBatchTrainer,
    VersionConflictError,
    clip_trainable_prior,
    compute_bundle,
    compute_job,
    merge_evidence_shards,
    merge_label_reports,
    normalize_evidence,
    reconcile_labels,
    train,
    train_weighted_rational_batch,
)
from .batch_publication import (
    PublicationLedger,
    TrainingPublisher,
    load_job_path,
    run_training_job,
    submit_job,
)
from .evidence_delivery import RationalConditionalModel, build_evidence_packet

__all__ = [
    "EvidenceConflictError",
    "LabelConflictError",
    "LabelRegistry",
    "MissingShardsError",
    "RationalBatchTrainer",
    "VersionConflictError",
    "PublicationLedger",
    "TrainingPublisher",
    "RationalConditionalModel",
    "build_evidence_packet",
    "clip_trainable_prior",
    "compute_bundle",
    "compute_job",
    "load_job_path",
    "merge_evidence_shards",
    "merge_label_reports",
    "normalize_evidence",
    "reconcile_labels",
    "run_training_job",
    "submit_job",
    "train",
    "train_weighted_rational_batch",
]

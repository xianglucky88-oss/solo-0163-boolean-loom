import io
import json
import contextlib
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from booleanloom.batch_cli import main as batch_cli_main
from booleanloom.batch_core import compute_job, reconcile_labels, LabelRegistry
from booleanloom.batch_publication import PublicationLedger, load_job_path, submit_job
from booleanloom.evidence_delivery import build_evidence_packet


def math_job(**overrides):
    job = {
        "training_version": "tv-math",
        "rule_version": "rule-frozen-1",
        "prior_version": "prior-old-1",
        "label_version": "lv-1",
        "prior": {"theta": "1/2", "frozen": "1/3"},
        "trainable_variable": "theta",
        "step_size": "1/10",
        "evidence": [
            {
                "observation_id": "o1",
                "quality": "1",
                "weight": "2",
                "prediction": "1/2",
                "prediction_derivative": "1",
            },
            {
                "observation_id": "o2",
                "quality": "1",
                "weight": "3",
                "prediction": "1/3",
                "prediction_derivative": "2",
            },
        ],
        "labels": {"o1": "1", "o2": "0"},
    }
    job.update(overrides)
    return job


class RationalBatchTests(unittest.TestCase):
    def test_exact_weighted_mse_gradient_and_one_step(self):
        result = compute_job(math_job())
        self.assertEqual(result["total_weight"], Fraction(5))
        self.assertEqual(result["loss"], Fraction(1, 6))
        self.assertEqual(result["weighted_mean_squared_error"], Fraction(1, 6))
        self.assertEqual(result["gradient"], Fraction(2, 5))
        self.assertEqual(result["pre_clipping_gradient"], Fraction(2, 5))
        self.assertEqual(result["batch_gradient"], Fraction(2, 5))
        self.assertEqual(result["update_delta"], Fraction(-1, 25))
        self.assertEqual(result["unclipped_trainable_prior"], Fraction(23, 50))
        self.assertEqual(result["trainable_prior"], Fraction(23, 50))
        self.assertEqual(result["new_prior"], {"theta": Fraction(23, 50), "frozen": Fraction(1, 3)})
        self.assertFalse(result["parameter_clipped_to_bounds"])
        self.assertEqual([row["observation_id"] for row in result["samples"]], ["o1", "o2"])
        self.assertEqual(result["weights"], {"o1": Fraction(2), "o2": Fraction(3)})
        self.assertEqual(result["predictions"], {"o1": Fraction(1, 2), "o2": Fraction(1, 3)})

    def test_zero_quality_and_missing_label_are_distinct_and_empty_keeps_old_prior(self):
        job = math_job(
            training_version="tv-empty",
            prior={"theta": "1", "frozen": "1/3"},
            evidence=[
                {"observation_id": "zero", "quality": "0", "weight": "9", "prediction": None},
                {"observation_id": "missing", "quality": "2/5", "weight": "1",
                 "prediction": "1/4", "prediction_derivative": "0"},
            ],
            labels={"zero": "1"},
        )
        result = compute_job(job)
        self.assertEqual(result["status"], "empty_training_set")
        self.assertTrue(result["empty_training_set"])
        self.assertEqual(result["zero_quality_count"], 1)
        self.assertEqual(result["missing_label_count"], 1)
        self.assertEqual(result["sample_count"], 0)
        self.assertEqual(result["samples"], [])
        self.assertEqual(result["gradient"], Fraction(0))
        self.assertEqual(result["loss"], Fraction(0))
        self.assertEqual(result["new_prior"]["theta"], Fraction(1))
        self.assertEqual(result["new_prior"]["frozen"], Fraction(1, 3))
        self.assertFalse(result["parameter_clipped_to_bounds"])
        self.assertEqual(result["predictions"], {"missing": Fraction(1, 4)})
        reasons = {row["observation_id"]: row["exclusion_reason"] for row in result["sample_results"]}
        self.assertEqual(reasons, {"zero": "zero_quality", "missing": "missing_label"})
        counted = {row["observation_id"]: row["counted_weight"] for row in result["sample_results"]}
        self.assertEqual(counted, {"zero": None, "missing": None})

    def test_boundary_prior_is_clamped_after_nonempty_step(self):
        job = math_job(
            training_version="tv-boundary",
            prior={"theta": "0"},
            step_size="1/10",
            evidence=[
                {"observation_id": "edge", "quality": "1", "weight": "1",
                 "prediction": "0", "prediction_derivative": "0"}
            ],
            labels={"edge": "0"},
        )
        result = compute_job(job)
        self.assertEqual(result["gradient"], Fraction(0))
        self.assertEqual(result["unclipped_trainable_prior"], Fraction(0))
        self.assertEqual(result["trainable_prior"], Fraction(1, 100))
        self.assertTrue(result["parameter_clipped_to_bounds"])
        self.assertEqual(result["new_prior"]["theta"], Fraction(1, 100))

    def test_shard_order_and_old_label_reports_are_invariant(self):
        evidence_a = [
            {"observation_id": "o1", "quality": "1", "weight": "2",
             "prediction": "1/2", "prediction_derivative": "1"},
            {"observation_id": "o2", "quality": "1", "weight": "3",
             "prediction": "1/3", "prediction_derivative": "2"},
        ]
        evidence_b = [
            {"observation_id": "o3", "quality": "1", "weight": "1",
             "prediction": "1", "prediction_derivative": "0"}
        ]
        job_a = {
            "training_version": "tv-replay",
            "label_version": "lv2",
            "prior": {"theta": "1/2"},
            "trainable_variable": "theta",
            "step_size": "1/10",
            "evidence_shards": [
                {"shard_id": "e-a", "records": evidence_a},
                {"shard_id": "e-b", "records": evidence_b},
            ],
            "label_shards": [
                {"shard_id": "l-a", "label_version": "lv2", "reports": [
                    {"observation_id": "o1", "operation": "correct", "label": "0", "revision": 2},
                    {"observation_id": "o2", "operation": "withdraw", "revision": 2},
                    {"observation_id": "o2", "operation": "label", "label": "1", "revision": 1},
                ]},
                {"shard_id": "l-b", "reports": [
                    {"observation_id": "o3", "label": "1", "revision": 1},
                    {"observation_id": "o1", "label": "1", "revision": 1},
                ]},
            ],
        }
        job_b = {
            "training_version": "tv-replay",
            "label_version": "lv2",
            "prior": {"theta": "1/2"},
            "trainable_variable": "theta",
            "step_size": "1/10",
            "evidence_shards": [
                {"shard_id": "e-b", "records": list(reversed(evidence_b))},
                {"shard_id": "e-a", "records": list(reversed(evidence_a))},
            ],
            "label_shards": [
                {"shard_id": "l-b", "reports": [
                    {"observation_id": "o1", "label": "1", "revision": 1},
                    {"observation_id": "o3", "label": "1", "revision": 1},
                ]},
                {"shard_id": "l-a", "label_version": "lv2", "reports": [
                    {"observation_id": "o2", "operation": "label", "label": "1", "revision": 1},
                    {"observation_id": "o2", "operation": "withdraw", "revision": 2},
                    {"observation_id": "o1", "operation": "correct", "label": "0", "revision": 2},
                ]},
            ],
        }
        result_a = compute_job(job_a)
        result_b = compute_job(job_b)
        self.assertEqual(result_a, result_b)
        self.assertEqual([s["observation_id"] for s in result_a["samples"]], ["o1", "o3"])
        self.assertEqual(result_a["withdrawn_label_count"], 1)
        self.assertEqual(result_a["stale_label_reports_ignored"], 2)
        states, stale, version = reconcile_labels(job_a)
        self.assertFalse(states["o2"]["active"])
        self.assertEqual(states["o1"]["value"], Fraction(0))
        self.assertEqual(version, "lv2")

    def test_publication_once_conflict_and_missing_shard_keep_original(self):
        ledger = PublicationLedger()
        job = math_job(training_version="tv-publish")
        first = submit_job(job, ledger)
        self.assertEqual(first["status"], "published")
        self.assertTrue(first["published"])
        same_reordered = dict(job)
        same_reordered["evidence"] = list(reversed(job["evidence"]))
        second = submit_job(same_reordered, ledger)
        self.assertEqual(second["status"], "already_published")
        self.assertFalse(second["published"])
        conflict = json.loads(json.dumps(job))
        conflict["step_size"] = "1/2"
        conflict_receipt = submit_job(conflict, ledger)
        self.assertEqual(conflict_receipt["status"], "version_conflict")
        self.assertTrue(conflict_receipt["retained_published_result"])
        stored = ledger.get("tv-publish")
        self.assertEqual(stored["digest"], first["digest"])
        self.assertEqual(stored["result"]["gradient"], Fraction(2, 5))
        missing = dict(job)
        missing["expected_evidence_shards"] = ["does-not-exist"]
        missing_receipt = submit_job(missing, ledger)
        self.assertEqual(missing_receipt["status"], "missing_shards")
        self.assertTrue(missing_receipt["retained_published_result"])
        self.assertEqual(
            missing_receipt["result"]["result_digest"],
            first["result"]["result_digest"],
        )

    def test_ledger_file_reload_and_stale_withdrawal_registry_semantics(self):
        with TemporaryDirectory() as directory:
            ledger_path = Path(directory) / "ledger.json"
            ledger = PublicationLedger(ledger_path)
            submit_job(math_job(training_version="tv-file"), ledger)
            reloaded = PublicationLedger(ledger_path)
            self.assertIsNotNone(reloaded.get("tv-file"))
            again = submit_job(math_job(training_version="tv-file"), reloaded)
            self.assertEqual(again["status"], "already_published")

        events = [
            {"observation_id": "o", "operation": "withdraw", "revision": 3},
            {"observation_id": "o", "operation": "label", "label": "1", "revision": 1},
            {"observation_id": "o", "operation": "correct", "label": "0", "revision": 4},
        ]
        states, stale, _ = reconcile_labels({"label_shards": [{"reports": events}]})
        self.assertEqual(states["o"]["value"], Fraction(0))
        self.assertTrue(states["o"]["active"])
        self.assertGreaterEqual(stale, 1)

    def test_stateful_label_registry_ignores_late_old_reports(self):
        registry = LabelRegistry()
        self.assertEqual(
            registry.ingest_records([
                {"observation_id": "o", "label": "1", "revision": 1},
                {"observation_id": "o", "operation": "withdraw", "revision": 2},
            ]),
            ["accepted", "updated"],
        )
        self.assertEqual(registry.active_labels(), {})
        outcomes = registry.ingest_records([
            {"observation_id": "o", "label": "1", "revision": 1},
            {"observation_id": "o", "operation": "correct", "label": "0", "revision": 3},
            {"observation_id": "o", "operation": "withdraw", "revision": 2},
        ])
        self.assertEqual(outcomes, ["stale_ignored", "updated", "stale_ignored"])
        self.assertEqual(registry.active_labels(), {"o": Fraction(0)})
        self.assertEqual(registry.stale_reports_ignored, 2)

    def test_boolean_conditional_packet_matches_complete_batch_and_shards(self):
        spec = {
            "rule_version": "rule-demo",
            "prior_version": "old-prior",
            "trainable_variable": "a",
            "order": ["a", "b", "c"],
            "clauses": [[["a", True], ["b", True]], [["a", False], ["c", True]]],
            "prior": {"a": "1/2", "b": "1/3", "c": "1/4"},
            "observations": [
                {"observation_id": "b", "evidence": {"b": True}},
                {"observation_id": "c", "evidence": {"c": True}},
                {"observation_id": "at", "evidence": {"a": True}},
            ],
        }
        packet = build_evidence_packet(spec)
        by_id = {record["observation_id"]: record for record in packet["records"]}
        self.assertEqual(by_id["b"]["quality"], "1/3")
        self.assertEqual(by_id["b"]["prediction"], "5/8")
        self.assertEqual(by_id["b"]["prediction_derivative"], "-3/4")
        self.assertEqual(by_id["c"]["prediction"], "2/3")
        self.assertEqual(by_id["c"]["prediction_derivative"], "2/3")
        self.assertEqual(by_id["at"]["prediction"], "1/4")
        self.assertEqual(by_id["at"]["prediction_derivative"], "0")

        job_full = {
            "training_version": "tv-boolean",
            "rule_version": "rule-demo",
            "prior_version": "old-prior",
            "label_version": "lv-boolean",
            "prior": spec["prior"],
            "trainable_variable": "a",
            "step_size": "1/10",
            "evidence": packet["records"],
            "labels": {"b": "1", "c": "0"},
        }
        result = compute_job(job_full)
        self.assertEqual(result["loss"], Fraction(13, 48))
        self.assertEqual(result["gradient"], Fraction(59, 84))
        self.assertEqual(result["trainable_prior"], Fraction(361, 840))
        self.assertEqual(result["predictions"]["at"], Fraction(1, 4))
        self.assertEqual([s["observation_id"] for s in result["samples"]], ["b", "c"])

        sharded = {
            **job_full,
            "evidence": None,
            "evidence_shards": [
                {"shard_id": "c-shard", "records": [by_id["c"], by_id["at"]]},
                {"shard_id": "b-shard", "records": [by_id["b"]]},
            ],
            "labels": {"c": "0", "b": "1"},
        }
        sharded.pop("evidence")
        self.assertEqual(compute_job(sharded), result)

    def test_zero_quality_boolean_packet_at_boundary_preserves_old_prior_when_empty(self):
        spec = {
            "trainable_variable": "a",
            "order": ["a"],
            "clauses": [[["a", True]]],
            "prior": {"a": "0"},
            "observations": [{"observation_id": "bad", "evidence": {"a": True}}],
        }
        packet = build_evidence_packet(spec)
        self.assertEqual(packet["records"][0]["quality"], "0")
        job = {
            "training_version": "tv-zero-boundary",
            "prior": spec["prior"],
            "trainable_variable": "a",
            "step_size": "1/10",
            "evidence": packet["records"],
            "labels": {"bad": "1"},
        }
        result = compute_job(job)
        self.assertEqual(result["zero_quality_count"], 1)
        self.assertEqual(result["sample_count"], 0)
        self.assertEqual(result["new_prior"]["a"], Fraction(0))

    def test_cli_directory_package_and_ledger_idempotency(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "evidence").mkdir()
            (root / "labels").mkdir()
            (root / "evidence" / "e1.json").write_text(json.dumps([
                {"observation_id": "o1", "quality": "1", "weight": "2",
                 "prediction": "1/2", "prediction_derivative": "1"},
                {"observation_id": "o2", "quality": "1", "weight": "3",
                 "prediction": "1/3", "prediction_derivative": "2"},
            ]), encoding="utf-8")
            (root / "labels" / "l1.json").write_text(json.dumps({"o1": "1", "o2": "0"}), encoding="utf-8")
            job_path = root / "job.json"
            job_path.write_text(json.dumps({
                "training_version": "tv-cli",
                "prior": {"theta": "1/2"},
                "trainable_variable": "theta",
                "step_size": "1/10",
                "expected_evidence_shards": ["e1"],
                "expected_label_shards": ["l1"],
            }), encoding="utf-8")
            loaded = load_job_path(job_path)
            self.assertEqual(len(loaded["evidence_shards"]), 1)
            ledger_path = root / "ledger.json"
            output_path = root / "out.json"
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = batch_cli_main([
                    "train-batch", "--job", str(job_path),
                    "--ledger", str(ledger_path), "--output", str(output_path),
                ])
            self.assertEqual(code, 0)
            first = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(first["status"], "published")
            self.assertEqual(first["result"]["gradient"], "2/5")
            with contextlib.redirect_stdout(io.StringIO()):
                code = batch_cli_main([
                    "train-batch", "--job", str(job_path), "--ledger", str(ledger_path),
                ])
            self.assertEqual(code, 0)
            ledger_data = json.loads(ledger_path.read_text(encoding="utf-8"))
            self.assertEqual(list(ledger_data["versions"]), ["tv-cli"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

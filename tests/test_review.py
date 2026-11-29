from copy import deepcopy
import importlib
import importlib.util
import json
import subprocess
import sys

from conftest import EXAMPLE, SCRIPTS


def review():
    assert importlib.util.find_spec("review") is not None, "The review command is not implemented"
    return importlib.import_module("review")


def test_shared_rule_blocks_and_narrower_rule_passes(intent, capture):
    result = review().run_review(intent, capture, EXAMPLE, mode="fixture")

    assert result["primary"]["verdict"] == "BLOCK"
    assert result["alternative"]["verdict"] == "PASS"
    assert result["primary"]["unexpected_changes"] == [
        {
            "environment": "lab-protected", "flag": "bulk_export_ui", "profile": "trial-ca",
            "before": False, "after": True,
        }
    ]
    assert result["alternative"]["changes"] == intent["required_changes"]
    assert result["checked_environments"] == ["lab-staging", "lab-protected"]


def test_edit_that_misses_intended_change_is_blocked(intent, capture, tmp_path):
    (tmp_path / "no-change.json").write_text(
        json.dumps(capture["segments"]["201"]["rules"]), encoding="utf-8"
    )
    intent["primary"]["rule_file"] = "no-change.json"
    intent.pop("alternative")

    result = review().run_review(intent, capture, tmp_path, mode="fixture")

    assert result["primary"]["verdict"] == "BLOCK"
    assert result["primary"]["missing_required_changes"] == intent["required_changes"]


def test_missing_optional_segment_leaves_primary_result_intact(intent, capture):
    capture["segments"].pop("202")

    result = review().run_review(intent, capture, EXAMPLE, mode="fixture")

    assert result["primary"]["verdict"] == "BLOCK"
    assert result["alternative"]["verdict"] == "INCONCLUSIVE"


def test_malformed_optional_proposal_leaves_primary_result_intact(intent, capture):
    intent["alternative"]["segment_id"] = "unknown"

    result = review().run_review(intent, capture, EXAMPLE, mode="fixture")

    assert result["primary"]["verdict"] == "BLOCK"
    assert result["alternative"]["verdict"] == "INCONCLUSIVE"


def test_alternative_has_to_belong_to_its_consumer(intent, capture):
    capture["segments"]["202"]["feature"] = 302

    result = review().run_review(intent, capture, EXAMPLE, mode="fixture")

    assert result["primary"]["verdict"] == "BLOCK"
    assert result["alternative"]["verdict"] == "INCONCLUSIVE"
    assert "feature" in result["alternative"]["reason"]


def test_missing_base_flag_is_inconclusive_even_when_cli_lists_consumer(intent, capture):
    document = capture["environments"]["102"]["document"]
    document["feature_states"] = [
        row for row in document["feature_states"] if row["feature"]["name"] != "bulk_export_ui"
    ]

    result = review().run_review(intent, capture, EXAMPLE, mode="fixture")

    assert result["primary"]["verdict"] == "INCONCLUSIVE"
    assert "lab-protected" in result["primary"]["reason"]


def test_invalid_captured_rule_is_inconclusive(intent, capture):
    segments = capture["environments"]["102"]["document"]["project"]["segments"]
    malformed = deepcopy(segments[0])
    malformed.update(id=203, name="bad_regex", feature_states=[])
    malformed["rules"][0]["conditions"][0].update(operator="REGEX", value="[")
    segments.append(malformed)

    result = review().run_review(intent, capture, EXAMPLE, mode="fixture")

    assert result["primary"]["verdict"] == "INCONCLUSIVE"
    assert "lab-protected" in result["primary"]["reason"]


def test_report_binds_capture_intent_and_each_candidate_rule(intent, capture, tmp_path):
    tool = review()
    original = tool.run_review(intent, capture, EXAMPLE, mode="fixture")
    assert original["primary"]["segment_id"] == 201
    assert original["alternative"]["segment_id"] == 202

    (tmp_path / "shared-rule.json").write_text(json.dumps(capture["segments"]["201"]["rules"]), encoding="utf-8")
    (tmp_path / "invoice-only-rule.json").write_bytes((EXAMPLE / "invoice-only-rule.json").read_bytes())
    changed = tool.run_review(intent, capture, tmp_path, mode="fixture")
    assert changed["evidence_fingerprint"] == original["evidence_fingerprint"]
    assert changed["intent_fingerprint"] == original["intent_fingerprint"]
    assert changed["primary"]["rule_fingerprint"] != original["primary"]["rule_fingerprint"]
    assert changed["alternative"]["rule_fingerprint"] == original["alternative"]["rule_fingerprint"]

    intent["profiles"][0]["traits"]["region"] = "test"
    changed_intent = tool.run_review(intent, capture, tmp_path, mode="fixture")
    assert changed_intent["intent_fingerprint"] != original["intent_fingerprint"]


def test_incomplete_capture_doesnt_pass(intent, capture):
    capture["environments"].pop("102")

    result = review().run_review(intent, capture, EXAMPLE, mode="fixture")

    assert result["primary"]["verdict"] == "INCONCLUSIVE"
    assert "lab-protected" in result["primary"]["reason"]
    assert result["alternative"]["verdict"] == "INCONCLUSIVE"


def test_live_drift_invalidates_decision(intent, capture, monkeypatch, tmp_path):
    import copy

    tool = review()
    changed = copy.deepcopy(capture)
    changed["environments"]["102"]["document"]["feature_states"][1]["enabled"] = True
    captures = iter([capture, changed])
    monkeypatch.setattr(tool, "collect", lambda *args, **kwargs: next(captures))

    result = tool.main([
        "--intent", str(EXAMPLE / "intent.json"),
        "--live",
        "--output-dir", str(tmp_path),
    ])
    report = json.loads((tmp_path / "review.json").read_text(encoding="utf-8"))
    assert result == 2
    assert report["primary"]["verdict"] == report["alternative"]["verdict"] == "INCONCLUSIVE"
    assert "changed during review" in report["primary"]["reason"]


def test_fixture_command_saves_both_reports_without_private_data(tmp_path):
    result = subprocess.run(
        [
            sys.executable, str(SCRIPTS / "review.py"), "--intent", str(EXAMPLE / "intent.json"),
            "--capture", str(EXAMPLE / "capture.json"), "--output-dir", str(tmp_path)
        ],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )

    assert result.returncode == 1, result.stderr
    assert "Shared rule: BLOCK" in result.stdout
    assert "Narrower alternative: PASS" in result.stdout
    markdown = (tmp_path / "review.md").read_text(encoding="utf-8")
    report = (tmp_path / "review.json").read_text(encoding="utf-8")
    assert "bulk_export_ui" in markdown
    private_primitives = ("fixture-lab-staging", '"api_key"', '"traits"', '"featurestate_uuid"')
    assert all(content not in report + markdown + result.stdout for content in private_primitives)


def test_malformed_input_saves_inconclusive(tmp_path):
    tool = review()
    malformed = tmp_path / "malformed.json"
    malformed.write_text('{"project_id":', encoding="utf-8")

    code = tool.main([
        "--intent", str(malformed), "--capture", str(EXAMPLE / "capture.json"),
        "--output-dir", str(tmp_path),
    ])

    assert code == 2
    result = json.loads((tmp_path / "review.json").read_text(encoding="utf-8"))
    assert result["primary"]["verdict"] == "INCONCLUSIVE"
    assert "Intent" in result["primary"]["reason"]


def test_rule_file_cannot_escape_intent_directory(intent, capture, tmp_path):
    outside = tmp_path / "outside.json"
    outside.write_text('{"marker": "outside-file"}', encoding="utf-8")
    project = tmp_path / "project"
    project.mkdir()
    intent["primary"]["rule_file"] = "../outside.json"

    result = review().run_review(intent, capture, project, mode="fixture")

    assert result["primary"]["verdict"] == "INCONCLUSIVE"
    assert "intent directory" in result["primary"]["reason"]
    assert "outside-file" not in json.dumps(result)

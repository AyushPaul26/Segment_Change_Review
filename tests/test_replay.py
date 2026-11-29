import copy
import importlib
import importlib.util
import json

from conftest import EXAMPLE
from collect import CoverageError
import pytest
from review import render_markdown, run_review


def replay():
    assert importlib.util.find_spec("replay") is not None, "Flagsmith replay is not implemented"
    return importlib.import_module("replay")


def rule_file(name):
    return json.loads((EXAMPLE / name).read_text(encoding="utf-8"))


def test_only_selected_rule_changes(capture):
    document = capture["environments"]["101"]["document"]
    original = copy.deepcopy(document)
    candidate = replay().with_candidate_rule(document, 201, rule_file("shared-rule.json"))

    assert document == original
    assert candidate != original
    candidate["project"]["segments"][0]["rules"] = original["project"]["segments"][0]["rules"]
    assert candidate == original


def test_shared_and_scoped_replays_use_real_sdk(intent, capture, monkeypatch):
    def fail_network(*args, **kwargs):
        pytest.fail("Offline replay attempted a network request")

    monkeypatch.setattr("requests.sessions.Session.request", fail_network)

    def changed(rule_name, segment_id):
        changes, _ = replay().evaluate_proposal(capture, segment_id, rule_file(rule_name), intent["profiles"])
        return {
            (row.environment_id, row.flag, row.profile, row.before, row.after)
            for row in changes
        }

    intended = (101, "invoice_preview", "trial-ca", False, True)
    spillover = (102, "bulk_export_ui", "trial-ca", False, True)
    assert changed("shared-rule.json", 201) == {intended, spillover}
    assert changed("invoice-only-rule.json", 202) == {intended}


def test_higher_priority_rule_controls_outcome(intent, capture):
    protected = capture["environments"]["102"]["document"]
    early_access, _ = protected["project"]["segments"]
    early_access["feature_states"][0]["feature_segment"]["priority"] = 1
    holdback = copy.deepcopy(early_access)
    holdback.update(id=203, name="trial_holdback")
    holdback["rules"][0]["conditions"][0]["value"] = '["trial"]'
    holdback["feature_states"][0].update(
        enabled=False, feature_segment={"priority": 0},
        featurestate_uuid="00000000-0000-4000-8000-000000010205",
    )
    protected["project"]["segments"].append(holdback)

    result = run_review(intent, capture, EXAMPLE, mode="fixture")
    assert result["primary"]["verdict"] == "PASS"
    assert result["primary"]["changes"] == intent["required_changes"]
    assert result["primary"]["masked_overrides"] == [
        {
            "environment": "lab-protected", "flag": "bulk_export_ui", "profile": "trial-ca",
            "before": False, "after": False, "membership_before": False, "membership_after": True,
        }
    ]
    assert "lab-protected / bulk_export_ui / trial-ca: OFF -> OFF" in render_markdown(result)


def test_unsupported_rule_is_not_evaluated(capture):
    candidate = rule_file("shared-rule.json")
    candidate["conditions"][0]["operator"] = "PERCENTAGE_SPLIT"

    with pytest.raises(CoverageError, match="EQUAL or IN"):
        replay().with_candidate_rule(capture["environments"]["101"]["document"], 201, candidate)


def test_replay_detects_disagreement_between_rule_captures(intent, capture):
    capture["environments"]["102"]["document"]["project"]["segments"][0]["rules"][0]["conditions"][0]["value"] = '["trial"]'

    with pytest.raises(CoverageError, match="rules disagree"):
        replay().evaluate_proposal(capture, 201, rule_file("shared-rule.json"), intent["profiles"])

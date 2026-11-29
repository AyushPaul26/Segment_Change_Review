import json
import subprocess
import sys

import pytest

from collect import CoverageError
from conftest import EXAMPLE, SCRIPTS
from review import render_markdown, run_review


@pytest.fixture
def generated_demo():
    return (
        json.loads((EXAMPLE / "generated-intent.json").read_text(encoding="utf-8")),
        json.loads((EXAMPLE / "generated-capture.json").read_text(encoding="utf-8")),
    )


def test_generated_case_finds_exposure_missed_by_the_us_account(generated_demo):
    intent, capture = generated_demo
    assert [profile["id"] for profile in intent["profiles"]] == ["trial-us"]

    result = run_review(intent, capture, EXAMPLE, mode="fixture")

    assert result["profile_coverage"] == {"provided": 1, "generated": 7, "trait_keys": ["plan", "region"]}
    assert len(result["profiles"]) == 8
    assert result["primary"]["verdict"] == "BLOCK"
    witness = result["primary"]["witness_case"]
    assert witness["source"] == "generated"
    assert witness["profile"]["traits"] == {"plan": "trial", "region": "CA"}
    assert result["primary"]["unexpected_changes"] == [witness["change"]]
    assert witness["change"] == {
        "environment": "lab-protected", "flag": "bulk_export_ui", "profile": witness["profile"]["id"],
        "before": False, "after": True,
    }
    assert result["primary"]["masked_overrides"] == [{
        "environment": "lab-protected", "flag": "bulk_export_ui", "profile": "trial-us",
        "before": False, "after": False, "membership_before": False, "membership_after": True,
    }]
    assert result["alternative"]["verdict"] == "PASS"
    assert result["alternative"]["changes"] == [
        {**witness["change"], "environment": "lab-staging", "flag": "invoice_preview"},
        {**witness["change"], "environment": "lab-staging", "flag": "invoice_preview", "profile": "trial-us"},
    ]
    assert "region=CA" in render_markdown(result)


def test_review_of_only_the_us_account_misses_the_exposure(generated_demo):
    intent, capture = generated_demo
    intent.pop("trait_domains")
    for change in intent["allowed_changes"] + intent["required_changes"]:
        change.pop("traits")
        change["profile"] = "trial-us"

    result = run_review(intent, capture, EXAMPLE, mode="fixture")

    assert result["primary"]["verdict"] == "PASS"
    assert result["primary"]["masked_overrides"][0]["profile"] == "trial-us"
    assert result["alternative"]["verdict"] == "PASS"


def test_generation_works_without_any_supplied_profiles(generated_demo):
    intent, capture = generated_demo
    intent.pop("profiles")

    result = run_review(intent, capture, EXAMPLE, mode="fixture")

    assert result["profile_coverage"]["generated"] == 8
    assert result["primary"]["witness_case"]["profile"]["traits"]["region"] == "CA"
    assert result["alternative"]["verdict"] == "PASS"


def test_competing_rule_requires_its_own_trait_domain(generated_demo):
    intent, capture = generated_demo
    intent["trait_domains"].pop("region")
    intent.pop("profiles")

    result = run_review(intent, capture, EXAMPLE, mode="fixture")

    assert result["primary"]["verdict"] == "INCONCLUSIVE"
    assert "lab-protected" in result["primary"]["reason"]
    assert "region" in result["primary"]["reason"]
    assert result["alternative"]["verdict"] == "PASS"


def test_uncovered_competing_operator_only_blocks_affected_proposal(generated_demo):
    intent, capture = generated_demo
    holdback = capture["environments"]["102"]["document"]["project"]["segments"][-1]
    holdback["rules"][0]["conditions"][1].update(operator="REGEX", value="^US$")

    result = run_review(intent, capture, EXAMPLE, mode="fixture")

    assert result["primary"]["verdict"] == "INCONCLUSIVE"
    assert "lab-protected" in result["primary"]["reason"]
    assert "categorical" in result["primary"]["reason"]
    assert result["alternative"]["verdict"] == "PASS"


def test_identity_override_on_affected_flag_is_outside_generated_coverage(generated_demo):
    intent, capture = generated_demo
    document = capture["environments"]["102"]["document"]
    export = next(state for state in document["feature_states"] if state["feature"]["name"] == "bulk_export_ui")
    document["identity_overrides"] = [{"identifier": "private-customer", "identity_features": [export]}]

    result = run_review(intent, capture, EXAMPLE, mode="fixture")

    assert result["primary"]["verdict"] == "INCONCLUSIVE"
    assert "identity override" in result["primary"]["reason"].lower()
    assert "private-customer" not in json.dumps(result)
    assert result["alternative"]["verdict"] == "PASS"


def test_alternative_has_to_serve_every_matching_trial_profile(generated_demo, tmp_path):
    intent, capture = generated_demo
    for proposal in (intent["primary"], intent["alternative"]):
        rule_file = EXAMPLE / proposal["rule_file"]
        rule = json.loads(rule_file.read_text(encoding="utf-8"))
        if proposal is intent["alternative"]:
            rule["conditions"].append({"property": "region", "operator": "EQUAL", "value": "US"})
        (tmp_path / rule_file.name).write_text(json.dumps(rule), encoding="utf-8")

    result = run_review(intent, capture, tmp_path, mode="fixture")

    assert result["alternative"]["verdict"] == "BLOCK"
    missing, = result["alternative"]["missing_required_changes"]
    assert missing["profile"] == result["primary"]["witness_case"]["profile"]["id"]


def test_required_audience_cannot_match_zero_profiles(generated_demo):
    intent, capture = generated_demo
    intent["required_changes"][0]["traits"]["plan"] = "absent-plan"

    with pytest.raises(CoverageError, match="required_changes.*matched no synthetic profiles"):
        run_review(intent, capture, EXAMPLE, mode="fixture")


def test_missing_trait_selector_must_be_declared(generated_demo):
    intent, capture = generated_demo
    for change in intent["allowed_changes"] + intent["required_changes"]:
        change["traits"]["regoin"] = None

    with pytest.raises(CoverageError, match="undeclared trait.*regoin"):
        run_review(intent, capture, EXAMPLE, mode="fixture")


def test_generated_alias_cannot_reassign_an_allowed_change(generated_demo):
    intent, capture = generated_demo
    intent["trait_domains"]["plan"] = ["trial", "paid", "free", None]
    intent["allowed_changes"].append({
        "environment": "lab-protected", "flag": "bulk_export_ui", "profile": "generated-001",
        "before": False, "after": True,
    })

    with pytest.raises(CoverageError, match="profile selector.*supplied profile"):
        run_review(intent, capture, EXAMPLE, mode="fixture")


def test_saved_witness_contains_only_synthetic_profile_fields(generated_demo):
    intent, capture = generated_demo
    intent["profiles"].append({
        "id": "supplied-ca", "traits": {"plan": "trial", "region": "CA"},
        "metadata": "private-input-metadata",
    })

    result = run_review(intent, capture, EXAMPLE, mode="fixture")
    witness = result["primary"]["witness_case"]

    assert witness["source"] == "provided"
    assert set(witness["profile"]) == {"id", "traits"}
    assert "private-input-metadata" not in json.dumps(result)


def test_generation_never_silently_samples_over_the_case_limit(generated_demo):
    intent, capture = generated_demo
    intent["trait_domains"]["region"].extend(str(index) for index in range(15))

    with pytest.raises(CoverageError, match="64"):
        run_review(intent, capture, EXAMPLE, mode="fixture")


def test_cli_writes_replayable_case_without_capture_credentials(tmp_path):
    command = [
        sys.executable, str(SCRIPTS / "review.py"), "--intent", str(EXAMPLE / "generated-intent.json"),
        "--capture", str(EXAMPLE / "generated-capture.json"), "--output-dir", str(tmp_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", check=False)

    assert result.returncode == 1, result.stderr
    assert "7 generated" in result.stdout
    assert "region=CA" in result.stdout
    assert "Narrower alternative: PASS" in result.stdout
    markdown = (tmp_path / "review.md").read_text(encoding="utf-8")
    evidence = (tmp_path / "review.json").read_text(encoding="utf-8")
    assert "region=CA" in markdown
    assert all(secret not in evidence + markdown for secret in ('fixture-lab-staging', '"api_key"', '"featurestate_uuid"'))

    saved_profile = json.loads(evidence)["primary"]["witness_case"]["profile"]
    assert saved_profile["traits"] == {"plan": "trial", "region": "CA"}

    intent = json.loads((EXAMPLE / "generated-intent.json").read_text(encoding="utf-8"))
    capture = json.loads((EXAMPLE / "generated-capture.json").read_text(encoding="utf-8"))
    intent["profiles"].append(saved_profile)
    replayed = run_review(intent, capture, EXAMPLE, mode="fixture")
    assert replayed["primary"]["witness_case"]["source"] == "provided"
    assert replayed["primary"]["witness_case"]["profile"] == saved_profile

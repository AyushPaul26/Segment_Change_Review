import importlib
import importlib.util

import pytest


def collector():
    assert importlib.util.find_spec("collect") is not None, "Flagsmith collector is not implemented"
    return importlib.import_module("collect")


def fake_cli(capture, calls):
    def read(operation, *, segment_id=None, environment_key=None):
        calls.append((operation, segment_id, environment_key))
        if operation == "version":
            return "flagsmith version v2.0.0"
        if operation == "project":
            return {"id": capture["project_id"]}
        if operation == "environments":
            return [
                {"id": env["document"]["id"], "api_key": env["document"]["api_key"]}
                for env in capture["environments"].values()
            ]
        if operation == "segment":
            return capture["segments"][str(segment_id)]
        if operation == "segment-details":
            segment = capture["segments"][str(segment_id)]
            return {"id": segment["id"], "feature": segment.get("feature"), "cohort": None}
        environment = next(
            env for env in capture["environments"].values()
            if env["document"]["api_key"] == environment_key
        )
        if operation == "consumers":
            return [{"feature": name} for name in environment["consumers"][str(segment_id)]]
        assert operation == "document", operation
        return environment["document"]

    return read


def test_shared_segment_has_two_consumers(intent, capture):
    calls = []
    observed = collector().collect(intent, read=fake_cli(capture, calls))

    assert observed["project_id"] == 42
    assert observed["environments"]["101"]["consumers"]["201"] == ["invoice_preview"]
    assert observed["environments"]["102"]["consumers"]["201"] == ["bulk_export_ui"]
    assert [operation for operation, *_ in calls].count("document") == 2


def test_malformed_optional_proposal_does_not_erase_primary_collection(intent, capture):
    intent["alternative"] = {}
    calls = []

    observed = collector().collect(intent, read=fake_cli(capture, calls))

    assert list(observed["segments"]) == ["201"]
    assert observed["environments"]["102"]["consumers"]["201"] == ["bulk_export_ui"]


def test_missing_environment_is_inconclusive(intent, capture):
    capture["environments"].pop("102")
    calls = []

    with pytest.raises(collector().CoverageError, match="lab-protected"):
        collector().collect(intent, read=fake_cli(capture, calls))

    assert all(operation != "document" for operation, *_ in calls)


def test_unexpected_environment_is_inconclusive(intent, capture):
    intent["environments"].pop()

    with pytest.raises(collector().CoverageError, match="unlisted environment"):
        collector().collect(intent, read=fake_cli(capture, []))


def test_consumer_inventory_must_match_the_document(intent, capture):
    capture["environments"]["102"]["consumers"]["201"] = []

    with pytest.raises(collector().CoverageError, match="lab-protected"):
        collector().collect(intent, read=fake_cli(capture, []))

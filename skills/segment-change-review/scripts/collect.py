"""Collect and verify Flagsmith management reads without exposing raw CLI output."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit


CLI_VERSION = "v2.0.0"


class CoverageError(ValueError):
    """The available evidence does not cover the requested review."""


def api_origin(value):
    try:
        url = urlsplit(value)
        port = url.port
    except (AttributeError, ValueError, TypeError):
        raise CoverageError("Set api_origin to a Flagsmith API origin.") from None
    loopback = url.hostname in {"localhost", "127.0.0.1", "::1"}
    if (
        not url.hostname
        or url.scheme not in ({"http", "https"} if loopback else {"https"})
        or url.username is not None
        or url.password is not None
        or url.query
        or url.fragment
        or url.path not in {"", "/"}
        or port == 0
        or any(char.isspace() for char in value)
        or "\\" in value
    ):
        raise CoverageError("Use a Flagsmith HTTPS origin, or HTTP on the local lab.")
    return url.geturl().rstrip("/")


def _object(value, message):
    if not isinstance(value, dict):
        raise CoverageError(message)
    return value


def _positive_id(value):
    return type(value) is int and value > 0


def _read_cli(binary, origin, project_id, cwd, operation, *, segment_id=None, environment_key=None):
    if operation == "version":
        args = [binary, "--version"]
    else:
        args = [binary, "--no-input", "--api-url", origin, "--project", str(project_id), "--json"]
        if operation == "project":
            args += ["project", "get", str(project_id)]
        elif operation == "environments":
            args += ["environment", "list"]
        elif operation == "segment" and _positive_id(segment_id):
            args += ["segment", "get", str(segment_id)]
        elif operation == "segment-details" and _positive_id(segment_id):
            path = f"api/v1/projects/{project_id}/segments/{segment_id}/"
            args += ["api", path, "--method", "GET"]
        elif operation == "consumers" and _positive_id(segment_id) and environment_key:
            args += [f"--environment={environment_key}", "flag", "list", "--segment", str(segment_id)]
        elif operation == "document" and environment_key and not environment_key.startswith("-"):
            args += ["environment", "document", environment_key]
        else:
            raise CoverageError("Unrecognized Flagsmith CLI read operation.")

    # Keep credential variables. Resolve the scope explicitly from the intent.
    env = {
        k: v for k, v in os.environ.items()
        if not k.upper().startswith("FLAGSMITH_")
        or k.upper() in {"FLAGSMITH_API_KEY", "FLAGSMITH_ACCESS_TOKEN"}
        or k.upper().startswith(("FLAGSMITH_API_KEY_", "FLAGSMITH_ACCESS_TOKEN_"))
    }

    try:
        completed = subprocess.run(
            args, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True,
            encoding="utf-8", errors="strict", timeout=35, check=False,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        raise CoverageError(f"Flagsmith CLI {operation} could not complete.") from None
    if completed.returncode:
        raise CoverageError(f"Flagsmith CLI {operation} failed (exit {completed.returncode}).")
    if operation == "version":
        return completed.stdout.strip()
    try:
        return json.loads(completed.stdout)
    except ValueError:
        raise CoverageError(f"Flagsmith CLI {operation} did not return valid JSON.") from None


def segment_from_document(document, segment_id):
    project = _object(document.get("project"), "Environment document has no project.")
    segments = project.get("segments")
    if not isinstance(segments, list) or any(not isinstance(row, dict) for row in segments):
        raise CoverageError("Invalid segment inventory in the environment document.")
    matches = [row for row in segments if row.get("id") == segment_id]
    if len(matches) > 1:
        raise CoverageError("Duplicate segment ID in the environment document.")
    return matches[0] if matches else None


def _document_consumers(document, segment_id):
    segment = segment_from_document(document, segment_id)
    if segment is None:
        return set()
    states = segment.get("feature_states", [])
    if not isinstance(states, list):
        raise CoverageError("Invalid segment overrides in the environment document.")
    try:
        names = [state["feature"]["name"] for state in states]
    except (KeyError, TypeError):
        raise CoverageError("Invalid feature in segment overrides.") from None
    if any(not isinstance(name, str) or not name for name in names) or len(set(names)) != len(names):
        raise CoverageError("Invalid or duplicate feature in segment overrides.")
    return set(names)


def _expected_environments(intent, actual):
    expected = {str(row["id"]): row["alias"] for row in intent["environments"]}
    missing = sorted(expected.keys() - actual.keys())
    if missing:
        raise CoverageError("Missing expected environment(s): " + ", ".join(expected[key] for key in missing) + ".")
    if actual.keys() - expected.keys():
        raise CoverageError("Project contains an unlisted environment. Refresh the expected inventory.")
    return expected


def consumer_inventory(intent, capture, segment_id):
    """Check both views of active direct overrides, separately for each environment."""
    if capture.get("schema_version") != 1 or capture.get("project_id") != intent["project_id"]:
        raise CoverageError("Capture version or project does not match the intent.")
    environments = _object(capture.get("environments"), "Capture has no environment inventory.")
    expected = _expected_environments(intent, environments)
    segments = _object(capture.get("segments"), "Capture has no segment inventory.")
    key = str(segment_id)
    if key not in segments:
        raise CoverageError("The selected segment was unavailable in this capture.")
    segment = _object(segments[key], "Invalid selected segment.")
    if segment.get("id") != segment_id:
        raise CoverageError("Selected segment ID does not match the capture.")

    consumers = {}
    for env_id, alias in expected.items():
        env = _object(environments[env_id], f"{alias}: invalid capture.")
        document = _object(env.get("document"), f"{alias}: missing environment document.")
        project = _object(document.get("project"), f"{alias}: document has no project.")
        if document.get("id") != int(env_id) or project.get("id") != intent["project_id"]:
            raise CoverageError(f"{alias}: document is from a different environment or project.")
        by_segment = _object(env.get("consumers"), f"{alias}: missing CLI consumer inventory.")
        names = by_segment.get(key)
        if (
            not isinstance(names, list)
            or any(not isinstance(name, str) or not name for name in names)
            or len(set(names)) != len(names)
        ):
            raise CoverageError(f"{alias}: invalid CLI consumer inventory.")
        if set(names) != _document_consumers(document, segment_id):
            raise CoverageError(f"{alias}: CLI consumers and environment document disagree.")
        consumers[alias] = sorted(names)
    return consumers


def _collect(intent, read):
    version = read("version").removeprefix("flagsmith version ").strip()
    if version != CLI_VERSION:
        raise CoverageError(f"This reviewer requires Flagsmith CLI {CLI_VERSION}.")
    project = _object(read("project"), "Invalid Flagsmith project response.")
    if project.get("id") != intent["project_id"]:
        raise CoverageError("Flagsmith project does not match the intent.")

    inventory = read("environments")
    if not isinstance(inventory, list):
        raise CoverageError("Invalid Flagsmith environment list.")
    visible = {}
    for row in inventory:
        if not isinstance(row, dict) or not _positive_id(row.get("id")) or str(row["id"]) in visible:
            raise CoverageError("Invalid or duplicate Flagsmith environment ID.")
        visible[str(row["id"])] = row
    expected = _expected_environments(intent, visible)

    primary = intent["primary"]["segment_id"]
    segment_ids = [primary]
    alternative = intent.get("alternative")
    if isinstance(alternative, dict):
        secondary = alternative.get("segment_id")
        if _positive_id(secondary) and secondary != primary:
            segment_ids.append(secondary)

    segments = {}
    for segment_id in segment_ids:
        try:
            segment = _object(read("segment", segment_id=segment_id), "Invalid segment response.")
            details = _object(read("segment-details", segment_id=segment_id), "Invalid segment metadata.")
            if segment.get("id") != segment_id or details.get("id") != segment_id:
                raise CoverageError("Flagsmith returned a different segment.")
            if details.get("cohort") or details.get("is_system") or details.get("system"):
                raise CoverageError("Review requires a direct, user-managed segment.")
            segments[str(segment_id)] = segment
        except CoverageError:
            if segment_id == primary:
                raise

    environments = {}
    for env_id, alias in expected.items():
        env_key = visible[env_id].get("api_key")
        if not isinstance(env_key, str) or not env_key or env_key.startswith("-"):
            raise CoverageError(f"{alias}: no usable environment key in CLI inventory.")
        try:
            document = _object(read("document", environment_key=env_key), "Invalid environment document.")
            if document.get("api_key") != env_key:
                raise CoverageError("Environment document key does not match the inventory.")
            consumers = {}
            for segment_key in segments:
                try:
                    rows = read("consumers", segment_id=int(segment_key), environment_key=env_key)
                    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                        raise CoverageError("Invalid consumer response.")
                    names = [row.get("feature") for row in rows]
                    if any(not isinstance(name, str) for name in names):
                        raise CoverageError("Invalid consumer feature name.")
                    consumers[segment_key] = sorted(names)
                except CoverageError:
                    if int(segment_key) == primary:
                        raise
            environments[env_id] = {"document": document, "consumers": consumers}
        except CoverageError as exc:
            raise CoverageError(f"{alias}: {exc}") from None

    capture = {
        "schema_version": 1,
        "project_id": project["id"],
        "segments": segments,
        "environments": environments,
        "cli_version": version,
    }
    consumer_inventory(intent, capture, primary)
    return capture


def collect(intent, *, executable="flagsmith", read=None):
    """Return a private capture. A read adapter can be supplied for fixture tests."""
    if read is not None:
        return _collect(intent, read)
    origin = api_origin(intent["api_origin"])
    location = shutil.which(executable)
    if not location:
        raise CoverageError("Flagsmith CLI is missing. Install v2.0.0 or pass --flagsmith.")
    binary = str(Path(location).resolve())
    with tempfile.TemporaryDirectory(prefix="segment-review-cli-") as cwd:
        def read(operation, **options):
            return _read_cli(binary, origin, intent["project_id"], cwd, operation, **options)

        return _collect(intent, read)


def fingerprint(capture):
    """Fingerprint private evidence without including its sensitive contents in a report."""
    try:
        canonical = json.dumps(capture, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError):
        raise CoverageError("Capture is not valid finite JSON.") from None
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

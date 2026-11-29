"""Opt-in contract test using the pinned binary and a synthetic local management API."""

from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from conftest import EXAMPLE
import pytest

from collect import collect
from review import run_review


def management_fixture(capture):
    environments = {}
    for key, env in capture["environments"].items():
        client_key = f"FixtureEnvironment{key}A"
        env["document"]["api_key"] = client_key
        environments[client_key] = env

    def respond(path, query):
        if path == "/api/v1/projects/42/":
            return {"id": 42, "name": "Synthetic lab"}
        if path == "/api/v1/environments/":
            assert query["project"] == ["42"]
            return [
                dict(id=env["document"]["id"], name=env["document"]["name"], api_key=key, project=42)
                for key, env in environments.items()
            ]
        if path.startswith("/api/v1/environments/"):
            _, _, _, key, *rest = path.strip("/").split("/")
            env = environments[key]
            if rest == ["document"]:
                return env["document"]
            return dict(id=env["document"]["id"], name=env["document"]["name"], api_key=key, project=42)
        if path.startswith("/api/v1/projects/42/segments/"):
            segment = deepcopy(capture["segments"][path.rstrip("/").rsplit("/", 1)[-1]])
            rule = segment["rules"]
            for condition in rule["conditions"]:
                if condition["operator"] == "IN":
                    condition["value"] = json.dumps(condition["value"])
            segment["rules"] = [rule]
            segment["cohort"] = None
            return segment
        if path == "/api/v1/projects/42/features/":
            env_id, segment_id = query["environment"][0], query["segment"][0]
            env = capture["environments"][env_id]
            names = env["consumers"][segment_id]
            return [
                dict(
                    id=state["feature"]["id"], name=state["feature"]["name"], type="STANDARD",
                    segment_feature_state={"enabled": True},
                )
                for state in env["document"]["feature_states"] if state["feature"]["name"] in names
            ]
        if path == "/api/v1/features/feature-segments/":
            env_id, feature_id = query["environment"][0], int(query["feature"][0])
            rows = []
            for segment in capture["environments"][env_id]["document"]["project"]["segments"]:
                for state in segment["feature_states"]:
                    if state["feature"]["id"] == feature_id:
                        rows.append(dict(
                            id=segment["id"] + 100, segment=segment["id"], segment_name=segment["name"],
                            priority=state["feature_segment"]["priority"],
                        ))
            return rows
        raise AssertionError(f"Unexpected request path {path}")

    return respond


def test_native_cli_collection_is_read_only(intent, capture, monkeypatch):
    executable = os.environ.get("SEGMENT_REVIEW_TEST_CLI")
    if not executable:
        pytest.skip("Set SEGMENT_REVIEW_TEST_CLI to the Flagsmith v2.0.0 binary.")
    respond = management_fixture(capture)
    requests = []
    failures = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            target = urlsplit(self.path)
            requests.append((self.command, target.path))
            try:
                payload = respond(target.path, parse_qs(target.query))
            except (AssertionError, KeyError, ValueError) as error:
                failures.append(str(error))
                self.send_error(404)
                return
            body = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

        def do_POST(self):
            requests.append((self.command, self.path))
            self.send_error(405)

        do_PUT = do_PATCH = do_DELETE = do_POST

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    server_thread = Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    try:
        monkeypatch.setenv(f"FLAGSMITH_API_KEY_127_0_0_1_{port}", "fixture1.0123456789abcdefABCDEF01234567")
        intent["api_origin"] = f"http://127.0.0.1:{port}"
        try:
            live = collect(intent, executable=executable)
        except ValueError as exc:
            pytest.fail(f"{exc} Request paths: {requests}. Fixture errors: {failures}")
        result = run_review(intent, live, EXAMPLE, mode="live")

        assert result["primary"]["verdict"] == "BLOCK", result["primary"]["reason"]
        assert result["alternative"]["verdict"] == "PASS", result["alternative"]["reason"]
        assert requests and all(method == "GET" for method, _ in requests)
        assert sum(path.endswith("/document/") for _, path in requests) == 2
        assert not failures
    finally:
        server.shutdown()
        server_thread.join(timeout=5)
        server.server_close()

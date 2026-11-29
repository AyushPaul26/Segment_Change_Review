"""Compare native SDK API results with offline SDK results in the disposable demo lab."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from flagsmith import Flagsmith
from flagsmith.offline_handlers import LocalFileHandler


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills" / "segment-change-review" / "scripts"))
from collect import collect  # noqa: E402
from profiles import generate_profiles  # noqa: E402


ORIGIN = "http://127.0.0.1:38080"
DEMO_TARGETS = {
    "lab-staging": "invoice_preview",
    "lab-protected": "bulk_export_ui",
}
DEMO_FLAGS = set(DEMO_TARGETS.values())


def cli_values(binary, state, environment, profile):
    arguments = [
        binary, "--no-input", "--api-url", ORIGIN, "--sdk-api-url", ORIGIN,
        "--project", str(state["project_id"]), "--environment", environment["key"],
        "evaluate", "--identity", profile["id"], "--json",
    ]
    for name, value in profile["traits"].items():
        arguments += ["--trait", f"{name}={value}"]

    # The pinned CLI gives credential environment variables precedence over -e.
    sandbox_env = {key: value for key, value in os.environ.items() if not key.startswith("FLAGSMITH_")}
    result = subprocess.run(
        arguments, env=sandbox_env, capture_output=True, encoding="utf-8", timeout=30, check=False
    )
    if result.returncode:
        raise RuntimeError(f"Pinned CLI SDK evaluation failed in {environment['alias']}.")
    rows = json.loads(result.stdout)["flags"]
    if any(type(row["enabled"]) is not bool for row in rows.values()):
        raise RuntimeError(f"Pinned CLI returned a non-Boolean result in {environment['alias']}.")
    return {name: row["enabled"] for name, row in rows.items()}


def expected_outcome(phase, alias, flag, profile):
    if flag != DEMO_TARGETS[alias]:
        return False
    plan = profile["traits"].get("plan")
    if plan != "trial":
        return plan == "paid"
    if alias == "lab-staging":
        return phase in {"shared", "alternative"}
    return phase == "shared" and profile["traits"].get("region") != "US"


def verify(state, intent, binary, phase):
    if state.get("api_origin") != ORIGIN or intent.get("api_origin") != ORIGIN:
        raise ValueError("The parity check runs only on the disposable localhost lab.")
    if state["project_id"] != intent["project_id"]:
        raise ValueError("The lab state and intent project must match.")
    sdk_key_name = "FLAGSMITH_API_KEY_127_0_0_1_38080"
    old_key = os.environ.get(sdk_key_name)
    os.environ[sdk_key_name] = state["management_key"]
    try:
        capture = collect(intent, executable=binary)
    finally:
        if old_key is None:
            del os.environ[sdk_key_name]
        else:
            os.environ[sdk_key_name] = old_key

    profiles = intent.get("profiles", [])
    if "trait_domains" in intent:
        profiles = generate_profiles(intent["trait_domains"], profiles)
    evidence = []
    with TemporaryDirectory(prefix="segment-review-lab-") as directory:
        for environment in state["environments"]:
            document = capture["environments"][str(environment["id"])]["document"]
            path = Path(directory) / "environment.json"
            path.write_text(json.dumps(document), encoding="utf-8")
            sdk = Flagsmith(offline_mode=True, offline_handler=LocalFileHandler(str(path)))
            for profile in profiles:
                live = cli_values(binary, state, environment, profile)
                offline = {
                    flag.feature_name: flag.enabled
                    for flag in sdk.get_identity_flags(profile["id"], profile["traits"], transient=True).all_flags()
                }
                if live.keys() != DEMO_FLAGS or offline.keys() != DEMO_FLAGS:
                    raise RuntimeError(f"Unexpected flag inventory in {environment['alias']}.")
                for flag in sorted(DEMO_FLAGS):
                    expected = expected_outcome(phase, environment["alias"], flag, profile)
                    evidence.append({
                        "environment": environment["alias"], "profile": profile["id"], "flag": flag,
                        "expected": expected, "live": live[flag], "offline": offline[flag],
                        "matches": live[flag] == offline[flag] == expected,
                    })
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=Path(".segment-review/lab/bootstrap.json"))
    parser.add_argument("--intent", type=Path, default=Path(".segment-review/lab/intent.json"))
    parser.add_argument("--flagsmith", default="flagsmith")
    parser.add_argument("--phase", choices=["baseline", "shared", "alternative"], required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    binary = shutil.which(args.flagsmith)
    if not binary:
        parser.error("Flagsmith CLI not found.")
    state = json.loads(args.state.read_text(encoding="utf-8-sig"))
    intent = json.loads(args.intent.read_text(encoding="utf-8-sig"))
    rows = verify(state, intent, binary, args.phase)
    output = args.output or Path(f".segment-review/lab/parity-{args.phase}.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    matched = sum(row["matches"] for row in rows)
    output.write_text(json.dumps({"phase": args.phase, "matched": matched, "rows": rows}, indent=2) + "\n", encoding="utf-8")
    print(f"{args.phase}: {matched}/{len(rows)} live CLI, offline SDK and expected outcomes match.")
    for row in rows:
        if not row["matches"]:
            print(f"Mismatch: {row['environment']} / {row['flag']} / {row['profile']}")
    return 0 if rows and matched == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())

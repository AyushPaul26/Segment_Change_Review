"""Review a Flagsmith segment change and save a bounded evidence report."""

from __future__ import annotations

import argparse
from html import escape
import json
import math
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

from collect import CoverageError, api_origin, collect, consumer_inventory, fingerprint
from profiles import generate_profiles
from replay import TRAIT_NAME, Change, evaluate_proposal, sdk_versions


LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z")
FLAG_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}\Z")
EXIT_STATUS = {"PASS": 0, "BLOCK": 1, "INCONCLUSIVE": 2}


def _finite_json_constant(_value):
    raise ValueError("Nonfinite number.")


def _read_json(path, label):
    try:
        result = json.loads(path.read_text(encoding="utf-8-sig"), parse_constant=_finite_json_constant)
    except (OSError, UnicodeError, ValueError):
        raise CoverageError(f"{label} could not be read as JSON.") from None
    if not isinstance(result, dict):
        raise CoverageError(f"{label} must be a JSON object.")
    return result


def _id(value):
    return type(value) is int and value > 0


def _label(value):
    return isinstance(value, str) and bool(LABEL.fullmatch(value))


def _flag_name(value):
    return isinstance(value, str) and bool(FLAG_NAME.fullmatch(value))


def _validate_proposal(proposal, label):
    if not isinstance(proposal, dict) or not _id(proposal.get("segment_id")):
        raise CoverageError(f"{label} needs a positive segment_id.")
    path = proposal.get("rule_file")
    if not isinstance(path, str) or not path:
        raise CoverageError(f"{label} needs a rule_file relative to the intent directory.")


def _validate_environments(rows):
    if not isinstance(rows, list) or not rows:
        raise CoverageError("List every expected environment in the intent.")
    if any(
        not isinstance(row, dict) or not _id(row.get("id")) or not _label(row.get("alias"))
        for row in rows
    ):
        raise CoverageError("Each environment needs a positive ID and a safe alias.")
    identifiers = {row["alias"]: row["id"] for row in rows}
    if len(identifiers) != len(rows) or len(set(identifiers.values())) != len(rows):
        raise CoverageError("Environment IDs and aliases must be unique.")
    return identifiers


def _validate_profiles(rows, *, allow_empty=False):
    if not isinstance(rows, list) or (not rows and not allow_empty):
        raise CoverageError("Provide at least one synthetic profile.")
    identifiers = set()
    for row in rows:
        if not isinstance(row, dict) or not _label(row.get("id")) or not isinstance(row.get("traits"), dict):
            raise CoverageError("Each profile needs an alias and a traits object.")
        if row["id"] in identifiers:
            raise CoverageError("Synthetic profile aliases must be unique.")
        identifiers.add(row["id"])
        for value in row["traits"].values():
            if value is not None and type(value) not in {str, bool, int, float}:
                raise CoverageError("Profile traits must be JSON scalar values.")
            if type(value) is float and not math.isfinite(value):
                raise CoverageError("Profile traits must use finite numbers.")
    return rows


def _matching_profiles(row, label, profiles, supplied_ids, trait_keys):
    if ("profile" in row) == ("traits" in row):
        raise CoverageError(f"Each change in {label} needs one profile alias or one traits selector.")
    if "profile" in row:
        alias = row["profile"]
        if not _label(alias) or alias not in supplied_ids:
            raise CoverageError(f"A profile selector in {label} must reference a supplied profile.")
        return [alias]

    if trait_keys is None:
        raise CoverageError(f"A traits selector in {label} requires trait_domains.")
    selector = row["traits"]
    if not isinstance(selector, dict) or not selector or any(
        not isinstance(name, str) or not TRAIT_NAME.fullmatch(name)
        or (value is not None and not isinstance(value, str))
        for name, value in selector.items()
    ):
        raise CoverageError(f"A traits selector in {label} must name traits with string or null values.")
    undeclared = sorted(selector.keys() - trait_keys)
    if undeclared:
        raise CoverageError(f"A selector in {label} names an undeclared trait: " + ", ".join(undeclared) + ".")
    matching = [
        profile["id"] for profile in profiles
        if all(profile["traits"].get(name) == value for name, value in selector.items())
    ]
    if not matching:
        raise CoverageError(f"A selector in {label} matched no synthetic profiles.")
    return matching


def _expected_changes(rows, label, environments, profiles, supplied_ids, trait_keys):
    if not isinstance(rows, list) or not rows:
        raise CoverageError(f"{label} must list at least one exact Boolean change.")
    result = set()
    for row in rows:
        if not isinstance(row, dict):
            raise CoverageError(f"Invalid change in {label}.")
        environment, flag = row.get("environment"), row.get("flag")
        before, after = row.get("before"), row.get("after")
        if (
            not _label(environment) or environment not in environments
            or not _flag_name(flag)
            or type(before) is not bool or type(after) is not bool or before == after
        ):
            raise CoverageError(f"{label} must reference a known environment and flag with distinct Boolean outcomes.")
        for profile_id in _matching_profiles(row, label, profiles, supplied_ids, trait_keys):
            change = Change(environments[environment], flag, profile_id, before, after)
            if change in result:
                raise CoverageError(f"Duplicate change in {label}.")
            result.add(change)
    return result


def _validate_intent(intent):
    if intent.get("schema_version") != 1 or not _id(intent.get("project_id")):
        raise CoverageError("Intent requires schema_version 1 and a positive project_id.")
    api_origin(intent.get("api_origin"))
    _validate_proposal(intent.get("primary"), "Primary proposal")
    environments = _validate_environments(intent.get("environments"))
    generated_mode = "trait_domains" in intent
    supplied = _validate_profiles(intent.get("profiles", []), allow_empty=generated_mode)
    supplied_ids = {profile["id"] for profile in supplied}
    profiles = generate_profiles(intent["trait_domains"], supplied) if generated_mode else supplied
    trait_keys = set(intent["trait_domains"]) if generated_mode else None
    allowed = _expected_changes(intent.get("allowed_changes"), "allowed_changes", environments, profiles, supplied_ids, trait_keys)
    required = _expected_changes(intent.get("required_changes"), "required_changes", environments, profiles, supplied_ids, trait_keys)
    if not required <= allowed:
        raise CoverageError("Every required change must appear in allowed_changes.")
    return environments, profiles, allowed, required


def _load_rule(proposal, directory):
    directory = directory.resolve()
    try:
        path = (directory / proposal["rule_file"]).resolve()
    except (OSError, ValueError):
        raise CoverageError("Invalid rule path in the intent directory.") from None
    if not path.is_relative_to(directory):
        raise CoverageError("Rule files must stay within the intent directory.")
    return _read_json(path, "Proposed rule")


def _decision(verdict, reason, *, segment_id=None, rule_fingerprint=None):
    return {
        "verdict": verdict,
        "reason": reason,
        "segment_id": segment_id,
        "rule_fingerprint": rule_fingerprint,
        "changes": [],
        "unexpected_changes": [],
        "missing_required_changes": [],
        "masked_overrides": [],
        "consumers": {},
    }


def _change_record(change, environment_names):
    return {
        "environment": environment_names[change.environment_id],
        "flag": change.flag,
        "profile": change.profile,
        "before": change.before,
        "after": change.after,
    }


def _change_records(changes, environment_names):
    return [_change_record(change, environment_names) for change in sorted(changes)]


def _validate_alternative(capture, segment_id, consumers, environment_names, required):
    feature_id = capture["segments"][str(segment_id)].get("feature")
    if not _id(feature_id):
        raise CoverageError("The alternative must be an existing feature-specific segment.")
    intended_pairs = {(environment_names[c.environment_id], c.flag) for c in required}
    if any((environment, flag) not in intended_pairs for environment, flags in consumers.items() for flag in flags):
        raise CoverageError("The alternative segment has a direct override outside the requested target.")


def _evaluate(intent, capture, proposal, directory, environment_names, profiles, allowed, required, *, alternative=False):
    segment_id = None
    rule_fingerprint = None
    try:
        _validate_proposal(proposal, "Alternative proposal" if alternative else "Primary proposal")
        segment_id = proposal["segment_id"]
        if alternative and segment_id == intent["primary"]["segment_id"]:
            raise CoverageError("The alternative must use a different existing segment.")
        consumers = consumer_inventory(intent, capture, segment_id)
        if any(not _flag_name(flag) for flags in consumers.values() for flag in flags):
            raise CoverageError("A direct consumer has an unsupported feature flag name.")
        if alternative:
            _validate_alternative(capture, segment_id, consumers, environment_names, required)
        rule = _load_rule(proposal, directory)
        rule_fingerprint = fingerprint(rule)
        outcomes, masked_overrides = evaluate_proposal(
            capture, segment_id, rule, profiles, environment_names=environment_names,
            trait_keys=set(intent["trait_domains"]) if "trait_domains" in intent else None,
        )
        changes = set(outcomes)
        if any(not _flag_name(change.flag) for change in changes):
            raise CoverageError("The SDK returned a changed flag with an unsupported name.")
    except CoverageError as exc:
        return _decision("INCONCLUSIVE", str(exc), segment_id=segment_id, rule_fingerprint=rule_fingerprint)

    unexpected = changes - allowed
    missing = required - changes
    if unexpected or missing:
        verdict = "BLOCK"
        reason = f"{len(unexpected)} unexpected change(s) and {len(missing)} missing required change(s)."
    else:
        verdict = "PASS"
        reason = "All required changes occurred within the allowed scope for the tested profiles."
    decision = {
        "verdict": verdict,
        "reason": reason,
        "segment_id": segment_id,
        "rule_fingerprint": rule_fingerprint,
        "changes": _change_records(changes, environment_names),
        "unexpected_changes": _change_records(unexpected, environment_names),
        "missing_required_changes": _change_records(missing, environment_names),
        "masked_overrides": [
            {
                **_change_record(masked.outcome, environment_names),
                "membership_before": masked.membership_before,
                "membership_after": masked.membership_after,
            }
            for masked in masked_overrides
        ],
        "consumers": consumers,
    }
    if "trait_domains" in intent and unexpected:
        change = decision["unexpected_changes"][0]
        profile = next(profile for profile in profiles if profile["id"] == change["profile"])
        provided = any(row["id"] == profile["id"] for row in intent.get("profiles", []))
        decision["witness_case"] = {
            "source": "provided" if provided else "generated",
            "profile": {"id": profile["id"], "traits": profile["traits"]},
            "change": change,
        }
    return decision


def _inconclusive(mode, reason, *, has_alternative=False):
    return {
        "schema_version": 1,
        "mode": mode,
        "freshness": "inconclusive",
        "checked_environments": [],
        "profiles": [],
        "evidence_fingerprint": None,
        "intent_fingerprint": None,
        "versions": {},
        "primary": _decision("INCONCLUSIVE", reason),
        "alternative": _decision("INCONCLUSIVE", reason) if has_alternative else None,
    }


def run_review(intent, capture, rule_directory, *, mode):
    environments, profiles, allowed, required = _validate_intent(intent)
    environment_names = {identifier: alias for alias, identifier in environments.items()}
    primary = _evaluate(intent, capture, intent["primary"], rule_directory, environment_names, profiles, allowed, required)
    alternative = None
    if intent.get("alternative") is not None:
        alternative = _evaluate(
            intent, capture, intent["alternative"], rule_directory, environment_names,
            profiles, allowed, required, alternative=True,
        )
    has_evidence = primary["verdict"] != "INCONCLUSIVE" or (
        alternative is not None and alternative["verdict"] != "INCONCLUSIVE"
    )
    versions = sdk_versions() if has_evidence else {}
    if mode == "live" and capture.get("cli_version"):
        versions["cli"] = capture["cli_version"]
    report = {
        "schema_version": 1,
        "mode": mode,
        "freshness": "fixture" if mode == "fixture" else "pending",
        "checked_environments": list(environments) if has_evidence else [],
        "profiles": [profile["id"] for profile in profiles] if has_evidence else [],
        "evidence_fingerprint": fingerprint(capture),
        "intent_fingerprint": fingerprint(intent),
        "versions": versions,
        "primary": primary,
        "alternative": alternative,
    }
    if has_evidence and "trait_domains" in intent:
        provided_count = len(intent.get("profiles", []))
        report["profile_coverage"] = {
            "provided": provided_count,
            "generated": len(profiles) - provided_count,
            "trait_keys": sorted(intent["trait_domains"]),
        }
    return report


def _state(enabled):
    return "ON" if enabled else "OFF"


def _witness(row):
    return f'{row["environment"]} / {row["flag"]} / {row["profile"]}: {_state(row["before"])} -> {_state(row["after"])}'


def _coverage_line(coverage):
    names = ", ".join(coverage["trait_keys"])
    return f'{coverage["generated"]} generated, {coverage["provided"]} supplied across {names}'


def _witness_traits(witness, trait_keys):
    traits = witness["profile"]["traits"]
    values = []
    for name in trait_keys:
        value = traits.get(name)
        if value is None:
            display = "(missing)"
        elif LABEL.fullmatch(value):
            display = value
        else:
            display = json.dumps(value, ensure_ascii=True).replace("`", "\\u0060")
        values.append(f"{name}={display}")
    return ", ".join(values)


def render_markdown(report):
    mode = "Synthetic captured fixture" if report["mode"] == "fixture" else "Flagsmith CLI read-only capture"
    checked = ", ".join(report["checked_environments"]) or "coverage incomplete"
    profiles = ", ".join(report["profiles"]) or "coverage incomplete"
    lines = [
        "# Segment Change Review", "", f"**Evidence** — {mode}", "",
        f"**Environments** — {checked}", "", f"**Synthetic profiles** — {profiles}", "",
        f"**Freshness** — {report['freshness']}", "",
    ]
    coverage = report.get("profile_coverage")
    if coverage:
        lines += [f"**Profile coverage** — {_coverage_line(coverage)}", ""]
    if report["evidence_fingerprint"]:
        lines += [f"**Capture fingerprint** — `{report['evidence_fingerprint']}`", ""]
    for heading, decision in (("Shared rule", report["primary"]), ("Narrower alternative", report["alternative"])):
        if decision is None:
            continue
        lines += [f"## {heading} — {decision['verdict']}", "", escape(decision["reason"]), ""]
        witness = decision.get("witness_case")
        if witness:
            source = witness["source"].capitalize()
            traits = _witness_traits(witness, coverage["trait_keys"])
            lines += [f"**{source} witness** — `{traits}`", ""]
        if decision["consumers"]:
            lines += ["**Direct overrides**", ""]
            for environment, flags in decision["consumers"].items():
                names = ", ".join(escape(name).replace("\n", " ") for name in flags) or "none"
                lines.append(f"- {environment} — {names}")
            lines.append("")
        for label, key in (
            ("Unexpected changes", "unexpected_changes"),
            ("Missing required changes", "missing_required_changes"),
            ("Observed changes", "changes"),
        ):
            rows = decision[key]
            if rows:
                lines += [f"**{label}**", "", *[f"- {_witness(row)}" for row in rows], ""]
        if decision["masked_overrides"]:
            lines += ["**Membership changes with an unchanged flag**", ""]
            for row in decision["masked_overrides"]:
                membership = "joined" if row["membership_after"] else "left"
                lines.append(f"- {_witness(row)}. Profile {membership} the segment without taking its override.")
            lines.append("")
    lines.append("The verdict covers these environments and synthetic profiles. See [review.json](review.json) for the evidence.")
    return "\n".join(lines) + "\n"


def _write(path, content):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
        temporary.write(content)
    try:
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--intent", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", type=Path, help="Read a synthetic or sanitized fixture.")
    mode.add_argument("--live", action="store_true", help="Read the approved Flagsmith project through the CLI.")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--flagsmith", default="flagsmith", help="Flagsmith CLI v2.0.0 executable for live reviews.")
    args = parser.parse_args(argv)

    mode_name = "live" if args.live else "fixture"
    has_alternative = False
    try:
        intent = _read_json(args.intent, "Intent")
        has_alternative = intent.get("alternative") is not None
        _validate_intent(intent)
        if args.live:
            capture = collect(intent, executable=args.flagsmith)
        else:
            capture = _read_json(args.capture, "Capture")
        report = run_review(intent, capture, args.intent.parent, mode=mode_name)
        if args.live and report["checked_environments"]:
            final = collect(intent, executable=args.flagsmith)
            if fingerprint(final) != report["evidence_fingerprint"]:
                raise CoverageError("Flagsmith configuration changed during review. Rerun the review.")
            report["freshness"] = "unchanged on re-read"
        elif args.live:
            report["freshness"] = "inconclusive"
    except CoverageError as exc:
        report = _inconclusive(mode_name, str(exc), has_alternative=has_alternative)

    try:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        _write(args.output_dir / "review.json", json.dumps(report, indent=2) + "\n")
        _write(args.output_dir / "review.md", render_markdown(report))
    except OSError:
        print("Could not write the review files.", file=sys.stderr)
        return EXIT_STATUS["INCONCLUSIVE"]

    coverage = report.get("profile_coverage")
    if coverage:
        print(f"Profile coverage: {_coverage_line(coverage)}")
    for title, decision in (("Shared rule", report["primary"]), ("Narrower alternative", report["alternative"])):
        if decision is not None:
            print(f"{title}: {decision['verdict']} - {decision['reason']}")
            if decision["unexpected_changes"]:
                print(f"  Witness: {_witness(decision['unexpected_changes'][0])}")
                witness = decision.get("witness_case")
                if witness:
                    print(f"  {witness['source'].capitalize()} profile: {_witness_traits(witness, coverage['trait_keys'])}")
            elif decision["masked_overrides"]:
                print(f"  Unchanged after membership change: {_witness(decision['masked_overrides'][0])}")
    print(f"Evidence: {args.output_dir / 'review.md'}")
    return EXIT_STATUS[report["primary"]["verdict"]]


if __name__ == "__main__":
    raise SystemExit(main())

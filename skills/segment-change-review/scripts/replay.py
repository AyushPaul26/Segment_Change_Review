"""Replay a supported segment rule with the official Flagsmith offline SDK."""

from copy import deepcopy
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
import json
import re

from collect import CoverageError, segment_from_document


TRAIT_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}\Z")
SDK_VERSION = "6.7.0"
ENGINE_VERSION = "11.1.2"


@dataclass(frozen=True, order=True)
class Change:
    environment_id: int
    flag: str
    profile: str
    before: bool
    after: bool


@dataclass(frozen=True, order=True)
class MaskedOverride:
    outcome: Change
    membership_before: bool
    membership_after: bool


@dataclass(frozen=True)
class _CapturedEnvironment:
    document: dict

    def get_environment(self):
        return self.document


def sdk_versions():
    try:
        return {"sdk": version("flagsmith"), "engine": version("flagsmith-flag-engine")}
    except PackageNotFoundError:
        raise CoverageError("Install the pinned Flagsmith SDK and engine from requirements.txt.") from None


def _sdk_rules(rule):
    if not isinstance(rule, dict) or rule.get("type") != "ALL" or rule.get("rules", []) != []:
        raise CoverageError("Supported rules use one ALL group without nested rules.")
    if set(rule) - {"type", "conditions", "rules", "$schema"}:
        raise CoverageError("The proposed rule uses fields outside the supported CLI rule format.")
    conditions = rule.get("conditions")
    if not isinstance(conditions, list) or not conditions:
        raise CoverageError("The ALL group must contain at least one trait condition.")

    result = []
    for condition in conditions:
        if not isinstance(condition, dict) or set(condition) != {"property", "operator", "value"}:
            raise CoverageError("Each condition needs property, operator and value.")
        property_name = condition["property"]
        if not isinstance(property_name, str) or not TRAIT_NAME.fullmatch(property_name):
            raise CoverageError("Only direct, named identity traits are supported.")
        operator, value = condition["operator"], condition["value"]
        if operator == "EQUAL" and isinstance(value, str):
            sdk_value = value
        elif operator == "IN" and isinstance(value, list) and value and all(isinstance(item, str) for item in value):
            # Sort the values for rule comparisons. IN membership does not depend on value order.
            sdk_value = json.dumps(sorted(set(value)), separators=(",", ":"), ensure_ascii=True)
        else:
            raise CoverageError("Supported conditions use EQUAL or IN with string values.")
        result.append({"property_": property_name, "operator": operator, "value": sdk_value})
    return [{"type": "ALL", "conditions": result, "rules": []}]


def _normalise_sdk_rules(rules):
    """Compare the CLI's rule view with the equivalent SDK wire representation."""
    if not isinstance(rules, list) or len(rules) != 1:
        raise CoverageError("The captured segment must have one ALL rule.")
    rule = rules[0]
    try:
        conditions = []
        for condition in rule["conditions"]:
            operator = condition["operator"]
            value = condition["value"]
            if operator == "IN":
                if not isinstance(value, str):
                    raise ValueError("IN must be encoded as a string in the SDK document.")
                value = json.loads(value) if value.lstrip().startswith("[") else value.split(",")
            conditions.append({"property": condition["property_"], "operator": operator, "value": value})
        return _sdk_rules({"type": rule["type"], "conditions": conditions, "rules": rule.get("rules", [])})
    except (KeyError, TypeError, ValueError):
        raise CoverageError("Captured segment rules are outside the supported rule format.") from None


def with_candidate_rule(document, segment_id, rule):
    candidate = deepcopy(document)
    segment = segment_from_document(candidate, segment_id)
    if segment is None:
        raise CoverageError("The candidate segment is missing from this environment document.")
    segment["rules"] = _sdk_rules(rule)
    return candidate


def _enabled_flags(client, profile):
    result = client.get_identity_flags(
        profile["id"], profile["traits"], transient=True
    ).all_flags()
    flags = {flag.feature_name: flag.enabled for flag in result}
    if len(flags) != len(result) or any(type(value) is not bool for value in flags.values()):
        raise CoverageError("The SDK did not return unique Boolean flag outcomes.")
    return flags


def _feature_states_by_name(states):
    if not isinstance(states, list):
        raise CoverageError("The SDK document is missing a feature state inventory.")
    by_name = {}
    for state in states:
        feature = state["feature"]
        name, identifier = feature["name"], feature["id"]
        if not isinstance(name, str) or not name or type(identifier) is not int or identifier <= 0:
            raise CoverageError("The SDK document contains an invalid feature.")
        if name in by_name or type(state["enabled"]) is not bool:
            raise CoverageError("The SDK document must contain unique Boolean feature states.")
        by_name[name] = state
    return by_name


def _is_member(sdk, profile, segment_id):
    return any(segment.id == segment_id for segment in sdk.get_identity_segments(profile["id"], profile["traits"]))


def _verify_categorical_coverage(document, affected_flags, proposal_rules, trait_keys):
    if not affected_flags:
        return

    rules = list(proposal_rules)
    for segment in document["project"]["segments"]:
        overridden = {state["feature"]["name"] for state in segment.get("feature_states") or []}
        if affected_flags & overridden:
            try:
                rules.extend(_normalise_sdk_rules(segment["rules"]))
            except CoverageError:
                raise CoverageError("An affected flag has a segment rule outside categorical coverage.") from None

    for identity in document.get("identity_overrides") or []:
        overridden = {state["feature"]["name"] for state in identity["identity_features"]}
        if affected_flags & overridden:
            raise CoverageError("An affected flag has an identity override outside generated coverage.")

    referenced_traits = {condition["property_"] for rule in rules for condition in rule["conditions"]}
    missing = sorted(referenced_traits - trait_keys)
    if missing:
        raise CoverageError("Missing trait domains for affected flag rules: " + ", ".join(missing) + ".")


def evaluate_proposal(capture, segment_id, rule, profiles, *, environment_names=None, trait_keys=None):
    if sdk_versions() != {"sdk": SDK_VERSION, "engine": ENGINE_VERSION}:
        raise CoverageError(f"Replay requires Flagsmith SDK {SDK_VERSION} and engine {ENGINE_VERSION}.")

    from flagsmith import Flagsmith
    from flagsmith.exceptions import FlagsmithClientError
    proposal_rules = _sdk_rules(rule)
    stored_segment = capture.get("segments", {}).get(str(segment_id))
    if not stored_segment:
        raise CoverageError("The selected segment is missing from the capture.")
    baseline_rules = _sdk_rules(stored_segment.get("rules"))

    changes = []
    masked_overrides = []
    for env_id, env in capture["environments"].items():
        environment_id = int(env_id)
        alias = (environment_names or {}).get(environment_id, f"Environment {env_id}")
        original = env["document"]
        selected = segment_from_document(original, segment_id)
        if selected is None:
            # A verified empty direct-consumer list allows this segment to be absent.
            if env["consumers"][str(segment_id)]:
                raise CoverageError(f"{alias}: a segment with active consumers is absent from the SDK document.")
            continue
        try:
            if _normalise_sdk_rules(selected.get("rules")) != baseline_rules:
                raise CoverageError("CLI and SDK segment rules disagree.")
            defaults = _feature_states_by_name(original.get("feature_states"))
            overrides = _feature_states_by_name(selected.get("feature_states", []))
            feature_scope = stored_segment.get("feature")
            for name, state in overrides.items():
                feature_id = state["feature"]["id"]
                if name not in defaults or defaults[name]["feature"]["id"] != feature_id:
                    raise CoverageError(f"Direct consumer {name} has no matching base feature in the SDK document.")
                if feature_scope is not None and feature_scope != feature_id:
                    raise CoverageError("The feature-specific segment and its direct override reference different features.")
            if trait_keys is not None:
                _verify_categorical_coverage(original, overrides.keys(), proposal_rules, trait_keys)
            candidate = with_candidate_rule(original, segment_id, rule)
            old_sdk = Flagsmith(offline_mode=True, offline_handler=_CapturedEnvironment(original))
            new_sdk = Flagsmith(offline_mode=True, offline_handler=_CapturedEnvironment(candidate))
            for profile in profiles:
                before = _enabled_flags(old_sdk, profile)
                after = _enabled_flags(new_sdk, profile)
                if before.keys() != defaults.keys() or after.keys() != defaults.keys():
                    raise CoverageError("The SDK did not evaluate every captured base feature before and after the proposed rule.")
                changes.extend(
                    Change(environment_id, flag, profile["id"], before[flag], after[flag])
                    for flag in before
                    if before[flag] != after[flag]
                )
                unchanged = [flag for flag, state in overrides.items() if before[flag] == after[flag] != state["enabled"]]
                if unchanged:
                    was_member = _is_member(old_sdk, profile, segment_id)
                    is_member = _is_member(new_sdk, profile, segment_id)
                    if was_member != is_member:
                        masked_overrides.extend(
                            MaskedOverride(Change(environment_id, flag, profile["id"], before[flag], after[flag]), was_member, is_member)
                            for flag in unchanged
                        )
        except CoverageError as exc:
            raise CoverageError(f"{alias}: {exc}") from None
        except (AttributeError, IndexError, KeyError, TypeError, ValueError, re.error, FlagsmithClientError):
            raise CoverageError(f"{alias}: the official SDK could not replay the capture.") from None
    return sorted(changes), sorted(masked_overrides)

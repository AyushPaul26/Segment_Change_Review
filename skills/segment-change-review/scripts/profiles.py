"""Expand a bounded synthetic trait domain into stable test profiles."""

from itertools import count, product
from math import prod

from collect import CoverageError
from replay import TRAIT_NAME


MAX_PROFILES = 64


def generate_profiles(domains, supplied):
    if not isinstance(domains, dict) or not domains:
        raise CoverageError("trait_domains must declare at least one categorical trait.")
    for name, values in domains.items():
        if not isinstance(name, str) or not TRAIT_NAME.fullmatch(name):
            raise CoverageError("trait_domains must use direct, named identity traits.")
        if (
            not isinstance(values, list) or not values
            or any(value is not None and not isinstance(value, str) for value in values)
            or len(set(values)) != len(values)
        ):
            raise CoverageError(f"Declare unique string values or null for the {name} trait.")

    names = sorted(domains)
    case_count = prod(len(domains[name]) for name in names)
    if case_count > MAX_PROFILES or len(supplied) > MAX_PROFILES:
        raise CoverageError(f"The generated review is limited to {MAX_PROFILES} profiles.")

    supplied_cases = set()
    for profile in supplied:
        traits = profile["traits"]
        if traits.keys() - domains.keys() or any(value is None for value in traits.values()):
            raise CoverageError("Supplied profiles must use declared traits and omit missing traits.")
        combination = tuple(traits.get(name) for name in names)
        if any(value not in domains[name] for name, value in zip(names, combination)):
            raise CoverageError(f"Profile {profile['id']} is outside trait_domains.")
        supplied_cases.add(combination)

    if len(supplied) + case_count - len(supplied_cases) > MAX_PROFILES:
        raise CoverageError(f"The generated review is limited to {MAX_PROFILES} profiles.")
    supplied_ids = {profile["id"] for profile in supplied}
    aliases = (f"generated-{number:03d}" for number in count(1))
    available_ids = (alias for alias in aliases if alias not in supplied_ids)
    profiles = list(supplied)
    for combination in product(*(domains[name] for name in names)):
        if combination not in supplied_cases:
            traits = {name: value for name, value in zip(names, combination) if value is not None}
            profiles.append({"id": next(available_ids), "traits": traits})
    return profiles

"""Validation for world rules and character candidates."""

from __future__ import annotations

from typing import Any


def validate_world_rules(world: dict[str, Any]) -> list[str]:
    """Return configuration errors before a world is used for generation."""
    errors: list[str] = []
    for field in ("world_name", "description"):
        if not isinstance(world.get(field), str) or not world[field].strip():
            errors.append(f"'{field}' must be a non-empty string.")

    for field in ("allowed_traits", "forbidden_traits", "required_fields", "conflicts"):
        if not isinstance(world.get(field), list):
            errors.append(f"'{field}' must be a list.")

    allowed = world.get("allowed_traits", [])
    forbidden = world.get("forbidden_traits", [])
    if isinstance(allowed, list) and isinstance(forbidden, list):
        overlap = set(allowed) & set(forbidden)
        if overlap:
            errors.append(f"Traits cannot be both allowed and forbidden: {', '.join(sorted(overlap))}.")

    for index, conflict in enumerate(world.get("conflicts", []) if isinstance(world.get("conflicts"), list) else []):
        if not isinstance(conflict, dict):
            errors.append(f"Conflict #{index + 1} must be an object.")
            continue
        for key in ("if_trait", "forbid_trait", "reason"):
            if not isinstance(conflict.get(key), str) or not conflict[key].strip():
                errors.append(f"Conflict #{index + 1} needs a non-empty '{key}'.")
    return errors


def validate_character(world: dict[str, Any], character: dict[str, Any]) -> dict[str, Any]:
    """Return a machine-readable validation report for one character."""
    issues: list[dict[str, str]] = []
    for error in validate_world_rules(world):
        issues.append({"type": "invalid_world_rules", "field": "world_rules", "message": error})

    for field in world.get("required_fields", []):
        value = character.get(field)
        if value is None or value == "" or value == []:
            issues.append({"type": "missing_field", "field": field, "message": f"Required field '{field}' is missing or empty."})

    traits = set(character.get("traits", []))
    forbidden = traits.intersection(world.get("forbidden_traits", []))
    for trait in sorted(forbidden):
        issues.append({"type": "forbidden_trait", "field": "traits", "message": f"Trait '{trait}' is forbidden in this world."})

    allowed = set(world.get("allowed_traits", []))
    for trait in sorted(traits - allowed - set(world.get("forbidden_traits", []))):
        issues.append({"type": "unknown_trait", "field": "traits", "message": f"Trait '{trait}' is not listed as allowed or forbidden; review it against the world rules."})

    for conflict in world.get("conflicts", []):
        if conflict.get("if_trait") in traits and conflict.get("forbid_trait") in traits:
            issues.append({"type": "trait_conflict", "field": "traits", "message": conflict.get("reason", "The character has conflicting traits.")})

    return {
        "world_name": world.get("world_name", "Unnamed world"),
        "character_name": character.get("name", "Unnamed character"),
        "valid": not issues,
        "issues": issues,
    }

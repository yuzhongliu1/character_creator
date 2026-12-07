"""Validation for world rules and character candidates."""

from __future__ import annotations

from typing import Any


def validate_character(world: dict[str, Any], character: dict[str, Any]) -> dict[str, Any]:
    """Return a machine-readable validation report for one character."""
    issues: list[dict[str, str]] = []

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

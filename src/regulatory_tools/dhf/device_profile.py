"""Device profile: device-level design inputs such as intended use and predicates (DHF-002, DHF-009)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

# Profile field -> DHF template placeholder it fills.
PLACEHOLDER_FIELDS: dict[str, str] = {
    "device_description": "DEVICE_DESCRIPTION",
    "intended_use": "INTENDED_USE_STATEMENT",
    "indications_for_use": "INDICATIONS",
    "contraindications": "CONTRAINDICATIONS",
    "patient_population": "PATIENT_POPULATION",
    "clinician_type": "CLINICIAN_TYPE",
    "clinical_domain": "DOMAIN",
    "operating_environment": "OPERATING_ENVIRONMENT",
}
REQUIRED_FIELDS: tuple[str, ...] = ("device_name", *PLACEHOLDER_FIELDS)
_K_NUMBER_RE = re.compile(r"K\d{6}")


def load_device_profile(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text())
    if not isinstance(data, dict):
        raise ValueError(f"device_profile must be a mapping, got {type(data).__name__}")
    return data


def profile_violations(profile: dict[str, Any]) -> list[str]:
    violations = [
        f"device_profile field '{name}' must be a non-empty string"
        for name in REQUIRED_FIELDS
        if not isinstance(profile.get(name), str) or not profile[name].strip()
    ]
    predicates = profile.get("predicates", [])
    if not isinstance(predicates, list):
        return violations + ["device_profile 'predicates' must be a list"]
    for p in predicates:
        k_number = p.get("k_number") if isinstance(p, dict) else None
        if not isinstance(k_number, str) or not _K_NUMBER_RE.fullmatch(k_number):
            violations.append(
                f"device_profile predicate k_number {k_number!r} must be K followed by six digits"
            )
    return violations


def profile_placeholders(profile: dict[str, Any]) -> dict[str, str]:
    return {
        placeholder: profile[name].strip()
        for name, placeholder in PLACEHOLDER_FIELDS.items()
        if isinstance(profile.get(name), str)
    }

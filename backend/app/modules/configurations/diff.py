"""Deterministic recursive comparison and canonical hashing for policy documents."""

import hashlib
import json
from typing import Any

from backend.app.modules.configurations.schemas import PolicyDiffEntry


def compute_policy_hash(policy_dict: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 hash of a JSON-normalized policy document."""
    serialized = json.dumps(policy_dict, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def compare_policy_payloads(
    left: dict[str, Any],
    right: dict[str, Any],
    prefix: str = "",
) -> list[PolicyDiffEntry]:
    """Compute deterministic field-level differences between two policy JSON objects."""
    diffs: list[PolicyDiffEntry] = []

    all_keys = sorted(set(left.keys()) | set(right.keys()))
    for key in all_keys:
        path = f"{prefix}.{key}" if prefix else key
        in_left = key in left
        in_right = key in right
        if not in_left:
            diffs.append(
                PolicyDiffEntry(
                    path=path,
                    change_type="added",
                    old_value=None,
                    new_value=right[key],
                )
            )
            continue
        if not in_right:
            diffs.append(
                PolicyDiffEntry(
                    path=path,
                    change_type="removed",
                    old_value=left[key],
                    new_value=None,
                )
            )
            continue

        val_left = left[key]
        val_right = right[key]
        if isinstance(val_left, dict) and isinstance(val_right, dict):
            diffs.extend(compare_policy_payloads(val_left, val_right, prefix=path))
        elif val_left != val_right:
            diffs.append(
                PolicyDiffEntry(
                    path=path,
                    change_type="modified",
                    old_value=val_left,
                    new_value=val_right,
                )
            )

    return diffs

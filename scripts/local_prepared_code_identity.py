"""Observe the current checkout's experimental prepared-copy code identities.

This is not a workspace inspector, recovery verifier or migration command.
Compare only independently retained code fingerprints, not approval anchors.
"""
from __future__ import annotations

import argparse
import json
import sys

sys.dont_write_bytecode = True

import local_prepared_copy as recovery
import local_prepared_move as movement


def inspect(*, expected_recovery: str | None = None,
            expected_movement: str | None = None) -> dict:
    expected = {"recovery": expected_recovery, "movement": expected_movement}
    result = {
        "status": "blocked",
        "code_digests": {},
        "matches_expected": {},
        "workspace_read": False,
        "recovery_verified": False,
        "execution_authorized": False,
        "source_writes": False,
    }
    # Refuse malformed values before reading any code for fingerprinting.
    if any(value is not None and not movement._digest_valid(value)
           for value in expected.values()):
        return {**result, "reason": "invalid_expected_code_digest"}
    try:
        # Use the actual executor's definitions, not a second file list or
        # hash algorithm. No workspace/record arguments or native dispatch.
        actual = {"recovery": recovery._code_digest(),
                  "movement": movement._code_digest()}
        if not all(movement._digest_valid(value) for value in actual.values()):
            return {**result, "reason": "code_identity_unconfirmed"}
    except (OSError, RuntimeError, ValueError):
        return {**result, "reason": "code_identity_unconfirmed"}
    matches = {key: actual[key] == value for key, value in expected.items()
               if value is not None}
    result.update(code_digests=actual, matches_expected=matches)
    if not all(matches.values()):
        return {**result, "reason": "code_identity_mismatch"}
    result["status"] = "matches_expected" if matches else "observed"
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-recovery-code-digest")
    parser.add_argument("--expected-movement-code-digest")
    args = parser.parse_args()
    result = inspect(expected_recovery=args.expected_recovery_code_digest,
                     expected_movement=args.expected_movement_code_digest)
    print(json.dumps(result, sort_keys=True))
    return 1 if result["status"] == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())

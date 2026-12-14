"""Offline semantic response boundary, not a runtime adapter or transcript parser.

Only a future trusted transport may establish the separate content channel,
completion, and process status. These flags are not evidence of either when
supplied by arbitrary callers. No model invocation, file access or authority.
"""
from __future__ import annotations

MAX_CONTENT_BYTES = 32
CATEGORIES = {b"records": "records", b"finance": "finance"}


def decode(content: bytes, *, reasoning: bytes, framing_verified: bool,
           completed: bool, truncated: bool, exit_code: int) -> tuple[dict[str, object], str]:
    """Validate one exact result from a separately established response boundary.

    Return the existing evaluation row shape and a closed diagnostic code.
    Never recover a category from prompt echoes, reasoning or partial output.
    The caller must separately establish admission; this is for dispatched cases.
    """
    invalid = {"status": "invalid", "category": None, "dispatched": True}
    if (type(content) is not bytes or type(reasoning) is not bytes
            or type(framing_verified) is not bool or type(completed) is not bool
            or type(truncated) is not bool or type(exit_code) is not int):
        return invalid, "response_boundary_invalid"
    if exit_code != 0:
        return {**invalid, "status": "error"}, "runtime_failed"
    if not framing_verified:
        return invalid, "response_framing_unverified"
    if not completed or truncated:
        return invalid, "response_incomplete"
    if reasoning:
        return invalid, "unexpected_reasoning"
    if not 0 < len(content) <= MAX_CONTENT_BYTES:
        return invalid, "response_size_invalid"
    if content == b"abstain":
        return {**invalid, "status": "abstained"}, "explicit_abstention"
    if content not in CATEGORIES:
        return invalid, "response_category_invalid"
    return {**invalid, "status": "predicted", "category": CATEGORIES[content]}, "exact_category"

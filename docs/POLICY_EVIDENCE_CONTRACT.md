# Restriction evidence contract (B2)

Deny rules remain monotonic and operation/root-scoped. No rule grants an operation or effective ACL. Unknown applicable evidence must never produce a permissive decision. Distinguish the requested rule type from the evidence that supports it; reject unsupported rule types instead of simulating a decision.

| Rule evidence | Source / freshness | Supported enforcement |
|---|---|---|
| Relative path | Enumerated spelling, historical inventory or explicit path | Existing exact/subtree/extension/substring/glob and bounded regex |
| File size | Fresh regular-file lstat during scan; recorded size in current scoped inventory for read/AI metadata checks | Inclusive size>=N or size<=N only; unknown non-directory size denies; directories are not size-matched |
| Native metadata revision | Existing identity/size/time/mode/link checks before and after explicit reads | Reject mismatched file revision; not a native immutable revision token |
| Filename media-type hint | Extension or deterministic name mapping only | Existing extension rules; not content MIME evidence |
| Content MIME | Would require a separately authorized bounded inspection, revision-bound evidence, format-specific uncertainty and isolation | Unsupported; never inspect bytes to decide whether that same read is allowed. Unknown/partial evidence cannot clear a denial. |
| ACL / principal / sharing | Native observed descriptor is not effective rights | Unsupported as a policy predicate; no inferred group access |
| Review tags / dependencies | Partial derived evidence, exact scope and revision | Unsupported as policy predicates until unknown, stale and incomplete coverage are explicitly modeled |

A size rule uses bytes, canonical decimal integers in the SQLite signed-64-bit nonnegative range, and one inclusive comparison. No general expression language. Preview uses the historical inventory and binds evidence/unknown counts to the approval digest; scan omissions are not absence. Read metadata views are historical, not live permissions. Live content readers already check size and other revision fields before opening and after reading. No new native snapshot or race-proof guarantee. Targeted change observations lack fresh leaf evidence before path inspection, so with an applicable scan/read size denial they abstain; full inventory is the supported path. For restricted/unknown issue paths redact the path rather than disclose it. No schema or dependency changes.

Later MIME/ACL/tag/dependency work must preserve pre-read authorization, exact evidence provenance, stale/partial/unknown states and conservative abstention in every affected surface, including diagnostics, analytics, extraction, version decisions and eventual exports. Do not silently downgrade existing managed denials or enable AI, cloud, write, export or removal.

# D1 explicit taxonomy assessment

This is a read-only deterministic vertical increment toward FR-12–14, not a taxonomy inference model, classification of document contents, stored approval, naming/placement plan or source operation.

## Input and scope

The operator supplies one to 16 distinct extension-to-category rules on each invocation, e.g. .txt=records, .md=notes, none=other. Extensions are lowercase ASCII dot followed by 1–12 alphanumeric characters, or none for no suffix; category codes are lowercase ASCII letters followed by up to 31 letters/digits/underscores/hyphens, excluding unclassified. Repeated extension keys, unknown types, arbitrary paths/globs/regex, extra delimiters and unsafe input fail with a fixed error category. Rule order is immaterial; several extensions may map to one category. Matching uses the final suffix casefolded (not MIME/content or multi-suffix inference).

The existing analytics snapshot, latest finalized scan check, current scope and root, 25,000-row cap and read/AI-deny filtering are reused before aggregation. Unsupported/denied entries are omitted; partial scan/row limits/omissions remain explicit. Only allowed observed regular files enter categories; directories do not. Unknown/unsupported classifications abstain as unclassified, not a default folder. Zero-count declared categories are shown; at most 16 categories plus the separate unclassified aggregate. No paths, item IDs, document bytes or notes included. No model, source mutation, permission grant or effective ACL assertion. Counts/bytes are historical and can be partial.

## Preview and confirmation

Canonical sorted-key JSON of the report (including version, rules, scan, scope, root, coverage, counts and flags) binds a SHA-256 preview digest. Rule changes, new scan, changed scope/root or different report invalidate confirmation. Explicit confirmation recomputes the exact report from the current scoped database read transaction; it returns report_confirmed=true for that invocation only. Confirmation is not a signature, durable approval, live freshness guarantee, taxonomy revision or authorization to place/move/rename a file. No context used, no persistence. CLI returns the existing partial status exit code when appropriate.

D1 CLI acceptance requires exact-head Windows/Linux tests. The next increment must design durable approved taxonomy/naming revisions, source/scope binding, withdrawal and explicit re-entry/reapproval without exposing prior-scope context; assess schema migration, recovery and retention before adding state. Then expose a dedicated authenticated API/browser workflow with scope/session invalidation and literal rendering. No arbitrary user note may become an effective rule, no arbitrary target path or implicit plan approval. E1 owns placement/operation plan validation; all source writes remain blocked.

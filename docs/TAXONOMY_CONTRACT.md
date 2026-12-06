# D1 explicit taxonomy assessment

This is a read-only deterministic vertical increment toward FR-12–14, not a taxonomy inference model, classification of document contents, stored approval, naming/placement plan or source operation.

## Input and scope

The operator supplies one to 16 distinct extension-to-category rules on each invocation, e.g. .txt=records, .md=notes, none=other. Extensions are lowercase ASCII dot followed by 1–12 alphanumeric characters, or none for no suffix; category codes are lowercase ASCII letters followed by up to 31 letters/digits/underscores/hyphens, excluding unclassified. Repeated extension keys, unknown types, arbitrary paths/globs/regex, extra delimiters and unsafe input fail with a fixed error category. Rule order is immaterial; several extensions may map to one category. Matching uses the final suffix casefolded (not MIME/content or multi-suffix inference).

The existing analytics snapshot, latest finalized scan check, current scope and root, 25,000-row cap and read/AI-deny filtering are reused before aggregation. Unsupported/denied entries are omitted; partial scan/row limits/omissions remain explicit. Only allowed observed regular files enter categories; directories do not. Unknown/unsupported classifications abstain as unclassified, not a default folder. Zero-count declared categories are shown; at most 16 categories plus the separate unclassified aggregate. No paths, item IDs, document bytes or notes included. No model, source mutation, permission grant or effective ACL assertion. Counts/bytes are historical and can be partial.

## Preview and confirmation

Canonical sorted-key JSON of the report (including version, rules, scan, scope, root, coverage, counts and flags) binds a SHA-256 preview digest. Rule changes, new scan, changed scope/root or different report invalidate confirmation. Explicit confirmation recomputes the exact report from the current scoped database read transaction; it returns report_confirmed=true for that invocation only. Confirmation is not a signature, durable approval, live freshness guarantee, taxonomy revision or authorization to place/move/rename a file. No context used, no persistence. CLI returns the existing partial status exit code when appropriate.

D1 CLI acceptance requires exact-head Windows/Linux tests. The next increment must design durable approved taxonomy/naming revisions, source/scope binding, withdrawal and explicit re-entry/reapproval without exposing prior-scope context; assess schema migration, recovery and retention before adding state. Then expose a dedicated authenticated API/browser workflow with scope/session invalidation and literal rendering. No arbitrary user note may become an effective rule, no arbitrary target path or implicit plan approval. E1 owns placement/operation plan validation; all source writes remain blocked.


## D2 durable revision contract

D1 validated at eb0d0954c5178b08e84263a69222d6ca91a8d529 (push 47592157617, PR 47592163024; 36/36 jobs). All four core logs 145900779115, 145900779274, 145900779224 and 145900779183 report 313 discovered tests and seven taxonomy regressions passing.

D2 introduces SQLite schema v13 and an internal append-only taxonomy revision service with typed naming preferences, exact approval digest, transactional recomputation, scope/source/scan/predecessor binding, withdrawal and bounded history. No CLI/API/browser exposure yet. No source writes, model, egress, access-policy or placement authority. Recovery supports v10–v13, with actual pinned v12 migration rehearsal added and retention dependency counts. Exact-head CI pending.

A separate revision proposal binds the contract version, scope digest, source identity, root index, latest finalized scan, previous revision ID, canonical taxonomy rules, naming preference codes, withdrawn flag and exact historical report digest. Preview is read-only. Approval requires explicit confirmation and the exact proposal digest; recomputation and insertion run under BEGIN IMMEDIATE with the managed-policy revision check. The original D1 confirmation remains transient and cannot be substituted. An append-only row records the canonical rules/naming, report and approval digests, predecessor, scan, actor and timestamp. Maximum 128 per scope/source and 4096 total; no eviction.

Naming preferences are a finite set: lowercase_ascii, no_whitespace, no_leading_dot, underscore_separator, hyphen_separator. Duplicate, unknown or conflicting separators fail closed. These are stored declarative codes only; no filename generation, normalization, collision handling or rule application yet. Withdrawal requires empty rules/naming and an existing nonwithdrawn revision; it appends a row, not deletion. Replay and changed predecessor, report, scan, scope or source fail. New scans mark the old revision stale; new scope has no current revision or history and requires explicit re-entry/reapproval. History is paginated within current scope/source only. Partial reports can be acknowledged as preferences with explicit coverage limitations, not authorization or evidence of complete classification. No automatic application to existing context or plans. The current record is historical, not proof of native identity or live effective ACLs.

D2 is internal-only until exact-head CI and actual historical migration are validated. D1 CLI remains available and unchanged. Next expose dedicated CLI revision preview/approve/current/history, then authenticated API/browser with scope/session invalidation. Do not equate naming preferences or taxonomy approval with permission to place or mutate source data.


## D2 CLI

D2 validated at a49b1af4cecf2d4a50c582a62e204e78ace09c0b (push 47592931745, PR 47592935445; 36/36 jobs). The four core logs 145903237974, 145903237834, 145903237964, 145903237769 report 319 discovered tests and six durable taxonomy regressions passing. Historical migration jobs 145903237809 (Linux) and 145903237825 (Windows) each successfully rehearse actual v10/v11/v12 databases to v13; all prior table rows are preserved, including one extraction batch/item in v12, and active databases remain unchanged.

D2 CLI exposes taxonomy-current, taxonomy-history, taxonomy-revision-preview and taxonomy-revision-approve. Exact digest and explicit confirmation remain mandatory; withdrawal is a new revision. Naming codes are preferences, not filename transformations. No API/browser exposure, source mutation, model or access grant. Use the commands in README. Revision previews and approvals include the nested historical coverage report; a zero exit status on a successful revision operation does not establish full coverage. History is scoped and paginated; a withdrawal requires its own preview and digest. Exact-head CLI acceptance pending.

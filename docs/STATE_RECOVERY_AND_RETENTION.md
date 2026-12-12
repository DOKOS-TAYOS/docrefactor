# Local state recovery and retention contract

Status: partial implementation and design gates, not production recovery acceptance.
Related: ROADMAP_REVIEW.md priority A; FUTURE_SECURITY_CONTRACTS.md.
This document covers the private application state, not the future source-file executor's backup and rollback.

## Implemented boundary

- `state-backup` captures the committed SQLite state using SQLite's backup API into a newly created direct workspace child. This includes approved denials, inventories, pending job checkpoints, evidence/reviews, materialized deltas, and organization notes. It does not back up source bytes, native permissions, configuration TOML, or provider history.
- `state-verify` checks the manifest, exact database hash/size, supported schema, SQLite quick_check/foreign keys and root binding. Hashes are integrity checks, not signatures or proof of policy freshness.
- `state-stage` copies a verified backup into a separate new directory with explicit manifest digest and confirmation. No replacement of live state, activation, policy downgrade, or source write occurs.
- Backup generation requires the current schema. Verification/staging supports schemas 10–15. Make a backup with the previous compatible binary before upgrading. A staged older schema is not automatically migrated. Verification requires a valid current configuration and accessible configured roots.
- Backups and recovery staging are sensitive local data. POSIX directories use private permissions; Windows inherits ACLs. Use an operator-controlled, non-synchronized local workspace, stop other processes, and never publish the backup. No encryption or independently authenticated manifest is implemented.
- Maximum database size 512 MiB, cooperative phase deadlines, no overwrite. A failed operation may leave an incomplete directory; it cannot be accepted without a complete valid manifest. Power-loss durability across every filesystem is not established.

## Activation gate (not implemented)

Restoring an old database may silently remove later deny rules, reviews or revocations. A matching root binding and numeric managed revision are insufficient to establish the latest policy or prove its history. Do not copy a staged database over active state.

Before adding activation:
1. Establish an independently retained policy/revocation anchor with an exact revision-chain digest and authenticated provenance outside the database being restored. If that anchor or the current policy history is unavailable, activation must abstain pending explicit, verified administrative reconstruction of the effective restrictions.
2. Bind an immutable restore preview to the manifest digest, exact configuration and root identities, effective deny-rule history and current state fingerprint. Recheck under exclusive maintenance access; do not activate against a running application. Preserve or strengthen restrictive rules; no implicit grant.
3. Rehearse schema migration on a fresh isolated copy, check schema and integrity, compare policies, counts and references, and verify that stale job/checkpoint and evidence state is not accepted as live authority. On failure retain the original state unchanged.
4. Only then design a recoverable, durable state switch, independent rollback copy and interrupted-switch reconciliation. No overwrite of unknown/intervening state; fail closed. Explicit confirmation of the exact reviewed restore revision and independent recovery tests are required.

## Retention classes

| Class | Current behavior | Future retention controls |
|---|---|---|
| Committed diagnostic events | Newest 128 per job, transactionally pruned; no raw paths or errors. | Workspace budget and age/size review; preserve necessary incident evidence. |
| Inventories and materialized deltas | Historical state retained; bounded delta cache rejects excess. | Explicit preview with reference/policy dependencies and reproducibility needs. |
| Policies and revocation history | Append-only authority. | Never prune active authority or evidence needed for anti-rollback. |
| Derived evidence, reviews, version decisions | Retained, even after scope changes. | Purpose-specific expiry and legal/operational holds; retain provenance as required; invalidate dependent decisions. |
| Organization notes | Corrections/withdrawal retain history. | User-controlled retention with explicit scope and history impact. |
| Backup and recovery directories | No automated removal. | Separate approved inventory, freshness and recoverability checks; never discard the last usable recovery copy automatically. |

Any future deletion workflow is maintenance of private application state, never authority to delete source documents. It needs a dry-run manifest of exact eligible record IDs, dependency checks and legal holds, explicit approval digest, backup/recovery verification, transactional changes, safe interruption and a postcondition report. Unknown dependencies or authorization block deletion. SQLite row deletion does not guarantee physical erasure from free pages, WAL, snapshots, backups, logs or SSD storage; do not claim secure erasure without a separately verified storage lifecycle. No automatic history deletion beyond the bounded diagnostic window is currently enabled.

## Non-activating migration rehearsal

`state-rehearse` implements the isolated part of activation gate step 3 for supported schema 10–15 backups. It copies into a fresh recovery directory, migrates only that copy, checks integrity and foreign keys, compares exact logical row multisets and column definitions for all preexisting application tables, rejects unexpected table names/triggers/views, and verifies the original backup again. It requires the exact backup manifest digest. A new success manifest records counts and digests, including policy history; no fabricated scan diagnostics on v10 upgrade. No live evidence validity, policy freshness or checkpoint resume authorization. It is not a safe arbitrary SQLite-file importer. Activation and retention deletion remain disabled. General historical v1–9 backup imports are not supported.

## Read-only retention impact assessment

`state-retention-preview` is the initial diagnostic component, not a deletion preview. It accepts a single exact scan ID under the current scope and reads known schema relationships in one SQLite read snapshot. Counts cover attached entries, jobs, diagnostics, policy anchors, evidence/review/reference rows, version designations and both directions of shared delta relationships. Current finalized inventory, active/incomplete jobs and known dependencies add specific blockers. Every result is blocked even if no known dependency exists: authority, legal/operational holds, recovery and dependency completeness are not verified. A deterministic assessment digest is deliberately not an approval digest. No eligible record IDs, deletion or state mutation, and no source paths/content. Cooperative ten-second SQL deadline; no guarantee of hard I/O timeout. Other scopes, organization history and backup retention are not assessed by this command. State pruning and secure erasure remain disabled.

Acceptance: the actual v10 historical source generated a populated synthetic fixture on Linux and Windows; the v11 rehearsal preserved all 17 prior application tables, including policy/evidence/review/context/delta records and four pending queue rows. Empty legacy sensitivity-review and version-designation tables do not establish populated-case coverage. Original active database and backup were not replaced. See DEVELOPMENT_STATUS.md for exact code SHA and CI evidence.

The pre-alpha development integration candidate does not include state activation or deletion. Their hard gates remain mandatory before enabling those capabilities; see PRE_ALPHA_ACCEPTANCE.md. Continued development on trusted synthetic fixtures is not approval to restore active state or remove history.

## Schema v12 batch extension

Backup verification/staging/rehearsal supports v10, v11 and v12. Migration adds extraction_batches and extraction_batch_items transactionally; existing rows, including v11 diagnostic events, must be preserved exactly and no batch jobs may be invented. CI adds a real pinned v11 fixture alongside the v10 rehearsal. Retention counts both tables for the related scan and reports active extraction batches and batch dependencies as blockers. Recovered batch checkpoints remain unauthorized for active resume, as with metadata scan checkpoints. No active recovery or deletion. Exact-head acceptance pending.

## Schema v13 taxonomy revision extension

D2 introduces SQLite schema v13 and an internal append-only taxonomy revision service with typed naming preferences, exact approval digest, transactional recomputation, scope/source/scan/predecessor binding, withdrawal and bounded history. No CLI/API/browser exposure yet. No source writes, model, egress, access-policy or placement authority. Recovery supports v10–v13, with actual pinned v12 migration rehearsal added and retention dependency counts. Exact-head CI pending. The new table is added transactionally, empty on upgrade. Rehearsal includes all prior tables and v13 taxonomy rows in the logical comparison, and refuses invented revisions on older-schema upgrade. CI uses actual historical v12 code from eb0d0954c5178b08e84263a69222d6ca91a8d529 to populate a synthetic extraction batch before backup. Retention counts all attached taxonomy revisions, including withdrawals, and reports a dependency blocker. Other scope history remains out of view. The existing independent freshness/activation and retention gates are unchanged. No pruning, deletion or restored-state activation.


D2 validated at a49b1af4cecf2d4a50c582a62e204e78ace09c0b (push 47592931745, PR 47592935445; 36/36 jobs). The four core logs 145903237974, 145903237834, 145903237964, 145903237769 report 319 discovered tests and six durable taxonomy regressions passing. Historical migration jobs 145903237809 (Linux) and 145903237825 (Windows) each successfully rehearse actual v10/v11/v12 databases to v13; all prior table rows are preserved, including one extraction batch/item in v12, and active databases remain unchanged. CLI exposure does not alter recovery activation or retention permissions.

## Schema v14 blocked plan revisions

E1a validated at 0f7c717816e5fcaa16f29771a4344ed4ef2b298e (push 47649438631, PR 47649443810; 36/36 jobs). All four matrix logs 146081871408, 146081871411, 146081871429 and 146081871445 report 356 discovered tests and eight placement regressions passing. PR #7 merged at 2ea94c7aec6ed6d0dd27de278f6680cce007908d with exact verified head and no unresolved reviews. Main CI 47649822702 queued at E1b start.

E1b1 adds schema v14 append-only blocked plan drafts. Exact preview/save binds current scope/source, scan, approved taxonomy, historical candidate digest, managed policy, context revision frontier (no note content copied) and predecessor. Transactional recomputation, explicit draft-save confirmation, bounded revisions and no replay. Current view re-derives placement and suppresses paths when scope/evidence/context/revision is stale. No approval or execution capability; full dry run remains incomplete and all rights/dependencies/storage/recovery/live-identity gates remain blocked. CLI preview/save/current, retention relationship count, v10–v14 recovery preservation, actual pinned v13 migration rehearsal with populated taxonomy, and four new synthetic regression methods. Exact-head acceptance pending.

New table starts empty on migration; actual v13 fixture includes a populated approved taxonomy and extraction batch. Backup verification/staging/rehearsal supports v10–v14. Rehearsal includes all plan rows and rejects invented plan revisions. Retention counts scan-linked plans and adds dependency blockers. Stored candidate paths are private historical metadata, not approved export or execution. No deletion, live activation or source restore.

E1b1 exact head 884a50215b7259d445fcc45f6c9fb45b324ff4c6: push 47650284664 and PR 47650290421 each 14/18 jobs successful. Actual v10/v11/v12/v13-to-v14 migration rehearsals passed on Linux/Windows (push jobs 146084510847 and 146084510947), preserving populated prior rows including taxonomy. Seven synthetic downgrade fixtures in diagnostics/evidence/jobs/reconcile/scope/versions did not remove the new plan table and failed the four core matrix jobs. Correct the fixture setup, not the migration safety checks. Post-E1a main workflows 47649822702 and 47649975558 passed.

The grouped increment repairs the seven old synthetic migration fixtures by removing the v14 table before simulating an older schema; actual migrations and integrity checks are unchanged. Recheck all current-head migration and regression jobs before integration.

## Schema v15 manual plan revisions

Schema v15 permits a null taxonomy foreign key for manually selected blocked drafts. The transactional table migration preserves every existing v14 plan column except that column's NOT NULL constraint, all row values, IDs, exact revision digests and predecessor links. Recreate both plan indexes and verify foreign keys before publishing schema v15. Backup verification and non-activating staging retain v10–v14 compatibility; rehearsal checks the expected version-specific nullability and normalizes only this column attribute for logical comparison, retaining full row and other column comparisons. The existing historical migration CI matrix adds a populated two-draft chain from actual pinned v14 code at `54bf0553dc49f382c58f6212699b6fd5e69acdad` on both OS. No new table, invented revisions, automatic recovery activation, policy authority, source writes or retention/deletion permission. Exact-head CI pending.

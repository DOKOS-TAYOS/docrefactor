# C1 bounded resumable extraction jobs

The local CLI accepts an explicit ordered selection of at most 128 item IDs from a single configured root and the latest finalized inventory. It does not recursively discover files or select arbitrary source paths. Preview is metadata-only, evaluates read denials before exposing any revision metadata, checks the supported format and file limits and binds the exact ordered selection, scope, scan, per-item revision, disposition, byte count and contract version to a SHA-256 approval digest. Unsupported/restricted items remain rejected; no raw path or document text is included in the batch view. Historical eligibility does not establish a current read permission.

Start requires an explicit confirmation of the exact preview digest; rechecks it in a policy-locked write transaction and creates a durable queue. Maximum 128 items, 32 MiB of approved source bytes, existing 1 MiB per file limit, 64 retained jobs across the workspace, one active batch per current scoped inventory. No automatic pruning or deletion. The job and items are stored in SQLite v12. An explicit step processes at most one pending item using the existing bounded worker and verified read; no unattended scheduling or automatic resume. Each step requires confirmation and rechecks the current scope, latest finalized scan, idle metadata scan state, policy revision and batch contract version. A policy or inventory change never authorizes reuse of an old job. A same-scope obsolete job may be cancelled; a job in a previous policy scope is inaccessible and cannot resume. Changing the extraction contract requires a version bump.

An item's evidence, reference edges, disposition and checkpoint commit in one transaction. A recognized read/parse failure rolls back any speculative evidence and records a bounded rejection category; unexpected transaction failures leave the item pending. Process exit before commit cannot publish a successful checkpoint. Status is historical, not live verification. Cancellation leaves pending items unprocessed and retains previously committed evidence. A batch that finishes with any rejected or partial item is partial, even if the remaining items completed. A completed batch means only its approved selection succeeded; no complete inventory coverage, dependency absence, clearance or removal eligibility. Later per-item observations remain independently revision-bound; a batch references its actual evidence ID, not necessarily the latest observation. The batch cannot grant new access or make source changes. The worker's existing process separation and resource limits are not an OS sandbox.

CLI workflow (use actual scan and item UUIDs from the current inventory):

```sh
docrefactor extraction-batch-preview CONFIG SCAN_ID --item ITEM_ID
docrefactor extraction-batch-start CONFIG SCAN_ID --item ITEM_ID --approval-digest DIGEST --confirm
docrefactor extraction-batch-status CONFIG BATCH_ID
docrefactor extraction-batch-step CONFIG BATCH_ID --confirm
docrefactor extraction-batch-cancel CONFIG BATCH_ID --confirm
```

Repeat --item for an ordered selection. Run status and explicitly confirmed step for each successive checkpoint; the CLI exits 3 for partial results. A cancelled or finished job cannot process new items. No API/browser batch endpoints yet. Backup verification/rehearsal supports v10/v11/v12; the v12 migration creates empty batch tables and preserves historical rows, never invents jobs or activates recovered state. Retention assessment counts batch and item references and blocks active extraction jobs. CI rehearses migration from pinned actual v10 and v11 code, in addition to synthetic checkpoint, denial, stale-scope, stale-source and retention regressions. Exact-head results pending.

Future work: job discovery and authenticated browser/API orchestration, bounded broader selection, graph coverage accounting, stronger isolation, and independently evaluated parsers/detectors. No native provider, real corpus, external inference or source mutation is enabled.

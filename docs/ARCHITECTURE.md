# Architecture and decisions

The target is a modular Python application with SQLite, authenticated FastAPI/Pydantic API and locally served HTML/CSS/TypeScript. Analysis workers have read-only scoped access; parsers run with resource limits and isolation; models provide typed suggestions only. A deterministic egress gateway owns optional cloud credentials, authorization and budget. A separate executor owns explicitly approved reversible writes with durable intent/recovery. No mandatory external service or paid inference.

Current code: core configuration/capabilities, storage schema v7, durable metadata scan jobs, synthetic fixture builder, CLI and optional local server. Each checkpoint commits atomically; interrupted scans can resume from the last committed checkpoint. Only finalized observations are exposed through inventory queries. Source identity derives from the configured canonical path, item identity from relative path; renames, replacements and physical aliases need later reconciliation. Logical bytes count every file name, including hardlink aliases. Issues mean partial coverage. Root directories count as entries. Unknown ACL/content are explicit. Scan limit counts attempted entries. SQLite is local only; filesystem topology cannot be certified automatically.

Decisions:
- Standard library runtime only for the foundation; defer web and parser dependencies until implemented and reviewed. unittest instead of pytest initially to avoid test dependencies; migrate when richer fixture/property tests justify it.
- Python 3.11 minimum for tomllib; Windows/Linux CI targets. No support guarantee until CI passes.
- Explicit duplicate analysis permits bounded local reads with metadata and directory revision checks; limited explicit UTF-8 text/Markdown and partial Office/PDF analysis are available; no general-purpose content extraction. No executable actions, cloud adapters or simulated AI output.
- Local read-only trusted copies only; native permission observation and limited inline references are available, but effective ACL evaluation and complete dependency checks are future work. No source mutation based on metadata or hash alone.
- Future connector methods must declare native identity, pagination, revision, ACL and conditional operation/recovery capabilities. Read and write credentials separated. Unsupported operations fail closed.
- Do not copy private source or reuse unreviewed dependencies, model weights or assets.

Roadmap: finish foundation and deterministic inventory (filters, incremental/resumable jobs, duplicate candidates, authenticated UI), then local extraction and sensitivity/version review, organization context and scoped chatbot, deterministic hybrid egress, plan simulation/approval, isolated recovery-aware executor, enterprise connectors, purpose-bound corpus exports and industrialization. No stage is considered production-ready without its negative tests, OS/provider acceptance and security review.

Schema v2 binds scans to a deterministic configuration scope digest and provides keyset-paginated read-only tree/search queries. Schema v1 observations are retained but are not exposed through scope-bound queries. Exclusions prune matched directories; excluded entries remain represented by coverage issues. The scan exclusion rules are not a full authorization engine. B2 adds a bounded regex subset with explicit full-path matching, one variable quantifier, a non-backtracking evaluator and conservative over-limit denial; arbitrary regex remains unsupported. Query search uses SQLite lower/instr (limited Unicode case handling), not a full-text index.

Duplicate analysis is a separate, explicitly authorized local command over the current scope-bound scan. It groups by immediate parent and byte size in SQLite, streams SHA-256 and confirms equality via byte comparison. The read budget is conservative (reserved bytes, not measured physical IO); large groups and hardlinks abstain. No ACL/reference clearance or removal operations. The path guard is not a hostile-concurrent-filesystem sandbox.

Optional server profile: FastAPI/Pydantic typed local routes and Uvicorn, pinned runtime closure, static HTML/CSS/JavaScript served from the package (no CDN or Node build in this preview). The core CLI remains dependency-free. Single-operator loopback binding and host/origin checks, ephemeral HttpOnly SameSite sessions, CSRF for state-changing requests, bounded request body, rate-limited login, sanitized errors and CSP. No LAN, source-write or cloud endpoint; full RBAC/ACL-aware authorization and TLS deployment are deferred. Scan checkpoint and duplicate requests serialize within the server process. A persistent scan queue supports resume and cancellation at checkpoint boundaries; there is no unattended scheduler. Direct ASGI tests validate authentication and routes; a synthetic Chromium end-to-end smoke covers local authentication, navigation, duplicate evidence, localization, resume and logout.

Browser validation uses a development-only Playwright/Chromium profile, separate from runtime; no browser downloads for normal installation. The UI clears local rendered results on logout and ignores stale session/page responses. See PRODUCT_SPECIFICATION and FUTURE_SECURITY_CONTRACTS for later phases.

Schema v3 adds scan_jobs, scan_roots and a persistent FIFO scan_queue.
Metadata and queue updates commit together at bounded dequeue checkpoints;
a fault before commit rolls back that checkpoint only. The synchronous CLI
and server scan use the same path. A job is scoped to the current config digest;
root identity and observed ancestor metadata are checked before traversal.
Finalized scan selection excludes active/cancelled observations. Directory
enumeration is atomic, streaming and limited by the global discovery budget;
wide directories can still make a checkpoint expensive. Counters track
discovered/attempted/pending rather than invented percentages. This is not a
transactional filesystem snapshot, and it does not detect every change to
already visited files. Trusted static copies and local SQLite remain required.

Metadata reconciliation compares two completed same-scope scans via indexed
path joins and SQL aggregation/keyset pages. It reports added, missing and
metadata-changed paths (including directories), not a rename or removal plan.
Incomplete observations cannot be used for missing-path inference. All paths
are still observed in a rescan; change-token/incremental IO optimization and
content fingerprint reconciliation are future work.

The browser drives scan jobs via authenticated and CSRF-protected POST
start/step/cancel endpoints; GET status/history/compare expose only the
current configuration scope. No unattended scheduler is introduced.
Pausing stops future client requests after the current checkpoint, logout
clears rendered job state, and reloading discovers a persisted active job.
The existing synchronous scan endpoint remains supported for compatibility.

Deny-only operation rules are typed and optionally root-scoped. The
configuration digest binds every inventory and job to policy semantics.
Scan deny rules also deny reads; read-only deny rules do not hide metadata.
Directory restrictions propagate to descendants. Unimplemented operations
are unconditionally denied. Preview is bounded and evaluates observed
metadata without reading source bytes. The trusted TOML remains administrator-controlled; an explicit managed-policy approval endpoint appends only denials to SQLite. This is not a full
ACL-aware authorization engine, and concurrent external configuration edits
are not a revocation mechanism for already-running calls.

Windows revision guards compare explicit birth time across path and handle APIs when supported, retaining separate same-API ctime and all identity/size/mtime/mode/link checks. Python 3.12 deprecates Windows ctime; see https://docs.python.org/3.12/library/os.html and https://github.com/python/cpython/issues/157671. No claim of hostile-filesystem safety.

Schema v4 records append-only managed policy revisions, approved preview digest, actor role, time, source-root binding and prior scope. Config loading combines TOML with managed denials; root order/path changes with managed policy are rejected. Scoped readers hold a SQLite read snapshot through revision checks and all data use; job writers check revision after obtaining the write transaction. Approval recomputes the exact preview within an immediate transaction and refuses active scans. No policy deletion/grant endpoint. The single local operator is not an individually audited enterprise identity. External TOML edits are not live revocation; stop the app for them.

Browser editor shows active denials, scoped preview counts/examples and approval digest before explicit confirmation. Approval clears current rendered inventory, duplicate and comparison results; stale same-page async responses are ignored. Snapshot history comparison is root-scoped and paginated, with no removal/rename inference. Separate browser sessions may have already observed older data; this is not multi-user access revocation.

Permission inspection is a separate, bounded page operation over observed
paths; no schema migration, source content open, source write or effective
authorization evaluation. Linux POSIX xattrs are parsed with explicit status
for absent versus unsupported; Windows uses GetFileSecurityW and SDDL
conversion (owner/group/DACL only, bounded buffer, no SACL). Metadata identity,
same-API fingerprints and native descriptors are checked twice around reads.
Path-based observation requires trusted static copies; ACL changes after the
observation, share permissions, non-POSIX security mechanisms and effective
rights are outside this evidence. See https://man7.org/linux/man-pages/man5/acl.5.html
and https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-getfilesecurityw.

The first text adapter operates on one selected item ID in the current
scope-bound inventory, using revision-checked reads and an explicit byte
limit. Trusted parser code runs in a separate Python process with a bounded
input, minimal environment and a parser deadline, not a hardened OS sandbox.
It returns counts and bounded inline Markdown reference candidates; only
observed, read-permitted relative targets can resolve to item IDs. No raw
reference destinations or matched secret values leave the local analysis
result. No model, network fetch, persistence of extracted content or
authorization decision. Text signal counts are heuristics, never clearance.
The original text adapter does not parse PDF/Office/OCR/archive/HTML; later partial Office and optional Linux PDF adapters are documented below. Full format coverage, OCR, archive/HTML adapters and hardened isolation remain future work.

The browser exposes native permission pages and single-item text analysis. It pins the inventory ID, confirms each request, shows native metadata as literal text and clears evidence on scope/source/session changes. Results are not a persistent graph or ACL history; no raw document text is rendered.

SQLite v5 stores immutable derived observations scoped by scan, source, item and content SHA-256, with a canonical evidence digest and native metadata revision. A single transaction commits the observation and its directed/unresolved edges; a failed parse records no successful observation. Only latest successful evidence in the latest finalized same-scope inventory is queried; observations are explicitly historical, and no absence of dependencies is inferred. Reviews require explicit confirmation of exact digest, current scope and a fresh verified byte read with matching hash and adapter result. S2–S4 only, no authorization or automatic clearance. No raw text or raw reference destination is persisted; the private database is still sensitive. Retention and OS sandboxing remain future work.

Browser saved-evidence and dependency panels distinguish ephemeral analysis from explicitly persisted derived observations. Review confirmation targets the returned digest and snapshot; incoming/outgoing graph pages use the same scoped item ID. Source/scope/session changes clear rendered data and discard stale asynchronous results. No effective ACL revocation, secure retention or full dependency completeness is implied.

SQLite v6 stores immutable metadata-only current-version designations. Bounded same-directory candidates use explicit suffix hints; candidate set/digest is independent of the member used to open it. Approval digest also binds the prior designation, preventing stale concurrent decisions. Candidate metadata and identity are revalidated before appending, no content read or write, no automatic current or retirement selection. Partial or read-denied sibling coverage blocks designation. The actor is only the local operator; verified owner authority and native/version content evidence are not implemented.

The version-family browser view shows bounded filename candidates and observed modification times, with no default selection. The local operator explicitly selects a member and confirms the preview-bound metadata-only designation. No automatic newest rule, content lineage claim or archive action.

Complex format adapters extend the same verified single-item read and derived evidence contract. Standard-library OOXML ZIP/Expat reader bounds compressed input, declared expansion, parts, depth and nodes, never extracts files or resolves links, and rejects DTDs, encrypted archives and recognized active/embedded parts. Optional pinned pypdf on Linux uses strict reader, bounded pages/streams and no decryption, OCR, forms, annotation or attachment extraction. Worker applies Linux RLIMIT_AS/CPU/NOFILE/FSIZE/CORE and Python audit hooks for common side effects on both OSes. No OS sandbox or untrusted format safety claim. Complex observations always partial with fixed coverage gaps; reviews verify matching coverage/result and hash. Reference graph stays incomplete; Office relationship counts do not constitute edges.

Adapter availability is explicit and checked before source bytes are opened. The browser uses the authenticated configuration capability list to offer supported document actions and displays partial coverage, omitted parts and unresolved relationship counts for both ephemeral and saved analysis. No raw values or external URLs are rendered. Coverage detail is cleared with scoped evidence.

Schema v7 adds append-only sensitivity review revisions and typed orthogonal positive/suspected tags, migrating legacy single reviews with unknown tags. Each correction is bound to the exact latest evidence digest and latest review ID; a fresh matching read is mandatory. Missing tags are unknown, never proof of absence. History is scoped to the latest observation in the latest finalized inventory; page cursors bind the evidence digest. Tags are operator findings distinct from detector counts and never grant use rights or egress. Legacy table retained as historical migration evidence. Secure retention/deletion, corporate taxonomy customization and verified multi-user reviewers remain pending.

The browser builds review tags from authenticated capability codes, displays unknown by default and sends only explicit suspected/present findings. A correction starts from the current review, includes the prior review ID and confirms before reread; history pages bind the evidence digest. Session/source/scope changes clear controls and historical values. Synthetic tests directly attempt blocked worker file writes, socket creation and child process launch and verify Linux resource limits; this is not a native sandbox escape assessment.

Schema v8 records per-scan ancestor-chain validation, cache hit, revalidation and fallback counters. Checkpoint-local sibling ancestor caching retains fresh per-item metadata and directory enumeration; all chains are checked again before checkpoint publication. Savepoint rollback and uncached retry preserve conservative failure handling on changes. No cross-checkpoint or cross-scan cache; no timestamp-based subtree skipping or evidence reuse. Still not a hostile-concurrency sandbox or provider change-journal implementation.

Version-pair comparison requires explicit confirmation, two distinct read-permitted members of the complete latest scoped family, and matching family digest. Both files are read with revision-verified open handles under a 1 MiB/file bound; hashes and actual byte equality are reported separately. A bounded UTF-8 casefolded word-trigram set Jaccard observation is optional; short or unsupported text abstains. No raw text, persisted result, semantic inference, automatic designation or mutation approval. No new dependency.

Browser version-pair comparison is separate from the metadata-only designation workflow and explicitly confirms each bounded read. Result selection is tied to the opened family/current snapshot and cleared when the comparison selection, source, scope or session changes. No raw content rendered. Report view exposes checkpoint efficiency counters.

The ancestor-cache optimization is limited to the trusted-static-copy profile; a directory may be replaced transiently between the initial and final checks, so it is not a security boundary or guarantee against concurrent path traversal. A failed final check rolls back speculative database observations and falls back to uncached verification. No source content is read by this metadata scan. Benchmark chain counts separately from filesystem syscalls and wall-clock throughput.

SQLite v9 stores append-only organization context revisions keyed by current configuration scope, source and stable user-selected key. Fact, preference, policy note and hypothesis are disjoint categories; provenance and exact predecessor/confirmation required. Withdrawal hides current note, not historical rows. Context notes are unverified operator declarations, never effective policies. Deterministic conversation uses a finite bilingual grammar and fixed read-only metadata queries; no arbitrary SQL/commands or content opening, scoped latest finalized inventory, read and AI deny filtering, row/result budgets, explicit omitted/partial coverage and no live ACL claim. Context retrieval is a separate explicit intent. No model or egress.

Browser organization notes use an explicit confirmation, exact scope and prior ID. History may be opened by stable key, including withdrawn entries; stale revisions fail rather than overwrite. Finite conversational requests return typed structured data rendered with text nodes and bounded tables. No general Markdown/HTML interpreter, automatic prompt injection or model invocation. Source/scope/session changes clear state, including in-flight results via epochs.

Fixed interview topics are returned as inert key/category metadata; localized prompts in the browser merely guide explicit operator input. Additional finite analytics tools aggregate permitted top-level file paths and overlapping naming feature counts (explicit version suffix, extension, whitespace, underscore, hyphen, leading dot). They do not infer lineage or taxonomy. The same read/AI filtering and row limits apply before aggregation.

Analytics aggregates can be partial even on a completed inventory: read/AI deny filters, unsupported entries, the 25,000-row cap and result limits are separate limitations. Context retrieval remains explicit and does not influence any operational policy or automatically enter a model prompt. Historical observations do not constitute live effective-access evidence.

SQLite v10 adds explicit immutable directional delta materialization for complete same-scope/root inventory pairs. One transaction validates the scope and storage bounds and inserts parent/changed-path rows; rollback on failure, idempotent repeated requests. Read-only compare transparently reuses indexed rows when available, otherwise derives the same metadata delta. Global cache bounds limit pairs, changed rows and UTF-8 path bytes; no automatic deletion. This optimizes repeated reconciliation queries, not source traversal or content revision identity.

Synthetic benchmark module creates only nonexistent workspaces. Fixed-seed manifest, paginated inventory truth, unchanged/modified rescan and full dynamic/materialized delta equality are checked, with byte verification outside timed analysis. Reports measured single-sample timings, platform/runtime and DB size, with cache and memory limitations explicitly stated.

The December 2026 [roadmap review](ROADMAP_REVIEW.md) preserves the original architecture/security contract, distinguishes implemented preview features from phase-exit acceptance, and prioritizes closure of local safety and quality gaps before model/plan execution capabilities.

State recovery is CLI-only: consistent SQLite backup into a new private workspace child, bounded copy/hash, quick_check and foreign-key validation, final manifest digest. Explicit recovery staging reproduces the verified database in a new directory without activating it. Current policy/scope mismatch is observable, and even a matching revision number does not prove freshness. No source recovery, automatic policy rollback, active DB replacement, retention deletion, offsite copy or encryption. Trusted static workspace assumption and cooperative phase deadlines remain.

SQLite v11 adds a scoped, paginated diagnostic event window: committed job state transitions, checkpoint counts, elapsed milliseconds and fallback indicator, with a 128-event per-job retention cap. Event insertion and diagnostic pruning share the job transaction. Failed operations are not recorded as committed events; legacy jobs expose incomplete history. No path or raw exception fields. Backup readers accept v10/v11; staging never upgrades or activates old state automatically.

The optional HTTP server separates LocalGuard/Sessions and security headers into http_security.py, strict Pydantic request types into api_models.py, and routing/orchestration into server.py. Existing names remain imported by server.py for compatibility; no endpoint or security semantics changed. Focused security tests complement existing ASGI and browser tests.

The state activation/retention design is recorded in STATE_RECOVERY_AND_RETENTION.md. A staged backup cannot safely establish an independent current policy/revocation anchor; active recovery and state deletion remain blocked pending the specified validation and approval gates.

Frontend uses native ES modules served from an explicit same-origin asset allowlist: translations.js holds the bilingual dictionary, organization-ui.js owns organization/query view state and controls, app.js owns the shared session, operation gate and other controllers. No bundler, new dependency or API contract change.

Browser tests share a fresh synthetic workspace/server/browser fixture; independent checkpoint-resume and two-source context/withdrawal journeys run separately from the integrated policy/session cleanup journey. No fixture state crosses test cases.

Evidence/permission/extraction/sensitivity/dependency views and version views now own their local state in evidence-ui.js and versions-ui.js. Request parameter helpers are pure; controllers receive common session/operation services. The composition root coordinates all clear/re-render operations, while API calls retain the existing session/scope epochs.

The final modularization in this increment reduces the composition root from 836 to 311 lines. Native ES modules remain under the fixed asset allowlist and same-origin CSP; no third-party JavaScript, bundler or independent authentication state introduced. Three Chromium journeys validate integrated cleanup, independent checkpoint recovery and two-source context lifecycle.

Rehearsal uses the same verified backup copy boundary, fixed v10/v11 table allowlist, deterministic ordered row/column hashes, transactional migration and post-migration integrity/reference checks; manifest emitted only after preservation checks and original backup re-verification. No active state activation. The migration engine refuses nonempty unversioned databases and foreign-key failures on schema upgrades.

Retention impact assessment is a CLI-only, read-only current-scope scan query. Fixed SQL counts known references including shared delta links and protected policy/evidence/decision dependencies. All results abstain until independent authority/holds/recovery and dependency gates exist. No deletion token or execution path; no raw source paths/content.

Priority B starts with explicit CLI selection for a new workspace: root order, canonical paths, observed directory identities, destination and limits bind a preview digest. Creation revalidates the preview, refuses existing workspaces/overlaps/aliases detected by native identity and writes only the new configuration. No policy carry-over or source scan. Trusted-copy assumption and alias/mount/TOCTOU limitations remain; no effective ACL or filesystem-locality assertion. A separate varied 10k synthetic benchmark exercises wide directories, Unicode, sizes and metadata reconciliation.

Recorded scan-root device/inode observations are now required for historical reconciliation, including cached materialized deltas. Root replacement and unknown identity abstain; path-derived source/item IDs alone do not prove continuity. CLI/API source status exposes per-root comparison to the selected finalized snapshot without absolute paths or native identifiers. It checks directory components but not contents/effective ACL or filesystem locality. No schema change.

Targeted change observations are a separate CLI read-only path: explicit bounded operator hints, latest complete scope-bound baseline, root/parent identity checks, scan/read policy before access, two metadata observations with parent stability, fixed result categories. They never enter scan history or refresh document evidence. Unknown/new parents abstain and ordinary full scanning is the fallback for complete coverage; no provider change token assumed.

B1 graphical setup runs a dedicated loopback ASGI application bound at launch to one new destination and ordered candidate roots. Distinct setup cookie/token, existing LocalGuard, strict index-only request contracts, serialized preview/create, recorded root and parent identity checks, explicit digest confirmation and one successful creation per process. No audit routes or credential/state transfer. Native web assets are separate, all paths rendered literally; no arbitrary filesystem browser or source content reads.

A separate diagnostics UI controller renders scoped historical issue rows, live root identity observations and committed job events through authenticated read-only APIs. Issue queries use a bounded cursor tied to a finalized scan and an observed visible parent; restricted paths are redacted before serialization. No raw exception or unrestricted path probing. View/session transitions invalidate pending diagnostic responses and clear displayed data.

### C1 extraction batch state (schema v12)

An explicitly approved ordered list of at most 128 observed item IDs and 32 MiB of approved source bytes creates a durable batch bound to the latest finalized inventory, current policy scope and extraction contract version. Metadata-only preview redacts rejected revision data; every confirmed step rechecks admission and commits one verified extraction, its historical derived evidence and graph edges, and its item disposition in one transaction. Rejected/partial/pending items never imply clearance or complete coverage. Cancellation retains committed evidence, no automatic driver or deletion. See EXTRACTION_BATCH_CONTRACT.md. Backup/rehearsal now supports v10/v11/v12; fixed table allowlists and logical preservation checks include the two new tables, retention assesses their references. No activation or source mutation.

Authenticated batch API and separate browser controller use scoped job discovery, exact preview approval and explicitly confirmed ordinal-bound steps. The existing HTTP body cap reduces web selection to 96 IDs. UI clears data on root/session/scope/inventory changes; no unattended extraction. Bounded historical graph coverage counts read-denied, unobserved, reference-not-evaluated, limited/truncated observations and latest recorded edges; never proves graph completeness or absence. No additional schema or dependency.

### Parser transport hardening

The trusted parser worker uses a bounded full-duplex pipe driver (64 KiB chunks, at most 2 MiB + one overflow sentinel retained in the output accumulator), a direct-child deadline, bounded kill/reap and thread cleanup, no stderr capture, and the existing minimal environment. This replaces unbounded subprocess stdout buffering before size validation. Invalid, duplicate-key, nonfinite or excessively nested JSON fails closed; schema validation remains unchanged. This is not process-tree containment or a filesystem/network sandbox. The existing worker audit hook and Linux limits remain defense in depth; isolated research containers are separate from production. No new dependency or evidence schema change.

### Experimental kernel-confined text profile

The internal run_worker(..., isolation='linux_x86_64_text_v1') path supports only TXT and Markdown on nonroot Linux x86-64 CPython. It preloads fixed codecs and parser code, applies existing resource limits, sets no_new_privs, installs an empty Landlock ruleset (ABI >=3, filesystem rights through truncate; ABI >=5 includes device ioctl), and loads a default-EPERM seccomp allowlist through the trusted system libseccomp.so.2. No source bytes are consumed before setup succeeds. The parent supplies bounded stdin/stdout pipes and sanitized environment; no source paths or extra descriptors. Kernel denials of open/stat/list/socket/fork/signaling are tested without Python audit hooks. Unsupported platform/format/setup fails closed, no fallback. No runtime pip dependency; host kernel and system library must be trusted and compatible. This is intentionally a narrow single-process text experiment, not a production sandbox for arbitrary native code, Office/PDF, other OSes, inherited descriptors, kernel vulnerabilities or side channels. Default extract/evidence/batch routes do not select it; os_sandbox remains false. Integration requires explicit scoped policy, before-read admission and persisted adapter/isolation identity plus platform acceptance. Dedicated CI must actually execute probes, not skip. See https://docs.kernel.org/6.14/userspace-api/landlock.html and https://man7.org/linux/man-pages/man3/seccomp_rule_add.3.html.

### Opt-in scope-bound text isolation

The optional top-level TOML extraction_isolation = "linux_x86_64_text_v1" binds the required profile into the inventory scope digest. Omission retains historical behavior and historical digests. Unknown values reject configuration. Re-scan after changing this setting; old-scope evidence and batch approvals do not transfer. The authenticated config response reports requested profile and statically admissible extensions (not a kernel availability guarantee); batch preview is metadata-only and rejects complex formats or unsupported platforms. Each extraction checks the policy and format before source open, runs an empty-input preflight under the exact profile, then opens the authorized source and invokes a fresh independently confined worker. Preflight success is not cached and does not guarantee later setup; if actual setup fails after the parent has read approved bytes, there is no fallback or observation. The successful isolation identity is included in evidence payload/digest and re-review comparison. No SQLite migration, no GUI policy edit, no new Python dependency. This setting governs extraction only, not duplicate hashing/version comparison or other read operations; default os_sandbox remains false. No claim of hostile-input safety or Office/PDF/Windows support.

### Experimental Office isolation profile

The additional explicit TOML value linux_x86_64_office_v1 preserves the original text-only profile and uses its identical kernel allowlist. It admits TXT, Markdown and selected OOXML adapters, not PDF. The separate worker preloads trusted stdlib ZIP/expat and fixed UTF-8/CP437 codecs, exercises deterministic in-memory compressed synthetic packages, applies Landlock/seccomp, repeats all three fixed parser self-tests under confinement, then consumes bounded stdin. Each scoped read still performs an empty text preflight using the same Office worker (including all confined self-tests); the actual worker repeats the setup independently. No arbitrary path or candidate code is loaded; no new allowed syscalls, no new dependencies. Existing format limits, rejection categories and partial coverage remain; unavailable setup rejects without fallback. Scope digest, batch approval and evidence identity distinguish the two profiles. Dedicated Linux CI must compare all Office gold fixtures with baseline output/rejections and record partial batch evidence. Remaining limits: trusted kernel/system libraries and initialization, native parser implementation and side channels, host platform acceptance, other content operations and PDF/Windows isolation. This is not a blanket hostile-input safety guarantee.

### Experimental PDF isolation profile

The distinct optional TOML value linux_x86_64_pdf_v1 admits text, Markdown and PDF, not Office. The entire profile requires the exact existing optional pypdf version and supported Linux architecture, even for text. Fixed visible/blank/FlateDecode fixtures warm the trusted parser before confinement; repeat expected observations under the identical Landlock/seccomp allowlist before reading stdin. The empty text preflight executes these same self-tests; actual child independently confines itself. No additional syscalls or Python dependencies, no PDF metadata/annotation coverage adoption, no guarantee that every supported PDF font/filter/encoding can initialize without late imports. Such cases reject or retain existing partial semantics; no unconfined retry. Dedicated optional-package CI compares six historical PDFs, one compressed fixture and a genuinely encrypted generated fixture against baseline including exact rejection categories, and verifies persisted partial batch evidence. No general hostile-input or other content-read safety claim.

### Combined format isolation policy

linux_x86_64_formats_v1 is a separate scope-bound opt-in, not a new kernel allowlist or a process loading every parser. Deterministic format dispatch selects the existing minimal text/Office/PDF profile. The before-read preflight and actual worker use that same profile; both must succeed, with no fallback. PDF requires exact optional pypdf only for PDF dispatch; missing PDF support leaves text/Office admitted subject to their own kernel probes. Capabilities report the statically admitted extension-to-profile mapping, never a successful kernel probe. Evidence binds both configured and effective identities; re-review compares both. Existing profile digests and evidence payloads remain unchanged. No general untrusted-input or Windows claim. Mixed batch integration CI is mandatory.

# DocRefactor

Local-first, human-supervised document inventory and organization for existing
enterprise file stores. Intended for operators evaluating explicitly authorized,
trusted, read-only copies and developers reproducing synthetic workflows.

**Development preview (0.1.0a1).** The restricted model-free pilot and MVP were
accepted with reservations on 2026-12-13. The restricted model-free v0.2.0
scope was accepted for local evaluation on 2026-12-16; the installed package
remains 0.1.0a1 and no v0.2.0 release has been authorized. See the
[acceptance record](docs/V2_CONSOLIDATION.md#restricted-v020-scope-acceptance-2026-12-16).
Audit and planning work on Windows/Linux within
the documented profiles. Experimental native execution is limited to one or two
independently approved moves on a compatible separate standalone restored
derivative on nonroot Linux/WSL. Originals and backup are never mutation
operands. No production deployment, native Windows execution, external models,
enterprise connectors or live inference are authorized. Do not run these examples
on real or production data.

## Choose a workflow

| Goal | Start here |
| --- | --- |
| Try the local browser UI | [Fictional MVP demo](#local-browser-interface-optional) |
| Use the CLI without a model | [Quick start](#quick-start) |
| Install offline from reviewed trial artifacts | [Offline trial installation](#install-from-a-development-wheel) |
| Explore, classify and organize a fictional collection | [MVP walkthrough (Spanish)](docs/MVP_START_ES.md) |
| Repeat the accepted restricted pilot | [Pilot guide (Spanish)](docs/PILOT_START_ES.md) |
| Prepare an explicitly selected source | [Source selection](#graphical-setup-separate-local-process) |
| Review extraction, taxonomy, planning and historical evidence | [Technical and command reference](docs/README_TECHNICAL_REFERENCE.md) |
| Rehearse approved native recovery | [Restricted Linux/WSL trial](docs/MVP_TRIAL_ES.md) |
| Understand implementation and current limitations | [Architecture](docs/ARCHITECTURE.md), [status](docs/DEVELOPMENT_STATUS.md), [active plan](docs/DEVELOPMENT_PLAN.md) |

## Installation from source

Requirements: Git, Python 3.11 or 3.12 (CI targets; 3.12 for the accepted
trial profiles), trusted local storage and an authorized checkout. The core
runtime has no dependencies; the optional server profile installs browser
server dependencies. Package installation may require network access to the
configured package source. No model, GPU or paid service is required.

Windows PowerShell, from a parent directory for a new checkout:

```powershell
git clone https://github.com/DOKOS-TAYOS/docrefactor.git
cd docrefactor
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[server]"
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m docrefactor --help
```

Linux/WSL Bash:

```bash
git clone https://github.com/DOKOS-TAYOS/docrefactor.git
cd docrefactor
python3.12 -m venv .venv
.venv/bin/python -m pip install ".[server]"
.venv/bin/python -m pip check
.venv/bin/python -m docrefactor --help
```

For CLI-only use, install `.` instead of `".[server]"`. Review the intended
revision and its exact-head checks before using any development checkout.
Stop if any command fails. The following workflows assume an installed checkout
and use its own Python interpreter, without activating the environment.
Use fresh workspace names; never reuse an existing demo or discard evidence.

## Quick start

Create a new fictional five-file demo, validate the configuration, scan metadata
and print the inventory report. From the checkout root:

```powershell
.\.venv\Scripts\python.exe -m docrefactor demo synthetic-demo
.\.venv\Scripts\python.exe -m docrefactor check synthetic-demo/docrefactor.toml
.\.venv\Scripts\python.exe -m docrefactor scan synthetic-demo/docrefactor.toml
.\.venv\Scripts\python.exe -m docrefactor report synthetic-demo/docrefactor.toml
```

```bash
.venv/bin/python -m docrefactor demo synthetic-demo
.venv/bin/python -m docrefactor check synthetic-demo/docrefactor.toml
.venv/bin/python -m docrefactor scan synthetic-demo/docrefactor.toml
.venv/bin/python -m docrefactor report synthetic-demo/docrefactor.toml
```

The demo creates fictional files and a ground-truth manifest in a new directory.
The scan writes local workspace state, not source documents. Output is JSON:
0 success, 1 operational/configuration failure, 2 command usage error, 3 partial
scan. Partial coverage is not clearance. Repeated scans preserve observations.
Use [the pilot guide](docs/PILOT_START_ES.md) for before/after source verification.

## Local browser interface (optional)

With the server extra installed, launch the larger representative fictional
MVP demo from the checkout root. The destination must not exist. Use a private,
unrecorded interactive terminal with `DOCREFACTOR_UI_TOKEN` unset.

```powershell
.\.venv\Scripts\python.exe -m docrefactor serve-demo fictional-mvp
```

```bash
.venv/bin/python -m docrefactor serve-demo fictional-mvp
```

Choose a fresh strong random ASCII token (32–256 characters) in a password
manager, enter it at the hidden terminal prompt, then open the printed loopback
URL (default http://127.0.0.1:8765). Sign in with the same token and explicitly scan. Expected fictional inventory:
19 files and 8 directories including root. Follow [the guided MVP journey
(Spanish)](docs/MVP_START_ES.md) to explore recorded paths, review bounded local
evidence, compare sibling files and save a blocked plan. Sign out and stop the
server with Ctrl+C. Do not share the token, record the terminal, expose the
server through a proxy or bypass policy.

To reopen the same demo after stopping it, do not recreate it:

```powershell
.\.venv\Scripts\python.exe -m docrefactor serve fictional-mvp/docrefactor.toml --prompt-token
```

```bash
.venv/bin/python -m docrefactor serve fictional-mvp/docrefactor.toml --prompt-token
```

The legacy spelling `--generate-token` remains accepted as an alias for
`--prompt-token`; both require hidden input in a private interactive terminal
with the relevant token environment variable unset. Tokens are never printed.
Without either flag, the existing environment-token or hidden-prompt behavior
remains available. The existing browser workflow is authenticated, single-operator and loopback
only. A saved plan is not execution approval. For a separate demonstration of
partial inventory and plan refusal, follow the restricted demo in the MVP guide.

## Scoped inventory navigation

After the successful CLI demo scan, run these model-free historical queries
from the checkout root:

```powershell
.\.venv\Scripts\python.exe -m docrefactor tree synthetic-demo/docrefactor.toml --root 0 --parent engineering --limit 50
.\.venv\Scripts\python.exe -m docrefactor search synthetic-demo/docrefactor.toml report --root 0
.\.venv\Scripts\python.exe -m docrefactor extraction-readiness synthetic-demo/docrefactor.toml
```

```bash
.venv/bin/python -m docrefactor tree synthetic-demo/docrefactor.toml --root 0 --parent engineering --limit 50
.venv/bin/python -m docrefactor search synthetic-demo/docrefactor.toml report --root 0
.venv/bin/python -m docrefactor extraction-readiness synthetic-demo/docrefactor.toml
```

Search compares recorded paths/names, not document text. Extraction readiness
reports metadata-only candidates and blockers; it does not open files or grant
read permission. For exact sibling equality, reviewed extraction batches,
evidence, restrictions and plan drafts, see the [detailed command reference](docs/README_TECHNICAL_REFERENCE.md).
Do not approve additional reads or operations merely to make a demonstration pass.

## Graphical setup (separate local process)

For a separately prepared trusted static copy, use the [operator guide
(Spanish)](docs/OPERATOR_GUIDE_ES.md) and [explicit source-selection contract](docs/README_TECHNICAL_REFERENCE.md#explicit-new-source-selection).
Configure only authorized absolute roots and a new workspace outside them.
The CLI selection or separate authenticated setup process does not confer
native permissions or prove read-only status. Confirm the exact selection
digest, stop setup and start audit with a distinct token. Never use setup to
circumvent an existing restriction. Keep state, reports and tokens private.

## Install from a development wheel

For an offline installation use the [pilot bundle](docs/PILOT_START_ES.md)
or [MVP trial guide](docs/MVP_TRIAL_ES.md) for the corresponding profile.
Only use the reviewed candidate's Distribution and scale artifact after its
exact-head CI and distribution checks have passed. Extract to a new private
directory, inspect REVISION.txt and verify SHA256SUMS.txt before installing
from the included wheelhouse. Hashes are integrity evidence, not signatures.
Artifacts expire and are not GitHub Releases. No production installer is claimed.

The [development-wheel instructions](docs/README_TECHNICAL_REFERENCE.md#install-from-a-development-wheel)
describe building the wheel from an authorized checkout and the offline server
closure. Retain the originating compatible code and anchors for any native
recovery records; never upgrade or reinterpret an existing recovery journal
blindly.

## Models and execution limits

The default and accepted workflows are model-free. Optional local inference
research has no admitted product runtime. Do not download models, enable AI
grants, send content to endpoints or invoke research controls merely to install
the software. See [local inference contract](docs/LOCAL_INFERENCE_CONTRACT.md),
[model evaluation](docs/LOCAL_MODEL_EVALUATION.md) and the [current development
plan](docs/DEVELOPMENT_PLAN.md) for separate approval gates.

Native execution is distinct from auditing and blocked planning. Read the
[restricted MVP trial](docs/MVP_TRIAL_ES.md) and [state/recovery contract](docs/STATE_RECOVERY_AND_RETENTION.md)
before any authorized native rehearsal. Only the supported separate copy,
exact digest approvals, independently verified anchors and compatible code
identity are eligible. No original-source moves, overwrites, automatic policy
changes or broad batch operations. See [security](SECURITY.md).

## Development

Use a clean checkout, fictional fixtures and the project's required CI. From the
checkout root with the installed environment:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

```bash
.venv/bin/python -m unittest discover -s tests -v
```

See [Contributing](CONTRIBUTING.md) and [distribution acceptance](docs/DISTRIBUTION_ACCEPTANCE.md).
Browser, native isolation and research checks require their documented profiles;
do not infer acceptance from unit tests. Do not run actual inference or use real
data in tests. For updates, inspect `git status`, preserve existing work and
recovery identities, and update a separate clean checkout with reviewed code.

A research-only pypdf 7.4.2 security-patch comparison is proposed separately
from the admitted 7.2.0 profile. On a clean Linux development machine with
Python 3.12, Docker and network access to the pinned public wheels and base
image, run from the checkout root:

```bash
bash research/pdf/patch_candidate.sh
```

The two hash-locked parsers run on generated fixtures with the established
offline nonroot container limits. The experiment compares recorded status and
signal-class observations; a mismatch requires review. It does not update
the installed product or establish recovery-identity compatibility, complete
coverage or product admission. Candidate validation is pending.

## Architecture, contracts and development history

- `src/docrefactor/`: core CLI, model-free analysis, state and optional web interface.
- `tests/` and `scripts/`: synthetic tests, distribution and explicitly scoped recovery tooling.
- `docs/` and `research/`: product specification, contracts, reproducible evidence and research.

[Product specification](docs/PRODUCT_SPECIFICATION.md) · [Architecture](docs/ARCHITECTURE.md) ·
[Acceptance review](docs/PRODUCT_ACCEPTANCE_REVIEW.md) · [Development plan](docs/DEVELOPMENT_PLAN.md) ·
[Development status](docs/DEVELOPMENT_STATUS.md) · [V2 consolidation](docs/V2_CONSOLIDATION.md).

The previous detailed README is preserved as the [historical technical and command
reference](docs/README_TECHNICAL_REFERENCE.md), including the exact originating
revision. It is not the current delivery order. The accepted pilot/MVP and
recovery records retain their original scope, revisions and evidence. This
documentation reorganization does not introduce new functionality or acceptance;
the recipes are derived from existing entry points and guides, not new runtime
results.

<details>
<summary>Previous README section links (historical reference)</summary>

<a id="exact-sibling-equality"></a>
[Exact sibling equality](docs/README_TECHNICAL_REFERENCE.md#exact-sibling-equality) ·
<a id="resumable-metadata-scans"></a>
[Resumable metadata scans](docs/README_TECHNICAL_REFERENCE.md#resumable-metadata-scans) ·
<a id="comparing-finished-scans"></a>
[Comparing finished scans](docs/README_TECHNICAL_REFERENCE.md#comparing-finished-scans) ·
<a id="operation-restrictions-deny-only"></a>
[Operation restrictions (deny only)](docs/README_TECHNICAL_REFERENCE.md#operation-restrictions-deny-only) ·
<a id="native-permission-observations"></a>
[Native permission observations](docs/README_TECHNICAL_REFERENCE.md#native-permission-observations) ·
<a id="preliminary-local-text-analysis"></a>
[Preliminary local text analysis](docs/README_TECHNICAL_REFERENCE.md#preliminary-local-text-analysis) ·
<a id="persistent-derived-evidence-and-sensitivity-review"></a>
[Persistent derived evidence and sensitivity review](docs/README_TECHNICAL_REFERENCE.md#persistent-derived-evidence-and-sensitivity-review) ·
<a id="preliminary-version-families"></a>
[Preliminary version families](docs/README_TECHNICAL_REFERENCE.md#preliminary-version-families) ·
<a id="partial-office-and-optional-pdf-analysis"></a>
[Partial Office and optional PDF analysis](docs/README_TECHNICAL_REFERENCE.md#partial-office-and-optional-pdf-analysis) ·
<a id="orthogonal-review-tags-and-corrections"></a>
[Orthogonal review tags and corrections](docs/README_TECHNICAL_REFERENCE.md#orthogonal-review-tags-and-corrections) ·
<a id="checkpoint-local-metadata-io-optimization"></a>
[Checkpoint-local metadata I/O optimization](docs/README_TECHNICAL_REFERENCE.md#checkpoint-local-metadata-io-optimization) ·
<a id="fresh-version-pair-content-evidence"></a>
[Fresh version-pair content evidence](docs/README_TECHNICAL_REFERENCE.md#fresh-version-pair-content-evidence) ·
<a id="organization-context-and-model-free-conversational-queries"></a>
[Organization context and model-free conversational queries](docs/README_TECHNICAL_REFERENCE.md#organization-context-and-model-free-conversational-queries) ·
<a id="materialized-inventory-differences"></a>
[Materialized inventory differences](docs/README_TECHNICAL_REFERENCE.md#materialized-inventory-differences) ·
<a id="synthetic-scale-verification"></a>
[Synthetic scale verification](docs/README_TECHNICAL_REFERENCE.md#synthetic-scale-verification) ·
<a id="private-state-backup-and-recovery-staging"></a>
[Private state backup and recovery staging](docs/README_TECHNICAL_REFERENCE.md#private-state-backup-and-recovery-staging) ·
<a id="committed-scan-diagnostics"></a>
[Committed scan diagnostics](docs/README_TECHNICAL_REFERENCE.md#committed-scan-diagnostics) ·
<a id="explicit-new-source-selection"></a>
[Explicit new source selection](docs/README_TECHNICAL_REFERENCE.md#explicit-new-source-selection) ·
<a id="targeted-change-observations"></a>
[Targeted change observations](docs/README_TECHNICAL_REFERENCE.md#targeted-change-observations) ·
<a id="native-path-and-permission-capability-boundaries"></a>
[Native path and permission capability boundaries](docs/README_TECHNICAL_REFERENCE.md#native-path-and-permission-capability-boundaries) ·
<a id="bounded-regular-expression-denials"></a>
[Bounded regular-expression denials](docs/README_TECHNICAL_REFERENCE.md#bounded-regular-expression-denials) ·
<a id="file-size-metadata-denials"></a>
[File-size metadata denials](docs/README_TECHNICAL_REFERENCE.md#file-size-metadata-denials) ·
<a id="scoped-historical-reports-and-issue-filters"></a>
[Scoped historical reports and issue filters](docs/README_TECHNICAL_REFERENCE.md#scoped-historical-reports-and-issue-filters) ·
<a id="refresh-strategy"></a>
[Refresh strategy](docs/README_TECHNICAL_REFERENCE.md#refresh-strategy) ·
<a id="opt-in-scale-benchmark"></a>
[Opt-in scale benchmark](docs/README_TECHNICAL_REFERENCE.md#opt-in-scale-benchmark) ·
<a id="synthetic-gold-corpus-evaluation"></a>
[Synthetic gold corpus evaluation](docs/README_TECHNICAL_REFERENCE.md#synthetic-gold-corpus-evaluation) ·
<a id="resumable-extraction-batches-cli"></a>
[Resumable extraction batches (CLI)](docs/README_TECHNICAL_REFERENCE.md#resumable-extraction-batches-cli) ·
<a id="explicit-taxonomy-assessment-d1"></a>
[Explicit taxonomy assessment (D1)](docs/README_TECHNICAL_REFERENCE.md#explicit-taxonomy-assessment-d1) ·
<a id="versioned-taxonomy-state-d2-internal-foundation"></a>
[Versioned taxonomy state (D2 internal foundation)](docs/README_TECHNICAL_REFERENCE.md#versioned-taxonomy-state-d2-internal-foundation) ·
<a id="taxonomy-revisions-cli"></a>
[Taxonomy revisions (CLI)](docs/README_TECHNICAL_REFERENCE.md#taxonomy-revisions-cli) ·
<a id="taxonomy-revisions-local-web-interface"></a>
[Taxonomy revisions (local web interface)](docs/README_TECHNICAL_REFERENCE.md#taxonomy-revisions-local-web-interface) ·
<a id="naming-preference-assessment-d4"></a>
[Naming preference assessment (D4)](docs/README_TECHNICAL_REFERENCE.md#naming-preference-assessment-d4) ·
<a id="explicit-context-re-entry-d5"></a>
[Explicit context re-entry (D5)](docs/README_TECHNICAL_REFERENCE.md#explicit-context-re-entry-d5) ·
<a id="finite-structured-query-presentations-d6"></a>
[Finite structured query presentations (D6)](docs/README_TECHNICAL_REFERENCE.md#finite-structured-query-presentations-d6) ·
<a id="historical-placement-candidates-e1a"></a>
[Historical placement candidates (E1a)](docs/README_TECHNICAL_REFERENCE.md#historical-placement-candidates-e1a) ·
<a id="immutable-blocked-plan-drafts-e1b1"></a>
[Immutable blocked plan drafts (E1b1)](docs/README_TECHNICAL_REFERENCE.md#immutable-blocked-plan-drafts-e1b1) ·
<a id="reversible-local-rehearsal-synthetic-only"></a>
[Reversible local rehearsal (synthetic only)](docs/README_TECHNICAL_REFERENCE.md#reversible-local-rehearsal-synthetic-only) ·
<a id="compare-a-saved-plan-and-inspect-live-metadata"></a>
[Compare a saved plan and inspect live metadata](docs/README_TECHNICAL_REFERENCE.md#compare-a-saved-plan-and-inspect-live-metadata) ·
<a id="hybrid-gateway-rehearsal-offline-fictional-only"></a>
[Hybrid gateway rehearsal (offline, fictional only)](docs/README_TECHNICAL_REFERENCE.md#hybrid-gateway-rehearsal-offline-fictional-only) ·
<a id="enterprise-metadata-protocol-adapters"></a>
[Enterprise metadata protocol adapters](docs/README_TECHNICAL_REFERENCE.md#enterprise-metadata-protocol-adapters) ·
<a id="ai-collection-readiness-assessment"></a>
[AI-collection readiness assessment](docs/README_TECHNICAL_REFERENCE.md#ai-collection-readiness-assessment) ·
<a id="isolated-local-model-research-not-a-product-feature"></a>
[Isolated local model research (not a product feature)](docs/README_TECHNICAL_REFERENCE.md#isolated-local-model-research-not-a-product-feature) ·
<a id="limited-linux-process-access-observations"></a>
[Limited Linux process access observations](docs/README_TECHNICAL_REFERENCE.md#limited-linux-process-access-observations) ·
<a id="windows-dacl-process-token-observations"></a>
[Windows DACL process-token observations](docs/README_TECHNICAL_REFERENCE.md#windows-dacl-process-token-observations) ·
<a id="historical-reference-impact"></a>
[Historical reference impact](docs/README_TECHNICAL_REFERENCE.md#historical-reference-impact) ·
<a id="native-security-observation-preservation"></a>
[Native security observation preservation](docs/README_TECHNICAL_REFERENCE.md#native-security-observation-preservation) ·
<a id="current-acceptance-milestone"></a>
[Current acceptance milestone](docs/README_TECHNICAL_REFERENCE.md#current-acceptance-milestone) ·
<a id="visual-exploration-redesign"></a>
[Visual exploration redesign](docs/README_TECHNICAL_REFERENCE.md#visual-exploration-redesign) ·
<a id="paired-visual-plan-comparison"></a>
[Paired visual plan comparison](docs/README_TECHNICAL_REFERENCE.md#paired-visual-plan-comparison) ·
<a id="focused-visual-audit"></a>
[Focused visual audit](docs/README_TECHNICAL_REFERENCE.md#focused-visual-audit) ·
<a id="visual-reference-neighborhood"></a>
[Visual reference neighborhood](docs/README_TECHNICAL_REFERENCE.md#visual-reference-neighborhood) ·
<a id="local-conversational-workspace"></a>
[Local conversational workspace](docs/README_TECHNICAL_REFERENCE.md#local-conversational-workspace) ·
<a id="l1-visual-acceptance-preparation"></a>
[L1 visual acceptance preparation](docs/README_TECHNICAL_REFERENCE.md#l1-visual-acceptance-preparation) ·
<a id="adjustable-explorer-layout"></a>
[Adjustable Explorer layout](docs/README_TECHNICAL_REFERENCE.md#adjustable-explorer-layout) ·
<a id="explorer-spatial-navigation"></a>
[Explorer spatial navigation](docs/README_TECHNICAL_REFERENCE.md#explorer-spatial-navigation) ·
<a id="shared-light-and-dark-palette"></a>
[Shared light and dark palette](docs/README_TECHNICAL_REFERENCE.md#shared-light-and-dark-palette) ·
<a id="current-roadmap-gate-revision-226"></a>
[Current roadmap gate (revision 2.26)](docs/README_TECHNICAL_REFERENCE.md#current-roadmap-gate-revision-226) ·
<a id="partial-operator-feedback-and-revised-delivery-227"></a>
[Partial operator feedback and revised delivery (2.27)](docs/README_TECHNICAL_REFERENCE.md#partial-operator-feedback-and-revised-delivery-227) ·
<a id="l2a-pure-recovery-prerequisite-assessment"></a>
[L2a pure recovery prerequisite assessment](docs/README_TECHNICAL_REFERENCE.md#l2a-pure-recovery-prerequisite-assessment) ·
<a id="historical-outgoing-reference-coverage-in-preflight"></a>
[Historical outgoing reference coverage in preflight](docs/README_TECHNICAL_REFERENCE.md#historical-outgoing-reference-coverage-in-preflight) ·
<a id="bounded-live-portable-target-name-observation"></a>
[Bounded live portable target-name observation](docs/README_TECHNICAL_REFERENCE.md#bounded-live-portable-target-name-observation) ·
<a id="historical-move-constraint-graph"></a>
[Historical move constraint graph](docs/README_TECHNICAL_REFERENCE.md#historical-move-constraint-graph) ·
<a id="l4a-product-task-baseline"></a>
[L4a product-task baseline](docs/README_TECHNICAL_REFERENCE.md#l4a-product-task-baseline) ·
<a id="l4a-approved-taxonomy-drill-down"></a>
[L4a approved taxonomy drill-down](docs/README_TECHNICAL_REFERENCE.md#l4a-approved-taxonomy-drill-down) ·
<a id="l4a-classification-suggestion-baseline"></a>
[L4a classification suggestion baseline](docs/README_TECHNICAL_REFERENCE.md#l4a-classification-suggestion-baseline) ·
<a id="l4a-historical-reference-suggestion-comparator"></a>
[L4a historical reference suggestion comparator](docs/README_TECHNICAL_REFERENCE.md#l4a-historical-reference-suggestion-comparator) ·
<a id="l4a-classification-development-benchmark"></a>
[L4a classification development benchmark](docs/README_TECHNICAL_REFERENCE.md#l4a-classification-development-benchmark) ·
<a id="local-startup-ergonomics"></a>
[Local startup ergonomics](docs/README_TECHNICAL_REFERENCE.md#local-startup-ergonomics) ·
<a id="semantic-classification-evaluation-preparation"></a>
[Semantic classification evaluation preparation](docs/README_TECHNICAL_REFERENCE.md#semantic-classification-evaluation-preparation) ·
<a id="remaining-deliverables-and-classification-review-discovery"></a>
[Remaining deliverables and classification review discovery](docs/README_TECHNICAL_REFERENCE.md#remaining-deliverables-and-classification-review-discovery) ·
<a id="recovery-proposal-and-preflight-readiness"></a>
[Recovery proposal and preflight readiness](docs/README_TECHNICAL_REFERENCE.md#recovery-proposal-and-preflight-readiness) ·
<a id="l2b-generated-only-manifest-and-native-prerequisite-observations"></a>
[L2b generated-only manifest and native prerequisite observations](docs/README_TECHNICAL_REFERENCE.md#l2b-generated-only-manifest-and-native-prerequisite-observations) ·
<a id="l2b-fixed-generated-workspace-scope"></a>
[L2b fixed generated workspace scope](docs/README_TECHNICAL_REFERENCE.md#l2b-fixed-generated-workspace-scope) ·
<a id="l2b-linux-reconstructable-metadata-observation"></a>
[L2b Linux reconstructable metadata observation](docs/README_TECHNICAL_REFERENCE.md#l2b-linux-reconstructable-metadata-observation) ·
<a id="preview-and-exercise-a-generated-move-of-your-choice-hosted-synthetic-test-only"></a>
[Preview and exercise a generated move of your choice (hosted synthetic test only)](docs/README_TECHNICAL_REFERENCE.md#preview-and-exercise-a-generated-move-of-your-choice-hosted-synthetic-test-only) ·
<a id="preview-explicit-file-moves-without-taxonomy"></a>
[Preview explicit file moves without taxonomy](docs/README_TECHNICAL_REFERENCE.md#preview-explicit-file-moves-without-taxonomy) ·
<a id="save-and-inspect-a-manual-draft"></a>
[Save and inspect a manual draft](docs/README_TECHNICAL_REFERENCE.md#save-and-inspect-a-manual-draft) ·
<a id="check-local-generated-only-linux-isolation-feasibility"></a>
[Check local generated-only Linux isolation feasibility](docs/README_TECHNICAL_REFERENCE.md#check-local-generated-only-linux-isolation-feasibility) ·
<a id="developer-only-local-native-recovery-witness-linux"></a>
[Developer-only local native recovery witness (Linux)](docs/README_TECHNICAL_REFERENCE.md#developer-only-local-native-recovery-witness-linux) ·
<a id="explicit-version-archival-drafts"></a>
[Explicit version archival drafts](docs/README_TECHNICAL_REFERENCE.md#explicit-version-archival-drafts) ·
<a id="explicit-duplicate-archival-drafts"></a>
[Explicit duplicate archival drafts](docs/README_TECHNICAL_REFERENCE.md#explicit-duplicate-archival-drafts) ·
<a id="internal-generated-manual-plan-recovery-linkage"></a>
[Internal generated manual-plan recovery linkage](docs/README_TECHNICAL_REFERENCE.md#internal-generated-manual-plan-recovery-linkage) ·
<a id="developer-only-generated-plan-bound-recovery-profile"></a>
[Developer-only generated plan-bound recovery profile](docs/README_TECHNICAL_REFERENCE.md#developer-only-generated-plan-bound-recovery-profile) ·
<a id="developer-only-generated-restored-copy-move-and-inverse"></a>
[Developer-only generated restored-copy move and inverse](docs/README_TECHNICAL_REFERENCE.md#developer-only-generated-restored-copy-move-and-inverse) ·
<a id="developer-only-generated-worker-interruption-and-restart"></a>
[Developer-only generated worker interruption and restart](docs/README_TECHNICAL_REFERENCE.md#developer-only-generated-worker-interruption-and-restart) ·
<a id="developer-only-fixed-two-operation-restored-copy-batch"></a>
[Developer-only fixed two-operation restored-copy batch](docs/README_TECHNICAL_REFERENCE.md#developer-only-fixed-two-operation-restored-copy-batch) ·
<a id="rehearse-a-user-saved-manual-plan-local-linux-checkout"></a>
[Rehearse a user-saved manual plan (local Linux checkout)](docs/README_TECHNICAL_REFERENCE.md#rehearse-a-user-saved-manual-plan-local-linux-checkout) ·
<a id="prepared-copy-persistent-recovery-experimental-linux-checkout"></a>
[Prepared-copy persistent recovery (experimental Linux checkout)](docs/README_TECHNICAL_REFERENCE.md#prepared-copy-persistent-recovery-experimental-linux-checkout) ·
<a id="execute-and-undo-a-standalone-restored-copy-plan-experimental-linux-x86-64-checkout"></a>
[Execute and undo a standalone restored-copy plan (experimental Linux x86-64 checkout)](docs/README_TECHNICAL_REFERENCE.md#execute-and-undo-a-standalone-restored-copy-plan-experimental-linux-x86-64-checkout) ·
<a id="diagnose-prepared-copy-recovery-artifacts"></a>
[Diagnose prepared-copy recovery artifacts](docs/README_TECHNICAL_REFERENCE.md#diagnose-prepared-copy-recovery-artifacts) ·
<a id="historical-standalone-duplicate-archival-profile-integrated-in-139"></a>
[Historical standalone duplicate archival profile (integrated in #139)](docs/README_TECHNICAL_REFERENCE.md#historical-standalone-duplicate-archival-profile-integrated-in-139) ·
<a id="retain-the-exact-prepared-copy-code-identity"></a>
[Retain the exact prepared-copy code identity](docs/README_TECHNICAL_REFERENCE.md#retain-the-exact-prepared-copy-code-identity) ·
<a id="standalone-version-archival-integrated-in-140"></a>
[Standalone version archival (integrated in #140)](docs/README_TECHNICAL_REFERENCE.md#standalone-version-archival-integrated-in-140) ·
<a id="browser-handoff-for-a-saved-manual-draft"></a>
[Browser handoff for a saved manual draft](docs/README_TECHNICAL_REFERENCE.md#browser-handoff-for-a-saved-manual-draft) ·
<a id="historical-document-review-queue"></a>
[Historical document review queue](docs/README_TECHNICAL_REFERENCE.md#historical-document-review-queue)

</details>

## License

MIT; see [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY_LICENSES.md).

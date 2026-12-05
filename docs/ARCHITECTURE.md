# Architecture and decisions

The target is a modular Python application with SQLite, authenticated FastAPI/Pydantic API and locally served HTML/CSS/TypeScript. Analysis workers have read-only scoped access; parsers run with resource limits and isolation; models provide typed suggestions only. A deterministic egress gateway owns optional cloud credentials, authorization and budget. A separate executor owns explicitly approved reversible writes with durable intent/recovery. No mandatory external service or paid inference.

Current code: core configuration/capabilities, storage schema v1, metadata scanner, synthetic fixture builder and CLI. Each scan commits an immutable observation in one SQLite transaction. Interrupted scans roll back; there is no durable progress/resume yet. Source identity derives from the configured canonical path, item identity from relative path; renames, replacements and physical aliases need later reconciliation. Logical bytes count every file name, including hardlink aliases. Issues mean partial coverage. Root directories count as entries. Unknown ACL/content are explicit. Scan limit counts attempted entries. SQLite is local only; filesystem topology cannot be certified automatically.

Decisions:
- Standard library runtime only for the foundation; defer web and parser dependencies until implemented and reviewed. unittest instead of pytest initially to avoid test dependencies; migrate when richer fixture/property tests justify it.
- Python 3.11 minimum for tomllib; Windows/Linux CI targets. No support guarantee until CI passes.
- Explicit duplicate analysis permits bounded local reads with metadata and directory revision checks; no general-purpose content extraction. No executable actions, cloud adapters or simulated AI output.
- Local read-only trusted copies only; native ACL and reference checks are future work. No source mutation based on metadata or hash alone.
- Future connector methods must declare native identity, pagination, revision, ACL and conditional operation/recovery capabilities. Read and write credentials separated. Unsupported operations fail closed.
- Do not copy private source or reuse unreviewed dependencies, model weights or assets.

Roadmap: finish foundation and deterministic inventory (filters, incremental/resumable jobs, duplicate candidates, authenticated UI), then local extraction and sensitivity/version review, organization context and scoped chatbot, deterministic hybrid egress, plan simulation/approval, isolated recovery-aware executor, enterprise connectors, purpose-bound corpus exports and industrialization. No stage is considered production-ready without its negative tests, OS/provider acceptance and security review.

Schema v2 binds scans to a deterministic configuration scope digest and provides keyset-paginated read-only tree/search queries. Schema v1 observations are retained but are not exposed through scope-bound queries. Exclusions prune matched directories; excluded entries remain represented by coverage issues. The scan exclusion rules are not a full authorization engine, and regex is deliberately absent until resource bounds can be enforced. Query search uses SQLite lower/instr (limited Unicode case handling), not a full-text index.

Duplicate analysis is a separate, explicitly authorized local command over the current scope-bound scan. It groups by immediate parent and byte size in SQLite, streams SHA-256 and confirms equality via byte comparison. The read budget is conservative (reserved bytes, not measured physical IO); large groups and hardlinks abstain. No ACL/reference clearance or removal operations. The path guard is not a hostile-concurrent-filesystem sandbox.

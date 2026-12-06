# Finite structured results (D6)

D5b validated at 475b41271af6b626f712f95a40e95352695388c3 (push 47641280079, PR 47641282819; 36/36 jobs). All four matrix logs 146056027643, 146056027661, 146056027724 and 146056027747 report 339 discovered tests and both new API regressions passing in each 31-test optional server profile. Both browser jobs 146056027430 and 146056036915 ran all 13 tests, including the context re-entry lifecycle. PR #5 merged at 77666d87df4d83e4122bc332ca98fe1aa180b6a8 with exact verified head and no unresolved review findings. Post-merge main CI 47641904425 was queued at D6 start.

D6a adds an optional finite structured presentation to existing model-free ask (raw default unchanged). Trusted scoped analytics remain the only retrieval; one query is projected into literal tables, bounded bar chart counts, top-level folder grouping graph (not dependency/placement), or fixed numeric English summary Markdown. Unsupported intent/format and presentation bounds abstain without payload, retaining evidence status. Explicit scan/scope/root, context/coverage, row limit/omissions/truncation and false authority flags remain attached. Exact integer byte values are decimal strings in tables; chart counts are bounded integers, pattern counts overlap, and graphs use local ordinal IDs, no inferred edges. No arbitrary markup, URLs, scripts, SQL, model output or caller-supplied graph configuration. Exact deterministic validator compares candidate shape and values against trusted answer, rejects extra fields, boolean/integer confusion and tampering; not an external evidence admission gate. Seven synthetic regression methods, no dependencies/schema changes. Authenticated API/browser presentation follows after CI.

## Supported formats

| Format | Intents | Representation |
| --- | --- | --- |
| table | All seven finite ask intents | Closed column codes, literal strings or null. No item IDs. |
| chart | summary, extensions, folders, patterns | Bar chart points with labels and nonnegative count values; not exhaustive. |
| graph | folders | Root to top-level buckets, including "." for files at the root; no folder existence or dependency/placement claim. |
| markdown | summary | Fixed English prose and decimal counts only, no interpolated user text or paths. |

An existing read transaction selects the latest finalized inventory and applies read/AI denials before aggregation. No second retrieval is performed. Context is operator-declared, unverified, not document evidence; it is table-only. The envelope retains current historical status and coverage even on presentation abstention. Counts can be incomplete because of denials, inventory coverage, the 25,000-row cap or 20-result grouping limit. Pattern counts overlap. Graph nodes do not represent native identities, permissions or suggested paths. Bytes are exact decimal strings rather than potentially lossy client numbers.

Maximum table rows are the existing 20 search/group results or 100 current context entries; summary has three rows. Chart at most 20 points; graph at most 21 nodes and 20 edges. Text cells are at most 4,096 characters and the compact ASCII-escaped result at most 512 KiB. Excess limits abstain entirely; no misleading clipped labels. Tables must be rendered as literal text, never HTML or Markdown. No external chart libraries, dynamic expressions or URL resolution. The fixed Markdown template may be displayed as plain text; no arbitrary Markdown parser required.

Validation recomputes from an internal trusted scoped answer and checks exact type/shape/value equality, bounded by the expected shape. It does not authenticate caller-supplied evidence, establish live access, revalidate native identity, or admit arbitrary model output. There is no API for supplied candidate presentations. The browser must validate the active scope/source/scan, discard stale responses, use literal text and finite rendering, and show coverage and abstention (D6b below). Unsupported query grammar remains an error. Real inference and E1 placement remain separate.

Exact-head CI pending.

## D6a acceptance and D6b authenticated presentation

D6a validated at d2af5e2e6a57a9d95331cd57f6f9051b4ad7dd21 (push 47642298177, PR 47642303196; 36/36 jobs). All four push matrix logs 146059211037, 146059211076, 146059211078 and 146059211215 report 346 discovered tests and seven new structured-result regressions passing. Post-D5 main workflows 47641904425 and 47642024124 also passed all 18 jobs each.

D6b exposes the finite presentations through the existing authenticated CSRF/origin-protected /api/ask with optional strict format enum; raw default unchanged. The inventory report now exposes its scope digest. Browser binds query responses to current scope/root/scan and unchanged question/format, checks bounded presentation shape and safety flags, renders literal tables, native meter count bars, a fixed grouping tree with no dependency inference, or fixed English Markdown as literal text. Query edits, source/scope/session change and scan start clear results; stale responses discarded. Coverage, row/result limits, omitted rows and unsupported presentations remain explicit. Adds one API and one browser regression; no schema/dependency changes. Exact-head CI pending.

The browser checks the expected active scope digest from the historical inventory report plus scan/root/query format and local request epoch. It cannot revoke already displayed historical data across tabs; no live-access claim. Graph edges are closed ordinal root-to-bucket edges, not arbitrary supplied visualizations. All external assets, arbitrary markup and executable chart expressions remain excluded.

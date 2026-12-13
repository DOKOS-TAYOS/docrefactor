# Native Windows isolation alternatives: engineering decision point

2026-12-13. Review at integrated main 09ad610e8a6bc871caea9ec6977be1ca64802bc2. Documentation assessment only; not a new experiment, scope grant or acceptance.

## Observed failure and fixed requirements

PR #133 remains unmerged at 197e1cdcea7b8d5dbb569b2e648a7eecab60acd5. CI 49112962735, Windows job 151076738566: the restricted-token CreateProcessAsUserW call with AppContainer security attributes failed with the sanitized category appcontainer_restricted_launch_unavailable. The log does not retain the numeric Win32 error; it establishes neither the cause nor general AppContainer infeasibility. No restricted child was demonstrated by that job. Earlier fixed generated recovery witnesses and Linux non-root WSL acceptance are not variable native Windows acceptance.

Keep the existing contract: filesystem confinement and no network egress enforced by the OS, no elevation/new privilege or weakening of host policy, verified native identity/rights and metadata (including applicable ACLs), bounded derivative only, independently retained recovery anchors, offline rollback and interruption/refusal evidence. Do not change the source or its ACLs to facilitate access. A positive launch alone is insufficient.

## Alternatives reviewed

| Approach | Evidence and limitations | Disposition |
|---|---|---|
| Unpackaged AppContainer / LPAC | Microsoft documents capability-based process and network isolation and dual-principal access checks. The existing restricted launch failed; app-specific ACL access, exact read/write boundary, runtime requirements and metadata preservation remain unverified. | Retain as research candidate only; do not repeat speculative launches or substitute a less restricted token. |
| Restricted token plus job object | Restricted SIDs impose extra access checks on securable objects. This is not independent proof of network denial or exact permitted filesystem paths; desktop/process boundaries and metadata access also require evidence. | Insufficient alone. |
| MSIX AppContainer | Package identity offers a documented deployment route but changes packaging and still requires the same resource grants and native metadata/recovery evidence. Medium-integrity full-trust packaging is not the required isolation. | No adoption or dependency expansion. |
| Create Process In Sandbox / Bound File System | Microsoft's experimental Windows 11 API documents explicit read-only/read-write path rules and AppContainer networking. Public headers are unavailable; support and metadata semantics are unverified, and it still relies on AppContainer. | Not a stable supported replacement. No experimental API adoption. |
| Windows Sandbox / VM | Documented hypervisor isolation and configurable network disablement and host directory mapping. Windows Sandbox excludes Home; its disposable lifetime and mapped-folder metadata/identity semantics do not demonstrate persistent offline recovery on the native host. A VM guest is a different deployment profile. | Not a drop-in native executor; any separate deployment profile needs explicit review and approval. |
| WSL Linux | Existing independently verified bounded Linux derivative under the admitted non-root WSL profile on Linux filesystem. Not Windows host native rights/ACL or native recovery parity. | Retain existing bounded support only. |

## Decision and evidence needed

No independently demonstrated replacement satisfies all gates today. The current native Windows blocker stays open; #133 must not merge. No extra privileges, ACL broadening, networking exceptions, experimental runtime, deployment setup or further speculative launch authorized by this review. A future feasible candidate must document its supported OS editions/builds and stable interfaces, positive and negative confinement with independent token and rights observations, metadata roundtrip, fail-closed interruption and offline inverse on generated fixtures, and exact-head native acceptance. Record diagnostics without exposing paths, tokens or private data. Do not weaken existing CI.

Maintainer decision required before changing release scope: (A) retain both-platform native parity as a release prerequisite and defer release while Windows is blocked; or (B) separately review a narrower experimental release profile with Windows read-only audit/planning and the admitted bounded Linux executor only, leaving native Windows FR requirements open. Neither option implies immediate release, completion of M1, or human acceptance. Until an explicit decision, keep the current requirements and continue only independently useful work within existing authorization.

## Primary references (consulted 2026-12-13)

- Microsoft Learn, [Launch an AppContainer](https://learn.microsoft.com/en-us/windows/win32/secauthz/implementing-an-appcontainer) and [AppContainer isolation](https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation).
- Microsoft Learn, [Restricted Tokens](https://learn.microsoft.com/en-us/windows/desktop/SecAuthZ/restricted-tokens).
- Microsoft Learn, [AppContainer for legacy apps](https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-for-legacy-applications).
- Microsoft Learn, [Create Process In Sandbox APIs](https://learn.microsoft.com/en-us/windows/win32/secauthz/createprocessinsandbox), experimental Windows 11 requirement.
- Microsoft Learn, [Windows Sandbox](https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/) and [configuration](https://learn.microsoft.com/en-us/windows/security/threat-protection/windows-sandbox/windows-sandbox-configure-using-wsb-file).

These sources establish documented mechanisms and limitations, not a successful DocRefactor test.

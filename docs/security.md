# Security and safety assessment

Memory Rescue is experimental and runs a privileged controller. It can pause processes, reclaim memory and, when opted in, terminate applications. Users can lose unsaved work, experience interrupted services or remain unable to use their desktop during memory pressure. Observation mode is the installation default, but does not guarantee recovery. This is an initial threat assessment and next-step plan, not a security audit or a claim that the tool is safe against every attack.

## Trust boundaries and risks

The root controller accepts requests over the system D-Bus; local processes can address its bus name. It inspects user sessions and process/cgroup identities, controls eligible application scopes, stores privileged state and coordinates per-user GNOME settings. A compromised controller or package could have system-wide consequences. Local malicious users or applications may try to abuse interfaces even without administrator authorization.

| Risk and potential impact | Existing safeguards and remaining work |
|---|---|
| Incorrect pause, reclaim or termination can interrupt applications or lose data. Pausing alone does not free memory. | Observation is default; automatic modes are opt-in, with a bounded emergency termination budget. Validate under constrained VM pressure, crashes, slow reclaim, multi-user workloads and real applications before wider distribution. |
| A local caller could misuse D-Bus operations, exhaust the controller, target another user's processes or exploit privileged code. | The controller derives caller identity from D-Bus, gates configuration through polkit and checks sessions and target ownership. Independently review every method, caller and authorization boundary; test malformed, repeated and concurrent requests, resource exhaustion and cross-user calls. Do not assume a same-user malicious process is distinguishable from its user. |
| PID reuse, scope replacement, ownership changes or concurrent operations could redirect an action. | Identity and ownership are revalidated and control files are pinned. Audit all check/use boundaries and add adversarial race tests in disposable scopes, including session and process turnover. |
| Corrupted state, symlinks or failures during a crash, upgrade or removal could leave applications paused or alter settings. | Root-owned state, pause ownership and guarded removal are implemented; GNOME setup verifies identities and settings and can fail closed. Test corruption, symlink races, partial writes, crashes, reboot, offline users, recovery and uninstall. The documented concurrent GNOME settings writer race remains. |
| A vulnerability in the privileged controller, dependencies, package scripts or a compromised release pipeline could grant elevated access. | The service has systemd restrictions and bounded capabilities; CI pins actions and restricts publishing permissions. Review whether each capability and writable path is necessary, audit dependencies and supply chain, review package scripts and release permissions, and investigate signing and provenance. Current checksums detect corruption, not a malicious replacement. |
| Sensitive diagnostic data could leak through status, logs, issue reports or artifacts. | Avoid credentials, process arguments, environments, runtime state and raw host logs in contributions. Review log contents, access controls and retention; provide a redaction guide before collecting reports broadly. |

Preserve kernel and systemd OOM protections. No intervention should target broad slices or infer isolation from application names. Existing controls and tests reduce risk but do not establish complete protection. See [architecture](architecture.md), [decisions](decisions.md), [validation](validation.md), and [uninstall](uninstall.md).

## Priorities before wider distribution

1. Establish and verify a private vulnerability reporting channel and response ownership, then publish reporting instructions. Until then, do not put exploit details or sensitive logs in public issues.
2. Obtain independent review of the privileged service, system D-Bus methods, polkit, identity validation, state, GNOME integration and release pipeline. Triage findings and track fixes separately.
3. Complete the constrained-VM and multi-user safety tests in [roadmap](roadmap.md), including adversarial cases above, crash recovery and guarded uninstall. Record results and limitations.
4. Review least privilege, dependency and release integrity, including a signing and provenance strategy, before claiming wider support.

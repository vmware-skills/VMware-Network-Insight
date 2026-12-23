<!-- mcp-name: io.github.vmware-skills/vmware-network-insight -->

MCP onboarding: [positioning, connections, safety and audit](https://github.com/vmware-skills/marketplace/blob/main/docs/mcp-guide.md).
# VMware Network Insight

<!-- weekly-highlights:2026-12-07:start -->
## This week — 7–13 December 2026

Based on main and published releases at the time of this update.

- Published the first 0.1.0 beta: nine read-only CLI/MCP operations for API version, entity search, flows, applications, application flow summaries and reported problems.
- Includes explicit target/window/cursor evidence, token-only local configuration, TLS, Policy/audit and caller roles. It adds no remediation or arbitrary REST execution.
- Appliance, SaaS, AI Hub and autonomous-model acceptance remain unverified. Local contract, loopback TLS, package and family checks passed; beta availability is not production-compatibility certification.

See [release notes](RELEASE_NOTES.md) for details.
<!-- weekly-highlights:2026-12-07:end -->

**0.1.0 beta — published; appliance validation is pending.**
A read-only skill, CLI and MCP component for vRealize Network Insight / Aria
Operations for Networks, complementing the VMware operations skill family.

Search entity references, inspect traffic flows, browse saved applications and
source-reported problems, and collect application flow summaries. Nine MCP tools
have nine guarded/audited CLI twins. Queries keep target, source ID, window,
collection time and pagination evidence. Missing observations are never health,
reachability or root-cause verdicts.

## Install the beta

Requires Python >=3.10 and uv:

```sh
uv tool install vmware-network-insight==0.1.0
vmware-network-insight --help
vmware-network-insight doctor
vmware-network-insight mcp
```

For development from this checkout:

```sh
uv sync --locked
uv run vmware-network-insight --help
uv run vmware-network-insight doctor
uv run vmware-network-insight mcp
```

The pinned manifests use the published 0.1.0 beta. An MCP host can launch it as follows:

```json
{"mcpServers":{"vmware-network-insight":{"command":"uvx","args":["--from","vmware-network-insight==0.1.0","vmware-network-insight-mcp"]}}}
```

See [setup](skills/vmware-network-insight/references/setup-guide.md),
[CLI](skills/vmware-network-insight/references/cli-reference.md),
[capabilities](skills/vmware-network-insight/references/capabilities.md) and the
[canonical skill](skills/vmware-network-insight/SKILL.md).

## Workflows

- Application slowdown: resolve the application, inspect its group flow summary
  in a fixed window, then collect independent Aria metrics and Log Insight logs.
- Unexpected communication: search Flow/VM entities, inspect exact flow IDs and
  source/destination evidence; hand any authorized configuration change to NSX.
- Network incident: list source problems and read their details; submit bounded
  observations and gaps to Debug. A reported problem is not a confirmed cause.

## Safety and evidence

Only reviewed on-prem read endpoints are implemented. Search QL uses POST but
queries rather than mutates infrastructure. No arbitrary REST execution, token
issuance, configuration writes, SaaS API fallback, webhooks or telemetry exist.
An operator supplies a locally stored NetworkInsight API token; the helper neither
mints nor revokes it. TLS verification is on by default; disabling it is a local
lab exception. Redirects are refused. Token rotation requires server restart.
Every remote CLI/MCP call uses existing vmware-policy guards and audit. Network
MCP exposure reuses authenticated family transport and caller-role restrictions.
Use a least-privilege platform account; tool annotations are not authorization.

Responses have a 2 MiB source limit, a default 50/max 200 rows, and explicit
source-cursor or local-group paging. Keep filters/window unchanged across cursors;
stop at null. Tool text is sanitized and credential-scrubbed, but entity names,
IP addresses and traffic evidence may be sensitive: share only authorized data.
Unknown schemas, denied/unsupported calls and oversized pages produce errors,
not empty success. Recommendations are untrusted source text, never commands.
No appliance version, AI Hub compatibility, autonomous workflow quality or token
savings are established by contract/fixture tests.

## Troubleshooting

These are anticipated API/configuration failure branches, not claimed field incidents:
missing target/token → run local doctor; 401 → renew token externally and restart;
403 → request read permission; 404 → rediscover the exact ID and check API support;
unknown schema → preserve a sanitized sample for compatibility review; oversized
response → narrow the query/window. Retry count is bounded and repeated transient
failures open a temporary circuit. No alternate target/backend is selected.

## Companion skills

Monitor: vSphere identity/inventory. Aria: performance/capacity. Log Insight: logs.
NSX / NSX-Security: configuration/remediation. Debug: evidence ledger and reports.
Pilot: explicitly authorized workflows through each component's own MCP guards.
Identical names across products do not prove shared identity; correlate typed IDs
and compatible time windows. This component does not automatically call companions.

## Project status and license

Community-maintained; not affiliated with or endorsed by VMware/Broadcom.
MIT. Source: https://github.com/vmware-skills/VMware-Network-Insight.
Official interface sources and
unverified boundaries are recorded in [API contract](skills/vmware-network-insight/references/api-contract.md).

The maintainer reports a separate VCF 9 environment containing NSX and Network
Insight, but no local connection configuration is available. Exact appliance/API
versions and data-source coverage must be measured when access is configured.

Testing: [local tests and validation boundaries](TESTING.md).

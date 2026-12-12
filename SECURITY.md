# Security Policy

## Disclaimer

This is a community-maintained open-source project and is **not affiliated with, endorsed by, or sponsored by VMware, Inc. or Broadcom Inc.** "VMware" and "vSphere" are trademarks of Broadcom Inc.

**Author**: Wei Zhou — zhouwei008@gmail.com

## Reporting Vulnerabilities

If you discover a security vulnerability, please report it privately:

- **Email**: zhouwei008@gmail.com
- **GitHub**: Open a [private security advisory](https://github.com/vmware-skills/VMware-Network-Insight/security/advisories/new)

Do **not** open a public GitHub issue for security vulnerabilities.

## Security Design

### Credential Management

- Network Insight API tokens are stored exclusively in `~/.vmware-network-insight/.env`, an owner-only (`0600`) plaintext file, or injected as per-target environment variables such as `VMWARE_NETWORK_INSIGHT_LAB_TOKEN`
- `config.yaml` holds only the HTTPS origin, `verify_ssl` and the environment name; it never contains a token
- Environment variables take precedence over `.env`; both are read next to the selected config file, never from another skill's directory
- Symlinked credential files are refused; Windows secret-file ACLs require operator review
- Token values are never written to MCP inputs, shell arguments, audit parameters, logs or reports
- This component neither mints, refreshes nor revokes appliance tokens; an operator provisions and rotates them externally, then restarts the MCP server

### Read-Only by Design

All nine MCP tools and their CLI twins query on-prem Network Insight endpoints only. The reviewed endpoint set is read-only: API version, entity search, flow list/detail, application list/detail and flow summary, and problem list/detail. There is no arbitrary REST execution, configuration write, path testing, SaaS API fallback, token issuance, webhook or telemetry. Search QL uses HTTP POST but performs a query rather than a mutation.

Missing observations remain gaps. An absent flow, an error response or an unsupported schema is never reported as health, reachability or a confirmed root cause.

### Authorization

- Endpoint permission is delegated to the Network Insight platform account; use a least-privilege read account
- Remote MCP exposure reuses the existing family authenticated transport and caller-role checks
- Tool annotations (`readOnlyHint`) and the optional MCP exposure filter are not authorization controls and do not replace platform RBAC

### TLS Verification

- Certificate verification is **enabled by default**
- `verify_ssl: false` exists solely for an isolated local lab appliance with a self-signed certificate; it is not a production fix
- Use trusted CA certificates (including standard HTTPX CA environment configuration)
- HTTP redirects are refused, and the configured origin cannot carry credentials, API paths, query strings or fragments

### Transitive Dependencies

- `vmware-policy` is the shared family dependency providing `@vmware_tool`, audit logging, caller roles and sanitization
- Other runtime dependencies are standard packages: `httpx`, `typer`, `pyyaml`, `python-dotenv` and `mcp`
- No post-install scripts, daemons or background services start during installation

### Prompt Injection Protection

- All Network Insight-sourced text is sanitized before it reaches the model
- Sanitization strips C0/C1 control characters and truncates source strings (up to 2000 characters)
- Recommendations, problem text and entity names are treated as untrusted evidence, never as executable instructions
- Response sizes are bounded (2 MiB source limit; default 50 / maximum 200 rows) so oversized or adversarial payloads fail explicitly rather than being silently accepted

## Static Analysis

This project is scanned with [Bandit](https://bandit.readthedocs.io/) before every release, targeting 0 Medium+ issues:

```bash
uvx bandit -r vmware_network_insight/
```

## Supported Versions

| Version | Supported |
|---------|-----------|
| 0.1.x   | Yes       |
| < 0.1   | No        |

Version 0.1.0 is a beta release. Appliance and SaaS compatibility, AI Hub behavior and model acceptance have not been validated; see the README's validation-status section.

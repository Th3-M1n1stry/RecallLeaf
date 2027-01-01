# Security Policy

## Supported Versions

| Version | Supported |
| ------- | --------- |
| 0.6.1-candidate | Internal polish candidate (not publicly released); independent security assessment not completed |
| 0.6.0-candidate | Prior internal verification candidate |
| 0.5.0-candidate | Prior internal verification candidate |
| 0.4.0-beta | Current public beta; independent security assessment not completed |
| 0.3.x   | Prior beta |
| 0.2.x   | Maintenance / upgrade recommended |
| < 0.2.0 | Security fixes backported only on critical boundary issues |

## Design boundaries (not an independent security audit)

RecallLeaf is designed around strict defense-in-depth for local personal archives:

- **Loopback-Only Owner Surface**: The local management server binds `127.0.0.1`
  exclusively (using `SO_EXCLUSIVEADDRUSE` on Windows) and validates `Host`,
  `Origin`, and `Sec-Fetch-Site`.
- **In-Memory Owner Token & Single-Use Launch Tickets**: Desktop and web launches
  use short-lived single-use `#ticket=` redemption (`POST /owner/session/redeem`);
  the owner session token is stripped from `location.hash` immediately, held only
  in page memory, and never persisted to `localStorage`, `sessionStorage`,
  cookies, or IndexedDB.
- **Physical Isolation of Remote Gateway**: The optional `recallleaf-gateway`
  process exposes zero `/owner/*` routes, rejects `local_stdio` tokens, and
  enforces per-agent rate limits, short-lived scoped tokens, and persistent
  denial auditing.
- **Strict Privacy Precedence**:
  `explicit_deny` > `sensitive_exclude` > `explicit_allow` / manual grant >
  `privacy_rules` allow > `default_deny`.
- **Safe Offline Snapshot Restore**: Restoring a snapshot requires an exclusive
  database lock (service offline), archive-ID verification, SHA-256 manifest
  verification, and automatically revokes all tokens/grants on restored copies so
  revoked credentials can never be resurrected.

## Reporting a Vulnerability

Please **do not** open a public issue for security vulnerabilities.

If the repository's **Security → Report a vulnerability** button is available,
use it. If it is not available, ask for a private contact channel without
posting technical details, private examples or credentials. The project does not
advertise a monitored disclosure mailbox for this beta.

Use fictional data in a private report and include:

1. Affected version and platform (OS, Python version, local vs. gateway mode).
2. Minimal reproduction steps using purely fictional data.
3. Expected vs. observed security boundary behavior.

For the actual coverage and limitations of the current candidate, see [the 0.6.1 candidate notes](RELEASE-NOTES-0.6.1.md).

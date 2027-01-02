# Security and privacy

Export Replay is a test build. Scoped tests and protective controls are not an independent penetration test, regulatory audit, or compliance certification.

## Where data goes

| Path | Data boundary |
| --- | --- |
| Hosted browser workspace | Static HTML from Vercel; selected transaction files go into a Blob worker in the user's browser. The workbench does not upload records to an API, call AI services, or persist transaction history. |
| Local Python app / CLI | CSV bytes are processed by a local Python process and in-memory SQLite. |
| Legacy demo | The public sample endpoint accepts predefined fictional case names only. It is separate from the browser workspace. The legacy demo has page-view analytics; normal hosting requests can also create access logs. |
| User-controlled downloads | CSV, XLSX and recipe JSON are saved on the user's device. These are not securely erased by resetting the workspace. Names and mappings may themselves be sensitive. |

The [deployment configuration](vercel.json) sends a dedicated CSP for the hosted workspace: network connections blocked (connect-src 'none'), hash-allowlisted scripts/styles, Blob workers, no external fonts, no form submission or framing. The standalone HTML also embeds a CSP; the HTTP policy adds frame-ancestors 'none'. No runtime CDN is required.

## Protective controls and limitations

- **Untrusted Excel:** preflight ZIP central/local headers, expansion limits and CRC before parsing. Refuse unsupported archive layouts, macros, external links, ambiguous OOXML escapes, hidden/merged data and mapped formulas. These guards do not make every possible malicious spreadsheet safe.
- **Numerical integrity:** validate exact IDs, dates and amounts. No implicit rounding. A narrowly eligible proposed amount requires an explicit matching approval bound to validated rows in a single temporary worker. An input/mapping edit, cancel, completion or five-minute expiry discards that worker.
- **Read-only SQL:** use an isolated copy, query-only mode, one SELECT/WITH statement, maximum 100 output rows and a timeout; scratch results cannot change the verified verdict.
- **Spreadsheet evidence:** CSV formula-like text is prefixed with an apostrophe; this may not survive saving/reopening or all spreadsheet import modes. XLSX untrusted text uses explicit text cells, not formulas. Preserve identifiers as text.
- **Memory lifecycle:** reset or reload clears normal application session state; it is not a guarantee of physical-memory zeroization. The browser/OS, extensions, and downloaded files are outside these controls.
- **Availability:** resource limits and timeouts can refuse legitimate large workbooks. The documented [data contract](docs/data-contract.md) is intentional; do not weaken bounds simply to accept a file.

No application API keys are required. If optional integrations are added later, keep credentials in environment variables, never source code; the repository already ignores .env and .env.* alongside private input formats and local exports. Ignore rules are not a substitute for reviewing what is staged.

Use synthetic or non-sensitive data during validation. Before using any client material, agree on its scope, consent, secure handling, evidence delivery and retention. Do not attach confidential files to GitHub or initial business enquiries.

## Reporting an issue

Use a minimal fictional reproduction and state the expected versus observed result, browser/Python version, and commit. Do not publish exploitable details, client data, keys or personal identifiers in a public issue. For a sensitive vulnerability, contact the maintainer privately using the [project's public contact](README.md#reconciliation-support) and agree on disclosure. No confidential data is needed to begin a report.

For release checks and remaining security validation, see [verification and release checklist](docs/verification.md).

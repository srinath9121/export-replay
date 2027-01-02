# Export Replay changelog

Substantive changes merged into the default branch, not a semantic-version release schedule. Dates match Git history. See the [repository history](https://github.com/srinath9121/export-replay/commits/main/) for exact diffs.

## 2027-01-02 — Browser-local workspace maturation

| Change | Merged evidence |
| --- | --- |
| Kept navigation visible; counted record monetary evidence once across multiple findings. | [#14](https://github.com/srinath9121/export-replay/pull/14) |
| Added shared Python/browser CSV cases and size/row boundaries. | [#15](https://github.com/srinath9121/export-replay/pull/15) |
| Added optional exact composite invoice identity (supplier/branch and record ID). | [#16](https://github.com/srinath9121/export-replay/pull/16) |
| Hardened route-specific CSP and CSV spreadsheet-formula protections. | [#17](https://github.com/srinath9121/export-replay/pull/17) |
| Improved narrow-screen controls; four-finding accounting pilot and one-click invoice sample. | [#18](https://github.com/srinath9121/export-replay/pull/18), [#19](https://github.com/srinath9121/export-replay/pull/19) |
| Added bounded values-only XLSX import, mixed CSV/XLSX, mapping recipes and local Excel evidence export. | [#20](https://github.com/srinath9121/export-replay/pull/20) |
| Automatically previewed ordinary Excel layouts, disclosing worksheet/header selection and row counts. | [#21](https://github.com/srinath9121/export-replay/pull/21) |
| Made Compare guide users to missing required fields. | [#22](https://github.com/srinath9121/export-replay/pull/22) |
| Explicit near-paisa precision review; simplified upload, mapping, shared amount meaning, findings filters, mobile evidence and report download. | [#23](https://github.com/srinath9121/export-replay/pull/23) |
| Visible paged mobile precision cards, accurate row/expanded-content errors, bound reuse of validated rows during approval and reproducible 100,000-row stress test. | [#24](https://github.com/srinath9121/export-replay/pull/24) |

PR #24 deployed as [abba755](https://github.com/srinath9121/export-replay/commit/abba755f207ff74b84281bf35b34848776489e88). See the [verification report](docs/verification.md) for measured evidence and remaining validation.

## 2026-12-31 to 2027-01-01 — Home and browser workspace

- [#13](https://github.com/srinath9121/export-replay/pull/13): local ledger workbench, mapping, SQLite WASM comparison, read-only SQL, evidence and undo/redo.
- [8471168](https://github.com/srinath9121/export-replay/commit/8471168): editable architecture diagrams.
- [854a633](https://github.com/srinath9121/export-replay/commit/854a633): browser workbench published.
- [cf27da5](https://github.com/srinath9121/export-replay/commit/cf27da5): secure Vercel preview and removal of README prices.
- [718c5b0](https://github.com/srinath9121/export-replay/commit/718c5b0), [7f4f59f](https://github.com/srinath9121/export-replay/commit/7f4f59f): dedicated legacy demo URL and new workbench Home as default.

## 2026-12-30 — Interactive proof and comparison

- [#10](https://github.com/srinath9121/export-replay/pull/10): buyer-focused landing page and dual-audience documentation.
- [#11](https://github.com/srinath9121/export-replay/pull/11): sample traps for equal totals, amount drift and ID formatting.
- [#12](https://github.com/srinath9121/export-replay/pull/12): visual ledger comparison and linked sample evidence.

## 2026-12-21 to 2026-12-26 — Reproducible local checks

- [#2](https://github.com/srinath9121/export-replay/pull/2): MIT license and contribution notes.
- [#3](https://github.com/srinath9121/export-replay/pull/3): SQL regression demonstrating a broken join with matching totals.
- [#4](https://github.com/srinath9121/export-replay/pull/4), [#5](https://github.com/srinath9121/export-replay/pull/5), [#6](https://github.com/srinath9121/export-replay/pull/6): buyer-oriented sample and technical documentation.
- [#7](https://github.com/srinath9121/export-replay/pull/7): explicit CSV format preparation, preview and normalization collision guards.
- [#8](https://github.com/srinath9121/export-replay/pull/8): optional scoped CSV identity.

## 2026-12-09 to 2026-12-14 — Original Python/SQLite engine

- [e97d841](https://github.com/srinath9121/export-replay/commit/e97d841): initial Export Replay v1.
- [8a3a2f1](https://github.com/srinath9121/export-replay/commit/8a3a2f1): reproducible 10,000-row benchmark.
- [70ed5a4](https://github.com/srinath9121/export-replay/commit/70ed5a4): sample-only hosted demo.
- [#1](https://github.com/srinath9121/export-replay/pull/1): exact INR amount comparison and public replay.
- [858e8ec](https://github.com/srinath9121/export-replay/commit/858e8ec): simplified local workflow and raised CSV limits.

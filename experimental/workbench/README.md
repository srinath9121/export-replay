# Experimental browser-local ledger workbench

A browser-local preview of the Home + Workspace workflow. The generated standalone HTML is also published as the Vercel workbench preview; it is not a production-certified audit service.

## Try on your computer
1. Open `index.html` in a modern Chromium browser, or from the repository root run `python -m http.server 8767 --directory experimental/workbench` and open `http://127.0.0.1:8767`. Use **synthetic or non-sensitive** files during testing.
2. Click **Choose two CSVs** and use `fixtures/original.csv` and `fixtures/report.csv`, or select the built-in example.
3. Confirm the ID, date, and amount columns and click Compare files. Expect 3 findings and a ₹0.01 total difference for the provided fixture (1 missing payment ID, 1 repeated ID, 1 changed amount).
4. Search, sort and inspect the original row evidence. Review findings; Undo/Redo toggles review decisions without changing the result. Back to files retains the selected CSVs/mappings. If unchanged, Return to results preserves review decisions. A file/column edit invalidates the old result, requires confirmation, and clears review history. Undo/Redo mapping selections never automatically reconfirms.
5. Download findings, including original/report filenames, source lines, integer-paise amounts, signed differences, review status. Each affected record’s monetary totals and signed difference appear only on its first finding row; further findings retain their own evidence but leave monetary cells blank. Summing the difference column yields the net difference for affected records, not a claim of recovered cash. Import IDs as text in spreadsheet software to preserve leading zeros. CSV text fields that could be interpreted as formulas (including full-width variants) are prefixed with an apostrophe. Import the file with ID and scope columns as text; saving and reopening a CSV can remove formula protections in some spreadsheets. Do not treat the apostrophe as universal protection. The advanced SQL editor queries an isolated read-only database copy, with row and time caps. Its result cannot change the verified verdict.

Try the [synthetic CA pilot](../../docs/ca-pilot.md) for a scoped invoice example, including phone file-picker and download checks.

## Boundaries and known gaps

UTF-8 CSV, 3–128 uniquely named columns, max 5,000,000 bytes and 50,000 rows per file. Confirmed identical meaning of ID/date/INR amount required. Nonnegative decimal INR amount (up to 12 whole digits and 2 fractional digits), valid ISO date. Invalid fields stop the check. Exact IDs and original physical line numbers retained; no implicit normalization. Optional scope (supplier or branch ID) must be explicitly mapped in both files or neither. Scoped comparisons use an unambiguous JSON pair and reject blank scope values; the evidence CSV adds separate scope_id and invoice_id columns. Repeated composite keys remain duplicates. The encoded key, including JSON punctuation, must fit 256 characters. Repeated IDs flagged rather than merged; amount checks require unique IDs with matching dates. No Excel import, GST/payout semantics, multi-line aggregation, billing, AI, telemetry or history database. Do not treat matched totals or a reviewed finding as proof of a correct accounting return. The engine is in development and is not production-certified.

File parsing/SQLite run in a time-bounded Blob Web Worker; sql.js 1.13.0 is bundled for offline use with its original license. No remote assets; both standalone HTML and hosted HTTP policies constrain scripts/styles by exact SHA-256 and block network connections. The local file does not implement a secure memory wipe; downloaded evidence remains on your device. Session data is held in memory and cleared on restart/reload (not a guarantee of memory zeroization). Test with synthetic data until security and privacy verification is complete.

## Security boundary

The hosted workbench is a standalone client, not a CSV-upload API. Selecting files sends data only to a local Blob worker. The workbench has no application-level persistent storage or telemetry. Its CSP blocks network connections; the legacy `/api/demo` endpoint accepts fictional sample names only. Normal page requests may still produce hosting access logs.

The SQL editor receives an isolated database copy, enables SQLite query-only mode, accepts one SELECT/WITH statement, limits output to 100 rows and terminates the worker on timeout. Reset invalidates the result and clears the visible session but cannot guarantee physical-memory erasure. Browser/OS compromise, extensions, spreadsheet save/reopen behavior, and downloaded files are outside this protection. This is scoped verification, not an independent penetration test or compliance certification.


## Build and checks
- `python experimental/workbench/build.py` — generate standalone HTML from checked-in sources and vendor files.
- `node experimental/workbench/test-engine.cjs` — regressions including broken vs clean, exact one-paisa delta, date mismatch, malformed CSV, leading zeros, oversized and invalid UTF-8 input, read-only SQL, 10,000 rows and high-amount precision.
- `node experimental/workbench/test-parity.cjs` - 37 shared CSV comparisons, including three scoped cases of findings, IDs, first six evidence lines per side, counts and integer-paise totals (Python parsing versus browser SQLite), including 50,000 rows and exact 5,000,000-byte inputs. Python permits ID-only mode and larger inputs, and marks invalid amounts as not checked; browser mapping rejects invalid dates, amounts and empty inputs. These intentional acceptance differences are outside parity.
- `python -m unittest discover -v` — existing Python test suite.
- Desktop browser verification: sample comparison, search, sort, mapping, review/reopen, undo/redo, back with unchanged state, stale-result invalidation, report download, read-only SQL, reset.
- Desktop Chrome at 345 CSS px: source/report file controls, mapping, comparison and evidence/SQL tabs stayed inside the viewport; primary controls measured 44px high. Wide ledger scroll stays inside its pane. At 417px, the prior build produced a completed synthetic CSV download whose two findings and zero net difference were checked on disk. A physical Android/iOS file picker and download remain unverified.
- Before production certification: broader real-format validation, accessibility and security review, low-end/mobile benchmarks, native mobile file and download verification, real-user validation. Set per-route HTTP CSP instead of relaxing the existing global policy.

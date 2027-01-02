# Local Python engine and legacy sample demo

[Back to the current product README](../README.md) · [Browser workspace guide](user-guide.md)

This guide preserves the separate Python 3.11+ CSV workflow, sample benchmarks and SQL regression example. Its input limits and behavior are not identical to the browser workspace.

## Explore the sample cases

The compare check in step 02 offers three one-click, sample-only traps: equal totals hiding a missing and repeated ID, a ₹25 amount change for one matched order, and an ID-format mismatch requiring an explicit mapping. It displays the computed sum comparison, actual SQLite findings and original CSV lines. The public endpoint still accepts only predefined sample names, not client CSVs.

| Try a case | What it shows |
| --- | --- |
| **Daily shop check** | Three of four shops have reported. Add the missing Kukatpally file and rerun the check: **3 of 4 → 4 of 4**. |
| **Equal totals, different orders** | Four rows and ₹3,307.50 on both sides, yet order `4103` is missing and `4102` repeats. Open either finding to see the original sample rows. |
| **240-order daily report** | Each of four fictional shops has the same subtotal in both exports. The order IDs still reveal 3 missing, 2 repeated, and 1 extra. Download the [source fixture](../vercel-demo/public/samples/source-240.csv) and [report fixture](../vercel-demo/public/samples/report-240.csv) to check the evidence. |
| **10,000-row amount check** | Six matched orders change by ₹25.00 each. Open a finding to see both rows. [Try the amount check](https://export-replay.vercel.app/demo.html#amounts). |

The legacy web demo runs the same Python checks as the local app, but accepts **only built-in fictional cases**. It has no file upload. For user-selected files, use the browser-local workbench or local Python app, and during testing use only synthetic or non-sensitive data.

## Try it in a minute

Use Python 3.11 or newer. No packages or API keys are needed.

```powershell
git clone https://github.com/srinath9121/export-replay.git
cd export-replay
```

**Local app for your own CSVs:** Run the command below from the repository folder, then open [http://127.0.0.1:8765](http://127.0.0.1:8765). The server runs on your computer and keeps uploads in memory.

```powershell
python .\export_replay_app.py
```

**Daily shop check:** Pick a sales date and list the expected shop IDs, one per line. Select one UTF-8 CSV per shop. Each data row must have the matching `store_id` and `order_date` (`YYYY-MM-DD`). A missing or empty file does not confirm zero sales; add a shop to the zero-sales list only if you have independent confirmation.

**Compare order IDs:** Choose a source and report for the same shop and date range, with one row per order. Click **Inspect rows** to see the evidence or **Download CSV** for a CSV of findings and line references.

**Check INR amounts too:** Find this under **Comparison options**. Turn it on only for two order-level CSVs covering the same shops and date range and using the same definition of total (for example, both include tax and shipping). Both files need `order_date` (YYYY-MM-DD) and `order_total_inr` (plain non-negative decimals with at most two decimal places). Order IDs repeated on either side are skipped for amounts. Blank or invalid amounts and mismatched dates are marked as not checked. [Shopify's raw order export](https://help.shopify.com/en/manual/fulfillment/managing-orders/exporting-orders) can contain one row per item, so prepare a one-row-per-order export before comparing it.

This four-row replay was inspired by [Daton's documented batch-boundary issue](https://help.sarasanalytics.com/en_US/2026/daton-january-2026). The equal totals, sample IDs, and repeated order are fictional additions.

## Try the local CSV upload

Download the two synthetic files: [source CSV](../example-source.csv) and [report CSV](../example-report.csv). On each GitHub file page, use **Download raw file**. In the local Python app, pick the source and report files, leave both ID columns set to `order_id`, and click **Compare files**.

Both files have four rows and total ₹3,307.50. The report still omits order `4103` and repeats order `4102`. There are no extra IDs. In this ID-only example, dates and amounts make the rows easier to inspect; optional amount comparison is a separate check. These are made-up orders, not records from Daton.

## 10,000-row reconciliation benchmark

Open **More sample checks** and run **10,000-row reconciliation benchmark** to run the benchmark without downloading any files. To try the upload flow, use the [benchmark source CSV](../benchmark-source.csv) and [benchmark report CSV](../benchmark-report.csv). Each has **10,000 synthetic order rows** across four fictional stores and 30 days, with dates, amounts in INR, and statuses. Download both from GitHub and compare them with `order_id` selected for each file.

| Discrepancy | Planted in the files | Detected by the current app |
| --- | ---: | --- |
| Orders missing from the report | 12 | 12/12 |
| Extra order IDs in the report | 5 | 5/5 |
| Repeated IDs in the report | 7 | 7/7 |
| Amount changes on otherwise matched orders | 6 | 6/6, with amount checking on |
| Status changes on otherwise matched orders | 4 | 0/4 (not implemented) |

Both files still have 10,000 rows: the 5 extra IDs and 7 repetitions offset the 12 missing ones. The amount and status changes are on IDs that occur once in each file. Run **10,000-row amount check** for all six amount changes. Status changes are still outside the check.

Run the benchmark check to verify the files, planted discrepancies, and the app's ID and amount results. To regenerate the exact CSVs, add `--write`; it writes only the two benchmark filenames.

```powershell
python .\benchmark.py
```

## Local Python CSV limits

- Compare UTF-8 CSVs with up to 10 MiB and 50,000 data rows per file, whichever comes first. The separate shop check accepts up to 16 files, 2 MiB and 25,000 rows per file, and 4 MiB total.
- The shop check verifies which shops reported for the selected date, not whether their files contain every order. IDs are compared as written, including leading zeroes. The optional amount check compares exact paise for unambiguous same-date matches. Neither check verifies status, refunds, or orders missing from both inputs.
- Local uploads are not saved or sent online. Findings downloads contain order IDs and line references, not raw rows. Keep real exports, findings, and screenshots out of this repository.

## Prepare two comparable CSV formats

The optional local command-line preparation step maps exact column headings before
using the same SQLite comparison engine. The original files are never modified.
IDs remain exact by default, including leading zeroes.

Inspect the supported arguments, then try the preview on the fictional sample files first:

```powershell
python .\prepare_csv.py --help
python .\prepare_csv.py example-source.csv example-report.csv
python .\prepare_csv.py example-source.csv example-report.csv --compare
```

For two agreed formats with different headings, map them explicitly. In this
illustrative example, only the source IDs have a known `INV-` prefix:

```powershell
python .\prepare_csv.py source.csv report.csv --source-id "Invoice Number" --report-id "Order ID" --source-prefix "INV-"
```

Preview is the default; it shows the mapping, counts all changed IDs, and lists
up to ten examples. Review the mapping and use the same files and options with
`--compare` only when the transformed IDs are known to identify the same records.
Optional `--trim-ids` and `--uppercase-ids` apply to both inputs; a selected
source or report prefix must be present on every row. Transformation order is
trim, remove the exact prefix, uppercase. No leading-zero or general punctuation
removal is performed. If two distinct original IDs in either file collapse to
one ID, comparison is blocked; identical repeated IDs remain duplicate findings.

For an INR amount check, add all four exact headings: `--source-date`,
`--source-amount`, `--report-date`, and `--report-amount`. The dates must be
YYYY-MM-DD and the two amount columns must mean the same thing. Blank values
remain uncheckable, not zero. Findings show original IDs and physical CSV line
ranges, even for quoted multiline records. The JSON output stays in the local
terminal: do not share it publicly if the IDs are confidential. Exit codes:
0 for a preview without collisions or comparison with no findings, 1 for
comparison findings, 2 for blocked or invalid input.

If invoice numbers are reused across branches or suppliers, map a second
identity column on each side:

```powershell
python .\prepare_csv.py source.csv report.csv --source-id "Invoice Number" --report-id "Order ID" --source-scope "Branch" --report-scope "Store"
```

The pair (scope ID, invoice ID) is matched exactly, so invoices `0045` at
Ameerpet and Madhapur remain separate. Both files must supply the scope; it
is preserved as written, and the ID transformations apply to the invoice
component only. Blank scopes and composite keys longer than 256 encoded
characters are rejected; findings report the original scope and row references.
Use `--compare` only after reviewing the preview and agreeing on the identity
and date-range semantics.

This is one-row-per-ID (or one row per scope and ID) CSV preparation, not GST
reconciliation, line-item aggregation, marketplace settlement calculation, or
an automatic ID matcher. Even a collision-free mapping requires confirmation
that the IDs represent the same records.

## Repository structure and verification

| Path | Role |
| --- | --- |
| `export_replay_app.py` | Local HTTP server and in-memory verification engine (port 8765). |
| `prepare_csv.py` | Explicit CSV schema/ID mapping and local comparison CLI. |
| `benchmark.py` | Synthetic 10,000-row generator and benchmark verifier. |
| `check_sql_replay.py` | SQL regression harness: broken, fixed and reordered. |
| `vercel-demo/` and `api/` | Interactive sample-only demo and preview (port 8766). |
| `test_*.py` | Unit and integration tests; run from the repository root. |

```powershell
python -m unittest discover
python -m unittest -v test_export_replay_app test_vercel_demo
```

## How the comparison works

Python compares the list of expected shops with the shops found inside the received CSVs, using the contents rather than filenames. For the order comparison, Python tracks original line numbers. In-memory SQLite uses `EXCEPT` in both directions for missing and extra IDs and `GROUP BY` with `HAVING COUNT(*) > 1` for repeated IDs. The web demo sends a case name to [the sample-only endpoint](../api/demo.py), which calls the same Python checks.

Run the regression checks with synthetic data:

```powershell
python -m unittest discover -v
```

## Catch a SQL report regression

This local example runs two SQLite queries on fictional payments, then sends their CSV output through the same comparator as the app. No database setup is needed.

```powershell
python .\check_sql_replay.py broken
python .\check_sql_replay.py fixed
python .\check_sql_replay.py reordered
```

Both the baseline and broken report have three rows totaling ₹1,550. The broken join matches payment `102` twice and drops `103` because it has no label. The check names both IDs and exits with code 1. The fixed query keeps unlabeled payments and allows at most one label match per payment. The fixed and reordered cases exit with code 0.

This is a local example, not an installed CI check. It shows what to compare before replacing a report query; it does not prove both queries are correct if the baseline is wrong.

## Try the web demo locally

```powershell
python .\vercel-demo\preview.py
```

Open [http://127.0.0.1:8766](http://127.0.0.1:8766) directly in your browser while the command is running. This version has the same sample-only restrictions as the hosted demo.

## Hosting

Vercel deploys this repository from `main`. The main URL opens the browser-local Home; the original sample demo remains available at `/demo.html`. [The deployment config](../vercel.json) serves the sample demo, fictional fixtures, the sample-only API and a separate experimental workbench preview with a restrictive, route-specific content security policy. The workbench has no application telemetry, network uploads, external database or API keys.
The public demo uses [Vercel Web Analytics](https://vercel.com/docs/analytics/privacy-policy) for page views.
The tracked page URL excludes query strings and fragments. Analytics does not receive CSV contents or sample clicks. The local app and preview do not use analytics.

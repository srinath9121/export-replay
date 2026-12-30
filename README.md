# <img src="vercel-demo/public/logo.svg" width="32" height="32" alt="" /> Export Replay

**Check before you send. Matching grand totals do not prove your report is right.** A missing order and a duplicate can offset each other. Export Replay compares source and report CSVs with deterministic checks for missing IDs, repeated IDs and changed amounts down to the paisa when the rows are comparable.

**Built for:**
- **Small CA and accounting firms:** compare comparable invoice and purchase-register exports.
- **Multi-branch retail shops and B2B operations teams:** verify daily shop sales and comparable vendor order reports.
- **D2C and e-commerce teams:** compare like-for-like order exports; payment gateway and settlement rules need a separately agreed scope.

[Try the live sample demo](https://export-replay.vercel.app/) · [Book a Sample Audit](mailto:msrinath9700@gmail.com?subject=Export%20Replay%20audit%20enquiry) · [Run locally](#try-it-in-a-minute)

## Why this exists

Missing orders, repeated IDs and changed amounts can hide inside matching subtotals. In the fictional four-order case, the source and report both contain four rows and total ₹3,307.50. Yet the report leaves one order out and counts another twice.

| Order ID | Source export | Report export | Finding | Difference |
| --- | ---: | ---: | --- | ---: |
| `4103` | ₹799.00 | — | Missing | −₹799.00 |
| `4102` | ₹799.00 | ₹799.00 × 2 | Repeated | +₹799.00 |
| `4101` | ₹1,250.00 | ₹1,250.00 | Matched ID | ₹0.00 |
| `4104` | ₹459.50 | ₹459.50 | Matched ID | ₹0.00 |
| **Grand total** | **₹3,307.50** | **₹3,307.50** | **Net variance** | **₹0.00** |

In a separate 10,000-row synthetic sample, `ORD-00511` changes from ₹5,306.66 to ₹5,331.66 (+₹25.00). These are fictional discrepancies, not customer losses.

## Need this run on your real files?

If you don’t want to prepare columns or run Python yourself, choose a fixed-scope reconciliation service.

| Package | Price | What you receive |
| --- | --- | --- |
| **Starter Sample Audit** | ₹1,499 / $39 one-time | One historical month, two comparable CSVs (up to 5,000 rows per file), a discrepancy report with original row references. |
| **5-Day Audit & Reusable Setup** | From ₹4,999 (international $149–$299) · one-time | ₹4,999 for two comparable 1:1 invoice or branch CSV formats (or Excel exports converted to CSV), with column/ID mappings and a reusable local runner. Custom multi-line or marketplace formats: ₹7,999–₹9,999, quoted after sample review. |

The starter audit targets 48–72 hours and custom setup targets five days after scope and usable files are confirmed. Multi-line grouping, settlement rules and other provider-specific adapters are scoped only after inspecting representative examples; they are not built-in features. Scope, deliverables, fees and turnaround are agreed before work begins. [See the audit options](https://export-replay.vercel.app/#audit).

1. Describe the source and report formats, date range and matching fields.
2. Agree on scope and safe file sharing.
3. Review the discrepancy report, with original row references and applicable amount differences.

[**Book a Sample Audit →**](mailto:msrinath9700@gmail.com?subject=Export%20Replay%20audit%20enquiry&body=Hi%20Srinath%2C%20I%27d%20like%20to%20discuss%20an%20Export%20Replay%20audit.%0A%0AReport%20types%3A%0AApproximate%20row%20count%3A%0A)

**Data stays private.** The public demo accepts built-in fictional samples only; it has no file upload. The local engine processes CSVs in memory, without sending them to cloud databases or third-party AI APIs. For paid work, we agree on safe file sharing, report delivery and retention before receiving files. Downloaded findings are files you control. Do not attach confidential records to the initial enquiry.

## Explore the sample cases

| Try a case | What it shows |
| --- | --- |
| **Daily shop check** | Three of four shops have reported. Add the missing Kukatpally file and rerun the check: **3 of 4 → 4 of 4**. |
| **Equal totals, different orders** | Four rows and ₹3,307.50 on both sides, yet order `4103` is missing and `4102` repeats. Open either finding to see the original sample rows. |
| **240-order daily report** | Each of four fictional shops has the same subtotal in both exports. The order IDs still reveal 3 missing, 2 repeated, and 1 extra. Download the [source fixture](vercel-demo/public/samples/source-240.csv) and [report fixture](vercel-demo/public/samples/report-240.csv) to check the evidence. |
| **10,000-row amount check** | Six matched orders change by ₹25.00 each. Open a finding to see both rows. [Try the amount check](https://export-replay.vercel.app/#amounts). |

The web demo runs the same Python checks as the local app, but accepts **only built-in fictional cases**. It has no file upload. Run the local app for real files.

## Try it in a minute

Use Python 3.11 or newer. No packages or API keys are needed.

**Local app for your own CSVs:** Run the command below from the repository folder, then open [http://127.0.0.1:8765](http://127.0.0.1:8765). The server runs on your computer and keeps uploads in memory.

```powershell
python .\export_replay_app.py
```

**Daily shop check:** Pick a sales date and list the expected shop IDs, one per line. Select one UTF-8 CSV per shop. Each data row must have the matching `store_id` and `order_date` (`YYYY-MM-DD`). A missing or empty file does not confirm zero sales; add a shop to the zero-sales list only if you have independent confirmation.

**Compare order IDs:** Choose a source and report for the same shop and date range, with one row per order. Click **Inspect rows** to see the evidence or **Download CSV** for a CSV of findings and line references.

**Check INR amounts too:** Find this under **Comparison options**. Turn it on only for two order-level CSVs covering the same shops and date range and using the same definition of total (for example, both include tax and shipping). Both files need `order_date` (YYYY-MM-DD) and `order_total_inr` (plain non-negative decimals with at most two decimal places). Order IDs repeated on either side are skipped for amounts. Blank or invalid amounts and mismatched dates are marked as not checked. [Shopify's raw order export](https://help.shopify.com/en/manual/fulfillment/managing-orders/exporting-orders) can contain one row per item, so prepare a one-row-per-order export before comparing it.

This four-row replay was inspired by [Daton's documented batch-boundary issue](https://help.sarasanalytics.com/en_US/2026/daton-january-2026). The equal totals, sample IDs, and repeated order are fictional additions.

## Try the CSV upload

Download the two synthetic files: [source CSV](example-source.csv) and [report CSV](example-report.csv). On each GitHub file page, use **Download raw file**. In Export Replay, pick the source and report files, leave both ID columns set to `order_id`, and click **Compare files**.

Both files have four rows and total ₹3,307.50. The report still omits order `4103` and repeats order `4102`. There are no extra IDs. In this ID-only example, dates and amounts make the rows easier to inspect; optional amount comparison is a separate check. These are made-up orders, not records from Daton.

## 10,000-row reconciliation benchmark

Open **More sample checks** and run **10,000-row reconciliation benchmark** to run the benchmark without downloading any files. To try the upload flow, use the [benchmark source CSV](benchmark-source.csv) and [benchmark report CSV](benchmark-report.csv). Each has **10,000 synthetic order rows** across four fictional stores and 30 days, with dates, amounts in INR, and statuses. Download both from GitHub and compare them with `order_id` selected for each file.

| Discrepancy | Planted in the files | Detected by the current app |
| --- | ---: | --- |
| Orders missing from the report | 12 | Yes |
| Extra order IDs in the report | 5 | Yes |
| Repeated IDs in the report | 7 | Yes |
| Amount changes on otherwise matched orders | 6 | Yes, with amount checking on |
| Status changes on otherwise matched orders | 4 | Not yet |

Both files still have 10,000 rows: the 5 extra IDs and 7 repetitions offset the 12 missing ones. The amount and status changes are on IDs that occur once in each file. Run **10,000-row amount check** for all six amount changes. Status changes are still outside the check.

Run the benchmark check to verify the files, planted discrepancies, and the app's ID and amount results. To regenerate the exact CSVs, add `--write`; it writes only the two benchmark filenames.

```powershell
python .\benchmark.py
```

## Compare your own exports

- Compare UTF-8 CSVs with up to 10 MiB and 50,000 data rows per file, whichever comes first. The separate shop check accepts up to 16 files, 2 MiB and 25,000 rows per file, and 4 MiB total.
- The shop check verifies which shops reported for the selected date, not whether their files contain every order. IDs are compared as written, including leading zeroes. The optional amount check compares exact paise for unambiguous same-date matches. Neither check verifies status, refunds, or orders missing from both inputs.
- Local uploads are not saved or sent online. Findings downloads contain order IDs and line references, not raw rows. Keep real exports, findings, and screenshots out of this repository.

## Prepare two comparable CSV formats

The optional local command-line preparation step maps exact column headings before
using the same SQLite comparison engine. The original files are never modified.
IDs remain exact by default, including leading zeroes.

Try the preview on the fictional sample files first:

```powershell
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

## How the comparison works

Python compares the list of expected shops with the shops found inside the received CSVs, using the contents rather than filenames. For the order comparison, Python tracks original line numbers. In-memory SQLite uses `EXCEPT` in both directions for missing and extra IDs and `GROUP BY` with `HAVING COUNT(*) > 1` for repeated IDs. The web demo sends a case name to [the sample-only endpoint](api/demo.py), which calls the same Python checks.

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

Vercel deploys this repository from `main`. [The deployment config](vercel.json) serves only demo assets, two fictional CSV downloads, and an endpoint restricted to predefined sample names. No database or API keys are required.
The public demo uses [Vercel Web Analytics](https://vercel.com/docs/analytics/privacy-policy) for page views.
The tracked page URL excludes query strings and fragments. Analytics does not receive CSV contents or sample clicks. The local app and preview do not use analytics.


## Roadmap: marketplace reconciliation

The current engine compares like-for-like order-level exports. These are possible future extensions, to be developed against actual customer formats and verified examples rather than assumed settlement rules.

| Edge case | Planned approach (not implemented) |
| --- | --- |
| Platform fees and deductions | Explicit mapping of gross, fees, taxes and expected net settlement. |
| Returns, refunds and RTOs | Distinguish transaction types and aggregate valid multi-row orders before comparison. |
| Settlement timing | Separate pending payments from missing records with an agreed date window. |
| Different transaction identifiers | The local preparation CLI supports explicit column/prefix mapping and branch/supplier scopes. Client-specific cross-system mappings remain future work. |

## Contributing

For a reconciliation bug, open an issue with the smallest **fictional** CSV pair that demonstrates it. Include the expected result, the actual result, and your Python version. Please don't attach customer or production data.

Run the local and hosted-demo tests from the repository root before submitting a change:

```powershell
python -m unittest discover
```

## License

The original project code, documentation, and fictional fixtures are available under the [MIT License](LICENSE). The Export Replay name and logo are excluded. Third-party services and linked material are not covered by this license.

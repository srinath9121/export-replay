# <img src="vercel-demo/public/logo.svg" width="32" height="32" alt="" /> Export Replay

**Check before you send.** Find out whether every expected shop reported, then see which order IDs went missing, appeared unexpectedly, or repeated in a report.

[Try the live demo](https://export-replay.vercel.app/)

| Try a case | What it shows |
| --- | --- |
| **Daily shop check** | Three of four shops have reported. Add the missing Kukatpally file and rerun the check: **3 of 4 → 4 of 4**. |
| **Equal totals, different orders** | Four rows and ₹3,307.50 on both sides, yet order `4103` is missing and `4102` repeats. Open either finding to see the original sample rows. |
| **240-order daily report** | Each of four fictional shops has the same subtotal in both exports. The order IDs still reveal 3 missing, 2 repeated, and 1 extra. Download the [source fixture](vercel-demo/public/samples/source-240.csv) and [report fixture](vercel-demo/public/samples/report-240.csv) to check the evidence. |

The web demo runs the same Python checks as the local app, but accepts **only built-in fictional cases**. It has no file upload. Run the local app for real files.

## Try it in a minute

Use Python 3.11 or newer. No packages or API keys are needed.

**Local app for your own CSVs:** Run the command below from the repository folder, then open [http://127.0.0.1:8765](http://127.0.0.1:8765). The server runs on your computer and keeps uploads in memory.

```powershell
python .\export_replay_app.py
```

**Daily shop check:** Pick a sales date and list the expected shop IDs, one per line. Select one UTF-8 CSV per shop. Each data row must have the matching `store_id` and `order_date` (`YYYY-MM-DD`). A missing or empty file does not confirm zero sales; add a shop to the zero-sales list only if you have independent confirmation.

**Compare order IDs:** Choose a source and report for the same shop and date range, with one row per order. Click **Inspect rows** to see the evidence or **Download findings** for a CSV of findings and line references.

This four-row replay was inspired by [Daton's documented batch-boundary issue](https://help.sarasanalytics.com/en_US/2026/daton-january-2026). The equal totals, sample IDs, and repeated order are fictional additions.

## Try the CSV upload

Download the two synthetic files: [source CSV](example-source.csv) and [report CSV](example-report.csv). On each GitHub file page, use **Download raw file**. In Export Replay, pick the source and report files, leave both ID columns set to `order_id`, and click **Compare files**.

Both files have four rows and total ₹3,307.50. The report still omits order `4103` and repeats order `4102`. There are no extra IDs. The dates and amounts make the rows easier to inspect; the app checks IDs, not totals. These are made-up orders, not records from Daton.

## 10,000-row reconciliation benchmark

Click **Try 10,000-row sample** in the app to run the benchmark without downloading any files. To try the upload flow, use the [benchmark source CSV](benchmark-source.csv) and [benchmark report CSV](benchmark-report.csv). Each has **10,000 synthetic order rows** across four fictional stores and 30 days, with dates, amounts in INR, and statuses. Download both from GitHub and compare them with `order_id` selected for each file.

| Discrepancy | Planted in the files | Detected by the current app |
| --- | ---: | --- |
| Orders missing from the report | 12 | Yes |
| Extra order IDs in the report | 5 | Yes |
| Repeated IDs in the report | 7 | Yes |
| Amount changes on otherwise matched orders | 6 | Not yet |
| Status changes on otherwise matched orders | 4 | Not yet |

Both files still have 10,000 rows: the 5 extra IDs and 7 repetitions offset the 12 missing ones. The amount and status changes are on IDs that occur once in each file. They are included to make the current app's limits easy to verify, not as features it already supports.

Run the benchmark check to verify the files, planted discrepancies, and the app's ID results. To regenerate the exact CSVs, add `--write`; it writes only the two benchmark filenames.

```powershell
python .\benchmark.py
```

## Compare your own exports

- Use UTF-8 CSVs with up to 2 MiB and 25,000 data rows per file. The shop check accepts up to 16 files and 4 MiB total.
- The shop check verifies which shops reported for the selected date, not whether their files contain every order. The order comparison checks IDs as written, including leading zeroes. It does not verify amounts, statuses, or orders missing from both inputs.
- Local uploads are not saved or sent online. Findings downloads contain order IDs and line references, not raw rows. Keep real exports, findings, and screenshots out of this repository.

## How the comparison works

Python compares the list of expected shops with the shops found inside the received CSVs, using the contents rather than filenames. For the order comparison, Python tracks original line numbers. In-memory SQLite uses `EXCEPT` in both directions for missing and extra IDs and `GROUP BY` with `HAVING COUNT(*) > 1` for repeated IDs. The web demo sends a case name to [the sample-only endpoint](api/demo.py), which calls the same Python checks.

Run the regression checks with synthetic data:

```powershell
python -m unittest -v test_export_replay_app test_vercel_demo
```

## Try the web demo locally

```powershell
python .\vercel-demo\preview.py
```

Open [http://127.0.0.1:8766](http://127.0.0.1:8766) directly in your browser while the command is running. This version has the same sample-only restrictions as the hosted demo.

## Hosting

Vercel deploys this repository from `main`. [The deployment config](vercel.json) publishes only the demo assets, two fictional CSV downloads, and the sample-only Python endpoint. No database or API keys are required.
The public demo uses [Vercel Web Analytics](https://vercel.com/docs/analytics/privacy-policy) for page views.
The tracked page URL excludes query strings and fragments. Analytics does not receive CSV contents or sample clicks. The local app and preview do not use analytics.

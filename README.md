# Export Replay

Two exports can have the same row count and still disagree. Export Replay compares the order IDs in a source export and a report, then points to the original CSV lines behind each finding.

## Try it in a minute

Use Python 3.11 or newer. No packages or API keys are needed.

```powershell
python .\export_replay_app.py
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765) and click **Try 4-row replay**. Both files have four rows, but the report is missing order `4103` and repeats `4102`. Click **Inspect rows** for `4102` to see one matching source row and two matching report rows. **Download findings** saves the discrepancies and their line numbers as a separate CSV.

This case uses synthetic data. [Daton's release notes](https://help.sarasanalytics.com/en_US/2026/daton-january-2026) document missed order IDs at an extraction batch boundary. The matching row counts and repeated order are intentionally added to this example; they aren't claims about that incident.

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

- Choose two UTF-8 CSVs covering the same shop and date range. Each file should have **one row per order**, not one row per item. Select the actual ID column name in each file. Each input is limited to 2 MiB and 25,000 data rows.
- The app compares IDs as written, including leading zeroes. It does not check shop, dates or amounts, and it cannot spot an order that is missing from both inputs.
- The server runs on your computer and processes both inputs in memory. It does not send the CSVs online or save them. The findings download includes order IDs and line references, but not the original rows. Keep real exports, results and screenshots out of the repository.

## How the comparison works

Python validates the input and tracks original line numbers. In-memory SQLite uses `EXCEPT` in both directions to find missing and extra IDs, and `GROUP BY` with `HAVING COUNT(*) > 1` to find repeated IDs separately in each file. The browser shows those results alongside previews from the original CSV.

Run the checks on synthetic data:

```powershell
python -m unittest -v test_export_replay_app
```

## Try the web demo locally

The web demo runs two prepared cases: a four-shop report that is missing one shop, and a four-row report with equal totals but different order IDs. The demo sends only a named synthetic case to the same Python checks as the local app. It does not accept customer files or store data.

Start the demo with:

    python .\vercel-demo\preview.py

Open [http://127.0.0.1:8766](http://127.0.0.1:8766) directly in your browser and keep the terminal open. For private CSVs, use the separate local app on port 8765.

## Daily shop check in the local app

Choose a sales date and list the expected shop IDs, one per line. Select one UTF-8 CSV per shop. Every row must contain a matching store_id and order_date (YYYY-MM-DD). Confirm a zero-sales shop only if you have independent confirmation; an empty or missing file does not prove zero sales. This is a manual check of shop coverage, not a check that every reported order or amount is correct.

## Hosting

Import this repository from GitHub as a new Vercel project with the repository root as the Root Directory. The included configuration serves only the demo assets and the sample-only Python function. No database or environment variables are required for the demo.

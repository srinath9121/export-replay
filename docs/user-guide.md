# Workspace user guide

[Open the workspace](https://export-replay.vercel.app/workbench-preview.html#workspace) · [Data contract](data-contract.md)

Use fictional or non-sensitive files while the product is a public test build. This is a workflow guide, not accounting advice.

## 1. Choose the files

Select the original (trusted reference) and report (the revised export you want to check). They must represent comparable records from the same business period. CSV, XLSX or one of each is supported. An ordinary Excel workbook is previewed automatically; if it has several visible sheets or unclear headers, select the sheet and row containing column headings. Confirm the row count and view first rows if necessary.

## 2. Confirm columns and meaning

- Check record ID, date and amount in both files. Suggestions are based on known names; open **Edit columns** when required.
- If invoice numbers repeat across suppliers or branches, select that scope column in both files. Identical invoice numbers from different scopes are not duplicate keys.
- Choose whether both totals include tax, exclude tax, or no tax applies. Check fees and discounts are included consistently. Different or unknown definitions prevent comparison.
- Confirm the mapping before running. Changing files or columns requires new confirmation; recipes never store approval.

For recurring formats, use **Save recipe** to download the schema/rules. Load it on the next pair. Changed headers or layouts block reuse. Review meaning each time even when headers are unchanged.

## 3. Compare files

Select **Compare files**. The worker validates every mapped row. A missing required selection is highlighted; invalid inputs stop rather than give a misleading clean result.

A precision review can appear when Excel stores a narrowly supported numeric artifact, such as 99.98999999999999 displayed as 99.99 in a two-decimal amount cell. Stored and proposed amounts appear together, five cells per page; all proposals can be downloaded. Check them against the export and approve only if the proposed values are intended. Cancel to make no comparison. This is not general rounding.

## 4. Inspect and review

| Finding | Meaning |
| --- | --- |
| Missing | Matching key in the original, absent from the report. |
| Extra | Matching key in the report, absent from the original. |
| Repeated ID | More than one row with the same matching key in a file; amount checks for that key are skipped. |
| Changed amount | A unique same-date match has a different INR amount. |
| Date differs | Unique matched key has a different date; amount not compared. |

Click category counts to filter and select a record for original and report rows. Mark a finding reviewed once inspected. Reviewed does not mean corrected. Mapping and review undo/redo are separate and do not change the verified result.

A clean result means no discrepancies were detected **within these rules and supplied files**. It does not certify source data or accounting treatment.

## 5. Download evidence

**Download report** offers CSV or Excel. Excel includes Summary and Findings, plus Amount adjustments if approved. CSV adjustment evidence is separately downloadable. Evidence can include file/sheet names, identifiers, physical lines, amounts in integer paise and signed differences. A record contributes its totals only once across multiple findings. Sum signed differences to inspect net impact, not cash recovered.

Import CSV IDs as text to preserve leading zeros. CSV formula-prefix safeguards may not survive saving/reopening in a spreadsheet. Prefer Excel when your workflow needs typed text. Keep evidence on your device and use **Start another check** or reload to clear the in-app session.

| Example | Expected result |
| --- | --- |
| Built-in Sales sample | Two findings at matching totals. |
| [Original CSV](../experimental/workbench/fixtures/original.csv) + [report CSV](../experimental/workbench/fixtures/report.csv) | Three findings, +₹0.01 net. |
| [Synthetic CA pilot](ca-pilot.md) | Four scoped invoice findings, +₹0.01 net. |

Use the [local Python guide](python-core.md) for the separate shop coverage check, ID-only mode or explicit CLI preprocessing; file limits differ.

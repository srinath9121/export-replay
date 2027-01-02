# CA pilot: a 10-minute, synthetic trial

**Purpose:** establish whether a practicing CA can detect and investigate revisions faster than their existing check, without sending any client data. These files are fictional, not GSTR-2B or Tally-certified exports.

## 1. Download and run

- [Original invoice register](../vercel-demo/public/samples/ca-pilot-original.csv) ([direct CSV](https://export-replay.vercel.app/samples/ca-pilot-original.csv))
- [Revised invoice register](../vercel-demo/public/samples/ca-pilot-report.csv) ([direct CSV](https://export-replay.vercel.app/samples/ca-pilot-report.csv))
- [Open the workbench](https://export-replay.vercel.app/#workspace). Choose both local CSVs. Select the matching fields below. Do not use client files.

| Field | Original | Report |
| --- | --- | --- |
| ID | invoice_id | reference |
| Scope | supplier_id | vendor_id |
| Date | invoice_date | date |
| Amount | invoice_amount | amount |

Confirm comparable meaning. Compare, review each finding, and download evidence. Import identifiers as text in your spreadsheet.

## 2. Expected answer (review after completing the task)

| Finding | Supplier / invoice | Original line(s) | Report line(s) | Difference |
| --- | --- | --- | --- | ---: |
| Missing | SUP-C / 0007 | 4 | absent | -₹250.00 |
| Extra | SUP-F / NEW | absent | 7 | ₹0.00 |
| Duplicate | SUP-D / 1043 | 5 | 4, 5 | +₹250.00 |
| Changed amount | SUP-B / 1042 | 3 | 2 | +₹0.01 |

Original: ₹2,099.99 (5 rows). Report: ₹2,100.00 (6 rows). Net: +₹0.01, four findings. SUP-A and SUP-B share invoice number 1042 legitimately; do not flag them as duplicates.

A clean or reviewed result does not establish tax eligibility or correct accounting treatment.

## 3. Observe, do not coach

Ask the practitioner to complete the task unassisted first.
- What files do you actually compare each month? Which tool and why?
- What uniquely identifies an invoice, and which recurring formats cause mismatches?
- How long does their normal process take? Time this same sample with their usual process and Export Replay.
- Could they explain the four findings and trace the original lines without help?
- Was mapping, downloading or reviewing difficult? Which feature would they use again next month?

Record role, device/browser, task duration, mapping errors, result accuracy, friction and willingness to reuse. Do not collect client or tax identifiers. Ask for explicit consent before observing a real workflow; request only anonymized comparable exports after agreeing scope and handling.

## 4. Release decisions

- Physical Android/iOS: verify native file picker, comparison, download and opening the saved CSV. Desktop viewport testing is not a substitute.
- Test with three independent practitioners; one actual anonymized paired export only after consent and scope agreement. No claim of time saved or demand before evidence.
- If recurring format problems dominate, prioritize safe import/mapping presets. XLSX is now available in the test build; validate real workbook layouts and constraints before broadening supported formats. Preserve exact text IDs and dates. Do not treat raw multi-line invoices or settlement exports as one-row-per-ID.
- Do not add paid entitlements until there is documented willingness to pay, an agreed limit and a viable payment/entitlement model. Do not upload financial CSVs to a payment service or model.
- Optional SLM only after deterministic mapping fails on a measured set; suggestions must be confirmed and never perform reconciliation arithmetic.

# Data contract — browser-local workspace

The operator supplies two like-for-like exports. Unsupported inputs are refused rather than guessed. The [workbench technical reference](../experimental/workbench/README.md) documents the complete parser guardrails.

| Field or format | Required behavior |
| --- | --- |
| CSV | Valid UTF-8; unique nonempty headers in first record; 3–128 columns; consistent row widths. |
| Excel | Plain unencrypted .xlsx; visible selected worksheet; header row; 3–128 columns within first 128 Excel columns. Values-only for mapped fields. Hidden or merged data and ambiguous formats rejected. |
| File size | 5,000,000 compressed/file bytes per file. CSV/XLSX or a mixed pair. |
| Data rows | 1–50,000 data rows per sheet/file, excluding header. |
| XLSX bounds | 16,000,000 bytes per internal part; 32,000,000 expanded total; 512 ZIP entries; 128 sheets; 1,000,000 cells in selected rectangle including header. |
| ID | Nonblank exact string, maximum 256 Unicode characters, no NUL; preserve leading zeros. Safe numeric Excel IDs only in supported integer or zero-mask formats. |
| Scope | Optional nonblank supplier/branch ID mapped in both files or neither. Composite JSON encoded identity including punctuation limited to 256 characters. |
| Date | Valid YYYY-MM-DD or unambiguous calendar-date-only Excel serial. Time-only/elapsed formats unsupported. |
| INR amount | Plain nonnegative decimal, at most 12 whole digits and 2 fractional digits. Exact integer paise; no currency conversion, negative credits or formula evaluation. |
| Amount meaning | Explicit same basis: gross, net or untaxed, with consistent fees/discounts. Unknown/different meanings block. |

A workbook below 5 MB compressed can still exceed expanded-content limits. Export the required columns as a narrower values-only workbook/CSV or choose a smaller complete comparison period. Do not arbitrarily split the population of one file.

## Precision and comparison

Only narrow near-paisa numeric artifacts may be proposed for explicit approval; other unsupported mapped precision remains blocked. The exact decimal distance must be at most two parts in 10^16 of the stored value, with additional format and binary-exact quarter-rupee exclusions. This does not prove intended rounding, and never applies to ID/date fields. See [xlsx-adapter.js](../experimental/workbench/src/xlsx-adapter.js) for authoritative conditions.

Matching keys are exact including scope where used. Repeated keys are reported rather than aggregated; amounts are skipped. A unique same-date matched pair supports exact paise comparison. Date differences produce a not-compared finding. Invalid inputs do not become a passing result. Records absent from both exports cannot be found.

## Exports and recipes

- Findings include identifiers, category, file/worksheet and physical source lines, review status and integer-paise evidence. A key with several findings contributes totals only once.
- Excel has Summary, Findings and optional Amount adjustments. IDs are text; exact integer-paise cells over 15 digits remain text. Export caps: 150,000 rows, 1,000,000 cells, 16,000,000 characters, 32,767 characters per cell. CSV is fallback if Excel export exceeds a guard.
- CSV recipe v1, mixed/XLSX v2 save ordered headers, mappings, scope, basis and worksheet/header layout where relevant. Maximum 64 KiB. Fresh confirmation mandatory; recipes contain no rows, filenames, credentials or approval state. Headers and sheet names may themselves be sensitive.

## Outside the contract

Legacy .xls, macro-enabled/encrypted/external-link workbooks, unsupported OOXML, multi-line aggregation, returns/negative values, multi-currency, payout fees/timing, tax eligibility, status-change detection and missing records absent from both inputs.

The [Python comparator](python-core.md) intentionally differs: ID-only checks, different byte limits, and invalid amounts can be marked not checked. The shared parity tests cover supported common behavior, not every possible input.

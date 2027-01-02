# <img src="vercel-demo/public/logo.svg" width="32" height="32" alt="" /> Export Replay — Deterministic Data Auditing

**Matching grand totals do not prove that your records match.** A missing order and a duplicate can cancel out to the same rupee total. Export Replay compares two compatible exports and shows precisely which records differ, with source-row evidence.

**[Open Export Replay](https://export-replay.vercel.app/)** · [User guide](docs/user-guide.md) · [Verification report](docs/verification.md) · [Request an audit](#reconciliation-support)

Export Replay has two ways to reconcile data: a browser-local CSV/Excel workspace using SQLite WebAssembly, and a separate zero-dependency Python 3.11+ CSV engine using SQLite. The hosted workspace is a **public test build**, not a production-certified audit service.

## Why matching totals fail

Both fictional files have four rows totaling ₹3,307.50:

| Order ID | Finding | Original amount | Report amount |
| --- | --- | ---: | ---: |
| 4101 | Matched | ₹1,250.00 | ₹1,250.00 |
| 4102 | Repeated | ₹799.00 | ₹799.00 × 2 |
| 4103 | Missing | ₹799.00 | — |
| 4104 | Matched | ₹459.50 | ₹459.50 |
| **Total** | **2 hidden discrepancies** | **₹3,307.50** | **₹3,307.50** |

The numerical difference is zero, but the record comparison fails. These are synthetic records, not customer losses.

## What it does today

- Compare UTF-8 CSV and values-only XLSX files, including mixed CSV/Excel pairs.
- Identify missing and extra IDs, repeated IDs, changed amounts, and unique records with different dates whose amounts could not be compared.
- Offer column suggestions and automatically preview straightforward Excel layouts; require explicit confirmation of the selected columns and shared amount meaning.
- Match supplier/branch and invoice ID together when IDs are reused. Preserve leading zeros and original physical row references.
- Compare INR in integer paise. For narrowly supported Excel floating-point artifacts, show the original cell, exact stored value and proposed amount before explicit approval; never round silently.
- Filter, inspect and review findings; undo/redo mapping or review decisions. Changed inputs invalidate earlier results.
- Download local CSV or Excel reports containing evidence and approved amount adjustments. Save a reusable recipe that contains mapping metadata, not transactions.
- Inspect an isolated read-only SQL snapshot in the advanced workspace.

**Intended users:** accountants and CA firms, retail or B2B operations teams, and e-commerce teams checking two like-for-like exports. Use synthetic or non-sensitive files during current testing. This is **not a tax-filing certification**, a gateway-settlement audit, or a guarantee of the completeness or validity of either input.

## Try the browser workspace

1. Open the [workspace](https://export-replay.vercel.app/workbench-preview.html#workspace).
2. Select the built-in Sales or Invoice sample, or choose two comparable files.
3. Confirm the suggested ID, date and amount columns, optional scope, and the meaning of both amount columns.
4. Click **Compare files**. Examine each finding, with original and report row references.
5. Click **Download report** to save CSV or Excel evidence.

The browser accepts files up to 5,000,000 bytes and up to 50,000 rows per file; expanded Excel content is additionally bounded. See the [data contract](docs/data-contract.md) for exact rules and limitations.

## Verification

| Evidence | Latest verified result |
| --- | --- |
| Python test suite | 47 passed |
| Python/browser shared CSV parity | 37 cases passed |
| Synthetic large Excel comparison | 50,000 rows per file; all 920 planted findings detected |
| Money difference | Exact ₹86,775.00; both report formats matched independently calculated evidence |
| Precision review | 50 explicit adjustments; replayed or mismatched approval rejected |
| Responsive workflow | Desktop and 375 px Chromium checks passed |
| Release | [PR #24](https://github.com/srinath9121/export-replay/pull/24) merged, all 3 PR checks passed; deployed HTML matched tested build |

These are bounded synthetic test results. They do not establish accuracy for arbitrary customer files or performance on physical mobile devices. [Reproduce the tests, see measurements and open release gates](docs/verification.md).

## Engineering architecture

```mermaid
flowchart LR
    A["Original + report (CSV/XLSX)"] --> B["Local file selection and confirmed mapping"]
    B --> C["Bounded browser worker: parse and validate"]
    C --> D{"Precision review needed?"}
    D -->|Yes| E["Explicit approval of exact proposed amounts"]
    E --> F["SQLite WASM in memory"]
    D -->|No| F
    F --> G["Findings and row evidence"]
    G --> H["CSV / XLSX downloads"]
    F --> I["Isolated read-only SQL"]
```

The workbench is a generated standalone HTML file; GitHub hosts its source and Vercel serves its static bytes. The older [sample-only demo](https://export-replay.vercel.app/demo.html) has a separate endpoint restricted to fictional cases. Neither the Python core nor the browser engine uses AI for calculations. The browser does not send transaction files to the API.

Read the [current runtime architecture](docs/architecture.md), including the original Archify design snapshot, and the [security boundary](SECURITY.md).

## Run locally (Python 3.11+)

The separate Python app supports local CSV checks and shop coverage, without third-party Python packages or API keys.

```powershell
git clone https://github.com/srinath9121/export-replay.git
cd export-replay
python .\export_replay_app.py
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). To preview explicit mappings with the fictional fixtures:

```powershell
python prepare_csv.py example-source.csv example-report.csv
python prepare_csv.py example-source.csv example-report.csv --compare
```

[Python engine guide](docs/python-core.md) contains the original CLI guidance, shop coverage, the 10,000-row benchmark and runnable SQL report-regression examples.

## Reconciliation support

Need help understanding whether two export formats are comparable? Describe the columns, record identity and date range before sharing files. [Request an audit →](mailto:msrinath9700@gmail.com?subject=Export%20Replay%20audit%20enquiry)

Do not attach private records to an initial enquiry. The present product is a test build; secure handling, scope and practitioner validation come first.

## Documentation

| Document | Purpose |
| --- | --- |
| [CHANGELOG](CHANGELOG.md) | Major changes and traceable releases |
| [User guide](docs/user-guide.md) | Step-by-step workspace and evidence review |
| [Data contract](docs/data-contract.md) | Accepted formats, rules and limits |
| [Architecture](docs/architecture.md) | Runtime paths, data flow and source files |
| [Verification and release checklist](docs/verification.md) | Test evidence, reproducibility and remaining gates |
| [Security and privacy](SECURITY.md) | Safeguards, trust boundary and reporting |
| [Python engine](docs/python-core.md) | Local CLI/app and legacy benchmark |
| [Workbench technical reference](experimental/workbench/README.md) | Detailed rules, build commands and tests |
| [Synthetic CA pilot](docs/ca-pilot.md) | Unassisted practitioner evaluation |

## Roadmap and contribution

Real anonymized paired exports, native mobile file handling, and independent practitioner validation are priorities. Multi-line accounting, status tracking, fee/return/settlement adapters, payments, and an optional local SLM are **future, not implemented**. A model may only propose mappings if evaluation demonstrates value; deterministic calculations remain authoritative.

For bug reports, include a small fictional reproduction, the expected result and actual result. Never attach client or production records. Run `python -m unittest discover -v` and the [workbench checks](docs/verification.md) before submitting a change.

The original code, documentation and fictional fixtures are available under the [MIT License](LICENSE). The Export Replay name and logo are excluded; third-party components retain their licenses.

# Runtime architecture

[Product README](../README.md) · [Security boundary](../SECURITY.md) · [Data contract](data-contract.md)

## Three separate runtime paths

```mermaid
flowchart TB
    subgraph Hosting["Vercel — static hosting"]
        Web["/workbench-preview.html"]
        Demo["/demo.html — fictional cases"]
        API["/api/demo — sample names only"]
        Demo --> API
    end
    subgraph Device["User device — browser tab; no transaction-file upload"]
        UI["HTML / CSS / JS workspace"]
        Local["Two local CSV/XLSX files"]
        UI --> Map["Suggested & confirmed mapping"]
        Local --> Map
        Map --> Worker["Blob Web Worker"]
        Worker --> Parse["CSV parser or bounded SheetJS XLSX reader"]
        Parse --> Valid["Strict mapped rows + physical evidence"]
        Valid --> Gate{"Precision adjustment?"}
        Gate -->|No| WASM["sql.js 1.13.0 / SQLite WASM in RAM"]
        Gate -->|Yes| Approval["Temporary mapped rows; exact approval"]
        Approval --> WASM
        WASM --> Results["Verified findings"]
        Results --> Review["Inspect / filter / review"]
        Review --> Export["Local CSV / XLSX evidence files"]
        WASM --> Scratch["Read-only snapshot / SQL editor"]
    end
    Web -->|Static bytes| UI
    subgraph LocalPython["Separate local Python process (localhost:8765)"]
        CLI["prepare_csv.py or local HTTP app"]
        Python["Standard-library parser / comparison"]
        DB["SQLite in-memory tables"]
        CLI --> Python --> DB
    end
    API -->|Fictional data only| ServerPy["Python comparator in sample function"]
```

- **Browser workspace:** a generated standalone HTML file. HTML, CSS, JS, sql.js WASM bytes and the vendored SheetJS parser are bundled. No account database or hosted AI service.
- **Local Python:** export_replay_app.py serves a local CSV app; prepare_csv.py supports explicit preprocessing. Uses Python's built-in SQLite, not the browser parser.
- **Legacy sample demo:** Vercel function runs Python sample checks for preselected fictional case names. User-selected financial files do not enter this endpoint.

## Source and responsibilities

| Layer | Checked-in source | Responsibility |
| --- | --- | --- |
| Product interface | [ui-body.html](../experimental/workbench/src/ui-body.html), [workbench.css](../experimental/workbench/src/workbench.css), [ui.js](../experimental/workbench/src/ui.js) | Intake, confirmation, actions, results, evidence, session lifecycle. |
| Local parser | [engine-extension.js](../experimental/workbench/src/engine-extension.js), [xlsx-adapter.js](../experimental/workbench/src/xlsx-adapter.js) | Validate files, archive bounds, worksheet/header, mapped fields and source provenance. |
| Mapping contract | [recipe.js](../experimental/workbench/src/recipe.js) | Known-alias suggestions, amount meaning, recipe/schema validation. |
| Verification engine | [engine.js](../experimental/workbench/src/engine.js) | Exact matching, integer paise, findings, read-only SQL. |
| Excel evidence | [evidence-xlsx.js](../experimental/workbench/src/evidence-xlsx.js) | Summary, Findings, optional Amount adjustments sheets. |
| Vendored runtime | [vendor](../experimental/workbench/vendor) | sql.js 1.13.0, SheetJS CE 0.20.3 mini, licenses. |
| Python local app / CLI | [export_replay_app.py](../export_replay_app.py), [prepare_csv.py](../prepare_csv.py) | CSV comparison, branch coverage, explicit CSV preparation. |
| Deployment | [build.py](../experimental/workbench/build.py), [vercel.json](../vercel.json), [api/demo.py](../api/demo.py) | Assemble standalone bundle, route-specific headers, sample API. |
| Verification | [CI workflows](../.github/workflows), [test instructions](verification.md) | Python/browser parity, regressions, reproducibility and capacity tests. |

## Approval lifecycle

Operator confirmation is necessary but not sufficient: the worker validates all mapped rows. If eligible Excel numeric artifacts need review, the worker proposes original and replacement values with worksheet-cell provenance. It retains that validated comparison in RAM only while awaiting approval. Only the same worker can consume its matching proposal once; canceling, changing inputs or mapping, expiry (five minutes) or completion terminates the retained worker. No parsed result is persisted in a database or recipe. Ordinary comparisons terminate the worker when finished. The main UI holds the active verified snapshot until inputs change or the session is restarted/reloaded.

- Matching keys are exact; scope uses an unambiguous JSON pair rather than concatenated strings.
- Unique same-date matches can be compared in integer paise; duplicate keys and invalid values cannot silently become correct.
- Review, downloads and read-only SQL cannot alter the verified verdict.
- Compressed-file and actual expanded-content limits protect client resources. Browser and Python acceptance contracts differ intentionally.

## Original design archive

The Dec 31 architecture was rendered with [Archify](https://github.com/tt-a1i/archify) (v3.5.0, commit cbda75c). Its CSV-only browser diagram was drawn before deployment, and is retained as a design snapshot, not today's runtime contract:

[Light SVG](architecture/architecture-light.svg) · [Dark SVG](architecture/architecture-dark.svg) · [Editable JSON](architecture/architecture.json) · [Original Home screenshot](architecture/home-preview.jpg).

The current diagram and source references above describe the implementation through PR #24.

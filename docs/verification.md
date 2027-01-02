# Verification and release checklist

**Snapshot:** 2 January 2027 (IST), product build [abba755](https://github.com/srinath9121/export-replay/commit/abba755f207ff74b84281bf35b34848776489e88), [PR #24](https://github.com/srinath9121/export-replay/pull/24). Landing-page deployment: [Export Replay](https://export-replay.vercel.app/workbench-preview.html).

The following results are observations on synthetic, independently specified cases. They do not certify the product or estimate error rates on arbitrary financial records.

## Latest stress case

The repeatable [stress script](../experimental/workbench/test-xlsx-stress.py) generates two fictional Excel registers with 50,000 data rows each, differently named columns and shuffled report order. It independently constructs the expected key outcomes and exact integer-paise differences. There are fifty explicitly reviewed near-paisa amount adjustments.

| Discrepancy | Planted | Found after PR #24 |
| --- | ---: | ---: |
| Missing records | 300 | 300 |
| Extra records | 150 | 150 |
| Repeated IDs | 150 | 150 |
| Changed amounts | 300 | 300 |
| Date differs; amount not compared | 20 | 20 |
| **Total findings** | **920** | **920** |

| Additional check | Verified |
| --- | --- |
| Total original | 25,603,617,675 paise |
| Total report | 25,612,295,175 paise |
| Net difference | +8,677,500 paise (₹86,775.00) |
| Evidence | Both downloaded CSV and XLSX contain the expected 920 IDs, types, line references and signed differences. Excel also includes all 50 approved adjustments; no formulas in the checked workbook. |
| Mobile-width proposed amounts | 375 px Chromium; page through all 50, proposed values visible without horizontal scroll. |
| 50,001 rows | Refused; actual row count and 50,000-row limit shown. |
| Valid wide ~4.41 MB XLSX | Refused with 16 MB expanded-part explanation instead of corruption; selecting the other file retains the reason. |
| Network isolation | Original hosted CSP retained in the test; no post-load workspace HTTP requests or browser errors in the stress case. |

## Test timings, not service-level claims

Measured in separate runs in cloud Chromium; resource conditions varied. User review time and downloads are excluded. Intake means both files selected until mapping is available. Preparation means Compare until precision review. Approval means approving the proposals until results are available.

| Build/run | Intake | Preparation | Approval → results |
| --- | ---: | ---: | ---: |
| PR #23 deployed response | 8.93 s | 8.84 s | 11.48 s |
| PR #24 locally built response | 4.86 s | 7.97 s | 3.33 s |
| PR #24 deployed response | 9.63 s | 13.25 s | 17.51 s |

The real worker test establishes that approval reuses already validated rows without rereading the two files. That structural optimization does not establish a guaranteed speedup: the latest cloud measurement was slower. Native low-end/mobile performance is untested.

## Automated verification

| Suite | Verified status / scope |
| --- | --- |
| Python | 47 tests passed; local engine and hosting contracts. |
| Browser/Python parity | 37 shared CSV cases passed, plus 50,000-row and 5,000,000-byte boundaries. |
| Engine and recipe checks | Passed exact one-paisa matching, unknown/different amount meanings, scope and recipe schema drift, read-only SQL and stale results. |
| XLSX / evidence | Passed archive bounds, precision refusals, formula/date/ID guards, explicit approval, approval replay/forgery rejection and text-safe evidence roundtrip. |
| Desktop / 375 px browser | Passed sample, mapping, precision, undo, evidence, SQL and reset workflows. |
| Hosted PR checks | [PR #24](https://github.com/srinath9121/export-replay/pull/24) all 3 checks passed (GitHub reconciliation verification and two Vercel checks). |

Production verification fetched the actual hosted HTML and HTTP CSP. The Git blob of the served HTML matched the merged tree: 6bf85e98d9471e5a7d195592412e6b4eb4cdf389; HTTP 200 and connect-src 'none' confirmed. For the post-deployment browser stress case, the fetched exact HTML and original CSP were served to a controlled Chromium session, since direct browser networking in the test environment was unavailable. This verifies executed deployed bytes, not native Android file-system behavior.

## Reproduce from the repository root

Python 3.11+ (CI uses 3.11); Node 22 for the JavaScript harnesses. The browser-only application itself bundles its dependencies.

```sh
python -m unittest discover -v
node experimental/workbench/test-engine.cjs
node experimental/workbench/test-recipe.cjs
node experimental/workbench/test-xlsx.cjs
node experimental/workbench/test-evidence-xlsx.cjs
node experimental/workbench/test-parity.cjs
python benchmark.py
```

Optional browser tests require Python Playwright, openpyxl and suitable Chromium. These are test-time dependencies only.

```sh
CHROMIUM=/path/to/chromium python experimental/workbench/test-browser.py
CHROMIUM=/path/to/chromium python experimental/workbench/test-xlsx-browser.py
CHROMIUM=/path/to/chromium python experimental/workbench/test-xlsx-stress.py
```

On Windows PowerShell, use the appropriate Chromium path:

```powershell
$env:CHROMIUM = "C:\path\to\chrome.exe"
python experimental/workbench/test-xlsx-stress.py
```

For source changes that affect the standalone page:

```sh
python experimental/workbench/build.py
git diff -- experimental/workbench/index.html
```

Copy the reviewed generated HTML to vercel-demo/public/workbench-preview.html and synchronize the route-specific CSP in vercel.json with the generated script/style hashes. CI checks reproducibility and consistency; do not weaken CSP to bypass a mismatch. The heavier browser stress and native phone tests are not part of the current GitHub Actions job.

## Release checklist

### Verified for PR #24 (synthetic/test-build scope)

- [x] Python, browser engine, XLSX, recipe/evidence and parity tests pass.
- [x] Generated HTML reproducibility and matching artifacts.
- [x] 100,000 input rows; exact expected finding identities, categories, lines, totals and exported reports.
- [x] Visible paginated mobile precision review, explicit approval bound to exact worker state.
- [x] Oversize limits fail safely and show the real reason.
- [x] GitHub checks green, merged tree matches tested tree, actual production HTML and CSP verified.

### Required before production certification or real commercial claims

- [ ] Physical Android and iOS: native file picker, larger comparative files, both downloads and opening evidence.
- [ ] Low-end device memory and latency measurements; repeat against fixed datasets and hardware.
- [ ] Independent accessibility and security review, including workbook abuse cases, no unauthorized network activity and no accidental data retention.
- [ ] At least three independent practitioners complete the [fictional pilot](ca-pilot.md) without coaching; observe confusion and time.
- [ ] One consented, anonymized comparable real pair produces understood, independently verified results.
- [ ] Document scope and handling for any commercial service, including unsupported formats and customer-approved retention. Do not claim tax certification, recovered cash, unrestricted format support, guaranteed speedups or production readiness without evidence.

A clean test suite is necessary but insufficient for production certification.

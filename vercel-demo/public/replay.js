"use strict";
const el = id => document.getElementById(id);

function make(tag, content, className) {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = content;
  if (className) node.className = className;
  return node;
}

async function runSample(sample) {
  let response;
  try {
    response = await fetch("/api/demo", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({sample})
    });
  } catch {
    throw Error("Could not reach the check. Reload the page and try again.");
  }
  if (!response.headers.get("Content-Type")?.includes("application/json")) {
    throw Error("The check could not start. Reload the page and try again.");
  }
  const result = await response.json();
  if (!response.ok) throw Error(result.error || "The sample check failed.");
  return result;
}

function status(section, text, note, tone = "") {
  el(section + "-status").textContent = text;
  el(section + "-status").className = ("status-label " + tone).trim();
  el(section + "-note").textContent = note;
}

const shopStart = el("shops-start");
const shopFix = el("shops-fix");
async function runShops(corrected) {
  const rows = el("shops-rows");
  const trail = el("shops-trail");
  shopStart.disabled = shopFix.disabled = true;
  rows.hidden = true;
  trail.hidden = true;
  status("shops", "Checking shop files…", "Reading the sample inputs.");
  let returnFocus = false;
  try {
    const result = await runSample(corrected ? "shops-complete" : "shops-missing");
    rows.replaceChildren();
    for (const shop of result.shops) {
      const row = make("li");
      const label = shop.state === "received" ? "File received" : shop.state === "missing" ? "File missing" : shop.state;
      row.append(make("span", shop.shop), make("span", label, "entry-state " + shop.state));
      rows.append(row);
    }
    const missing = result.shops.filter(shop => shop.state === "missing").map(shop => shop.shop);
    const count = result.accounted + " of " + result.shops.length + " shops accounted for";
    status("shops", result.all_accounted ? count : "Hold: " + count,
      result.all_accounted ? "Every expected shop reported. Order contents are checked separately." :
      "Still waiting for: " + missing.join(", ") + ".", result.all_accounted ? "good" : "hold");
    shopFix.hidden = result.all_accounted;
    shopStart.textContent = result.all_accounted ? "Replay from the start" : "Check shop files";
    shopStart.classList.toggle("secondary", !shopFix.hidden);
    rows.hidden = false;
    if (result.all_accounted) {
      trail.textContent = "First check: 3 of 4. After the Kukatpally file arrived: 4 of 4.";
      trail.hidden = false;
      returnFocus = corrected;
    }
  } catch (error) {
    status("shops", "Couldn’t check the sample", error.message, "hold");
  } finally {
    shopStart.disabled = shopFix.disabled = false;
    if (returnFocus) shopStart.focus();
  }
}
shopStart.addEventListener("click", () => runShops(false));
shopFix.addEventListener("click", () => runShops(true));
// Show the missing-shop result on arrival using the actual sample check.
void runShops(false);

function addFinding(target, finding) {
  const detail = make("details");
  const label = finding.kind === "Missing" ? "Missing from report: " :
    finding.kind === "Duplicate" ? "Repeated in " + finding.file.toLowerCase() + ": " :
    finding.kind === "Amount changed" ? "Amount changed: " :
    finding.kind === "Amount not checked" ? "Amount not checked: " : "Extra in report: ";
  detail.append(make("summary", label + finding.id));
  if (finding.detail) detail.append(make("p", finding.detail, "small"));
  const proof = make("div", undefined, "proof");
  for (const file of finding.evidence) {
    const column = make("div");
    column.append(make("h3", file.role));
    if (!file.row_count) column.append(make("p", "No matching order.", "small"));
    for (const row of file.rows) {
      const lines = row.start === row.end ? "CSV line " + row.start : "CSV lines " + row.start + "–" + row.end;
      column.append(make("p", lines, "small"), make("pre", row.text));
    }
    proof.append(column);
  }
  detail.append(proof);
  target.append(detail);
  return detail;
}

// Reuse the engine's findings; the visual layer only arranges source evidence.
function renderLedger(target, ledger, findings, evidence, display) {
  target.replaceChildren();
  for (const group of ledger) {
    const relevant = findings.map((finding, index) => ({finding, index}))
      .filter(item => item.finding.id === group.id);
    const issue = relevant.length > 0;
    const lane = make("div", undefined, "ledger-lane" + (issue ? " issue" : ""));
    const side = role => {
      const cell = make("div", undefined, "ledger-side");
      if (!group[role].length) {
        cell.append(make("div", "No matching row", "ledger-empty"));
        return cell;
      }
      for (const record of group[role]) {
        const card = make("div", undefined, "ledger-card");
        const identity = make("div", undefined, "ledger-identity");
        identity.append(make("strong", group.id), make("span", "Line " + record.line, "ledger-line"));
        card.append(identity, make("span", display(record.amount_paise), "ledger-money"));
        cell.append(card);
      }
      return cell;
    };
    const connection = make("div", undefined, "ledger-connection");
    if (issue) {
      const label = relevant.map(item => item.finding.kind === "Duplicate" ? "Repeated" : item.finding.kind).join(" / ");
      const button = make("button", label, "ledger-route");
      button.type = "button";
      button.setAttribute("aria-label", label + ": inspect " + group.id);
      button.addEventListener("click", () => {
        for (const item of relevant) evidence[item.index].open = true;
        const first = evidence[relevant[0].index];
        first.querySelector("summary")?.focus();
        first.scrollIntoView({block: "nearest"});
      });
      connection.append(button);
    } else {
      connection.append(make("span", "ID matched", "ledger-match"));
    }
    lane.append(side("source"), connection, side("report"));
    target.append(lane);
  }
}

const orderPresets = [
  [el("orders-run"), "equal-total"],
  [el("orders-paisa"), "paisa-drift"],
  [el("orders-format"), "id-format"]
];
async function runOrders(sample = "equal-total") {
  const rows = el("orders-rows");
  const verdict = el("orders-verdict");
  const ledger = el("orders-ledger");
  for (const [button, name] of orderPresets) {
    button.disabled = true;
    button.setAttribute("aria-pressed", String(sample === name));
    button.classList.toggle("secondary", sample !== name);
  }
  rows.hidden = verdict.hidden = ledger.hidden = true;
  el("orders-count").textContent = "CHECKING";
  status("orders", "Comparing sample orders…", "Reading the sample source and report.");
  try {
    const result = await runSample(sample);
    const totals = result.totals_paise;
    if (!Array.isArray(result.ledger) || !totals || !Number.isSafeInteger(totals.source) || !Number.isSafeInteger(totals.report) ||
        result.net_paise !== totals.report - totals.source ||
        (result.replay && !result.replay.matches_expected)) {
      throw Error("The sample result could not be verified.");
    }
    const display = cents => new Intl.NumberFormat("en-IN", {style: "currency", currency: "INR"}).format(cents / 100);
    const sumMatches = result.net_paise === 0;
    const hasFindings = result.finding_count > 0;
    const sum = el("orders-sum");
    sum.textContent = "Excel SUM (totals only): " + (sumMatches ? "PASS" : "FAIL");
    sum.className = "status-label " + (sumMatches ? "good" : "hold");
    const check = el("orders-check");
    check.textContent = "Export Replay: " + (hasFindings ? "FAIL" : "PASS");
    check.className = "status-label " + (hasFindings ? "hold" : "good");
    el("orders-totals").textContent = "Source " + display(totals.source) + " · Report " +
      display(totals.report) + " · Net " + display(result.net_paise);
    el("orders-count").textContent = result.source_rows === result.report_rows ?
      result.source_rows + (result.source_rows === 1 ? " ROW EACH" : " ROWS EACH") :
      result.source_rows + " / " + result.report_rows + " ROWS";
    rows.replaceChildren();
    const evidence = result.findings.map(finding => addFinding(rows, finding));
    renderLedger(el("orders-ledger-rows"), result.ledger, result.findings, evidence, display);
    if (rows.firstElementChild) rows.firstElementChild.open = true;
    const count = result.finding_count + (result.finding_count === 1 ? " issue found" : " issues found");
    status("orders", count, result.explanation, hasFindings ? "hold" : "good");
    rows.hidden = verdict.hidden = ledger.hidden = false;
  } catch (error) {
    el("orders-count").textContent = "NOT CHECKED";
    status("orders", "Couldn’t compare the sample", error.message, "hold");
  } finally {
    for (const [button] of orderPresets) button.disabled = false;
  }
}
for (const [button, sample] of orderPresets) {
  button.addEventListener("click", () => runOrders(sample));
}
// Show the actual sample result on arrival; errors remain visible and retryable.
void runOrders();

el("medium-run").addEventListener("click", async event => {
  const button = event.currentTarget;
  const rows = el("medium-rows");
  const totals = el("medium-totals");
  button.disabled = true;
  rows.hidden = totals.hidden = true;
  status("medium", "Checking 240 orders...", "Comparing the two sample exports.");
  try {
    const result = await runSample("medium-orders");
    const amount = new Intl.NumberFormat("en-IN", {style: "currency", currency: "INR"});
    const display = role => amount.format(result.totals_paise[role] / 100);
    rows.replaceChildren();
    for (const finding of result.findings) addFinding(rows, finding);
    const count = result.finding_count + (result.finding_count === 1 ? " issue found" : " issues found");
    status("medium", count, result.missing + " missing, " + result.duplicates +
      " repeated IDs, " + result.extra + " extra. Open a finding for the exact rows.", "hold");
    totals.textContent = "Source " + display("source") + " / Report " + display("report") +
      (result.shop_totals_match ? ". All four shop subtotals match." : ".");
    rows.hidden = totals.hidden = false;
  } catch (error) {
    status("medium", "Could not check the sample", error.message, "hold");
  } finally {
    button.disabled = false;
  }
});

el("amounts-run").addEventListener("click", async event => {
  const button = event.currentTarget;
  const rows = el("amounts-rows");
  rows.hidden = true;
  button.disabled = true;
  status("amounts", "Checking order amounts…", "Comparing matched orders in both sample exports.");
  try {
    const result = await runSample("amount-benchmark");
    if (!result.replay.matches_expected) throw Error("The replay did not match its expected results.");
    const counts = result.amount_check;
    const changed = counts.changed + (counts.changed === 1 ? " amount changed" : " amounts changed");
    rows.replaceChildren();
    for (const finding of result.findings) {
      if (finding.kind === "Amount changed" || finding.kind === "Amount not checked") addFinding(rows, finding);
    }
    const compared = counts.compared.toLocaleString("en-IN");
    status("amounts", changed, compared + " matched orders checked. " +
      counts.skipped_repeated + " repeated IDs skipped. Open a finding for both rows.", counts.changed ? "hold" : "good");
    rows.hidden = false;
  } catch (error) {
    status("amounts", "Couldn’t check the sample", error.message, "hold");
  } finally {
    button.disabled = false;
  }
});

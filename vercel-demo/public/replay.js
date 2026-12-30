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
}

const ordersRun = el("orders-run");
async function runOrders(expandFirst = false) {
  const button = ordersRun;
  const rows = el("orders-rows");
  button.disabled = true;
  rows.hidden = true;
  status("orders", "Comparing sample orders…", "Reading the sample source and report.");
  try {
    const result = await runSample("equal-total");
    rows.replaceChildren();
    for (const finding of result.findings) addFinding(rows, finding);
    if (expandFirst && rows.firstElementChild) rows.firstElementChild.open = true;
    const count = result.finding_count + (result.finding_count === 1 ? " issue found" : " issues found");
    status("orders", count, "Open a finding to see the original rows.", "hold");
    button.textContent = "Re-run sample check";
    rows.hidden = false;
  } catch (error) {
    status("orders", "Couldn’t compare the sample", error.message, "hold");
  } finally {
    button.disabled = false;
  }
}
ordersRun.addEventListener("click", () => runOrders());
// Show the actual sample result on arrival; errors remain visible and retryable.
void runOrders(true);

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

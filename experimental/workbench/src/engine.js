/* Deterministic CSV preparation and SQLite comparison, no network. */
const FREE_BYTES = 5_000_000;
const MAX_ROWS = 50_000;

// Record starting physical line, even for quoted multiline CSV fields.
function parseCSV(text) {
  text = text.replace(/^\uFEFF/, "");
  const records = [];
  let row = [], value = "", state = "start", line = 1, start = 1, active = false;
  function field() { row.push(value); value = ""; state = "start"; }
  function record() {
    if (active || row.length || value.length) { field(); records.push({fields:row,line:start}); }
    if (records.length > MAX_ROWS + 1) throw Error("Maximum 50,000 data rows per file.");
    row = []; value = ""; state = "start"; active = false;
  }
  for (let i=0; i<text.length; i++) {
    const c = text[i];
    if (c === "\r" || c === "\n") {
      const ending = c === "\r" && text[i+1] === "\n" ? "\r\n" : c;
      i += ending.length-1;
      if (state === "quoted") value += ending;
      else record();
      line++;
      if (state !== "quoted") start = line;
    } else if (state === "quoted") {
      if (c === '"') {
        if (text[i+1] === '"') { value += '"'; i++; }
        else state = "closed";
      } else value += c;
    } else if (c === ",") { active = true; field(); }
    else if (state === "closed") throw Error("Invalid CSV after a closing quote on line " + line);
    else if (state === "start" && c === '"') { active = true; state = "quoted"; }
    else { if(c === '"') throw Error("Unexpected quote on line " + line); active = true; value += c; state = "plain"; }
  }
  if (state === "quoted") throw Error("Unclosed quoted CSV field on line " + start);
  record();
  return records;
}

function day(s) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s) || s.startsWith("0000")) return null;
  const d = new Date(s + "T00:00:00Z");
  return Number.isFinite(d.getTime()) && d.toISOString().slice(0,10) === s ? s : null;
}
function paise(s) {
  if (!/^[0-9]{1,12}(?:\.[0-9]{1,2})?$/.test(s)) return null;
  const [whole, frac=""] = s.split(".");
  return BigInt(whole)*100n + BigInt(frac.padEnd(2,"0"));
}
function readCSV(buffer, idColumn, amounts, role) {
  if (buffer.byteLength > FREE_BYTES) throw Error(role + ": exceeds the 5 MB free limit.");
  let text;
  try { text = new TextDecoder("utf-8", {fatal:true}).decode(buffer); }
  catch { throw Error(role + ": use a valid UTF-8 CSV."); }
  const records = parseCSV(text);
  if (!records.length || records[0].line !== 1) throw Error(role + ": header required on line 1.");
  const header = records.shift().fields;
  function col(name) {
    if (!name || header.filter(x => x===name).length !== 1) throw Error(role + ": expected exactly one column named " + name);
    return header.indexOf(name);
  }
  const id = col(idColumn);
  if (amounts && ["order_date","order_total_inr"].includes(idColumn)) throw Error(role+": ID needs a separate column.");
  const date = amounts ? col("order_date") : -1, total = amounts ? col("order_total_inr") : -1;
  return records.map(({fields,line}) => {
    if (fields.length !== header.length) throw Error(role + ", line " + line + ": wrong column count.");
    const key = fields[id];
    if (!key.trim() || key.includes("\0") || Array.from(key).length > 256) throw Error(role + ", line " + line + ": invalid order ID.");
    return {id:key,line,date:amounts?day(fields[date].trim()):null,paise:amounts?paise(fields[total].trim()):null};
  });
}

const checks = [
  ["Missing", "Source", "SELECT order_id FROM source EXCEPT SELECT order_id FROM report ORDER BY order_id"],
  ["Extra", "Report", "SELECT order_id FROM report EXCEPT SELECT order_id FROM source ORDER BY order_id"],
  ["Duplicate", "Report", "SELECT order_id FROM report GROUP BY order_id HAVING COUNT(*) > 1 ORDER BY order_id"],
  ["Duplicate", "Source", "SELECT order_id FROM source GROUP BY order_id HAVING COUNT(*) > 1 ORDER BY order_id"]
];
const amountQuery = `WITH s AS (SELECT order_id FROM source GROUP BY order_id HAVING COUNT(*)=1),
r AS (SELECT order_id FROM report GROUP BY order_id HAVING COUNT(*)=1)
SELECT source.order_id, source.line_no, report.line_no,
       source.amount_paise, report.amount_paise,
       CASE WHEN source.order_date IS NULL OR report.order_date IS NULL
              OR source.order_date <> report.order_date
              OR source.amount_paise IS NULL OR report.amount_paise IS NULL
            THEN 'Amount not checked'
            WHEN source.amount_paise <> report.amount_paise THEN 'Amount changed'
            ELSE 'Equal' END AS result
FROM source JOIN s USING(order_id) JOIN report USING(order_id) JOIN r USING(order_id)
ORDER BY source.order_id`;
const totalQuery = name => `SELECT COUNT(*), COUNT(amount_paise), SUM(amount_paise) FROM ${name}`;
function rows(db,sql) { return db.exec(sql, null, {useBigInt:true})[0]?.values || []; }

function compare(SQL, source, report, amounts) {
  const db = new SQL.Database();
  try {
    const locations = {Source:new Map(),Report:new Map()};
    for (const [name, data] of [["source",source],["report",report]]) {
      db.run(`CREATE TABLE ${name}(order_id TEXT NOT NULL, line_no INTEGER, order_date TEXT, amount_paise INTEGER)`);
      db.run("BEGIN");
      const stmt = db.prepare(`INSERT INTO ${name} VALUES (?, ?, ?, CAST(? AS INTEGER))`);
      try {
        for (const row of data) {
          stmt.run([row.id,row.line,row.date,row.paise === null ? null : row.paise.toString()]);
          const map = locations[name==="source"?"Source":"Report"];
          if (!map.has(row.id)) map.set(row.id,[]);
          map.get(row.id).push({line:row.line, paise:row.paise});
        }
      } finally { stmt.free(); }
      db.run("COMMIT");
      db.run(`CREATE INDEX ${name}_id ON ${name}(order_id)`);
    }
    const findings = [];
    const counts = {Missing:0,Extra:0,Duplicate:0,"Amount changed":0,"Amount not checked":0};
    function add(kind,id,role) {
      counts[kind]++;
      findings.push({kind,id,role,source:locations.Source.get(id)||[],report:locations.Report.get(id)||[]});
    }
    for (const [kind,role,sql] of checks) for (const [id] of rows(db,sql)) add(kind,id,role);
    let compared=0, skipped=0;
    if (amounts) {
      for (const [id,,,before,after,status] of rows(db,amountQuery)) {
        if (status !== "Amount not checked") compared++;
        if (status !== "Equal") add(status,id,"Both");
      }
      skipped = [...locations.Source].filter(([id,s])=>locations.Report.has(id)&&(s.length!==1||locations.Report.get(id).length!==1)).length;
    }
    const totals = {};
    for (const name of ["source","report"]) {
      const [count,valid,total] = rows(db,totalQuery(name))[0];
      totals[name] = {count:Number(count),total:amounts && count===valid ? (total??0n):null};
    }
    const verdict = !source.length || !report.length ? "INCOMPLETE" :
      findings.some(f=>f.kind!=="Amount not checked") ? "FAIL" :
      counts["Amount not checked"] ? "INCOMPLETE" : "PASS";
    return {verdict,counts,compared,skipped,totals,findings,
      queries:[...checks.map(([kind,role,sql])=>({label:kind+" / "+role,sql})),
      ...(amounts?[{label:"Unique ID amount check",sql:amountQuery},{label:"Source total",sql:totalQuery("source")},{label:"Report total",sql:totalQuery("report")}]:[])],
      database:db.export()};
  } finally { db.close(); }
}

function inspectSQL(SQL, snapshot, query) {
  if (!/^\s*(SELECT|WITH)\b/i.test(query) || query.length>10000) throw Error("Enter one SELECT or WITH query (up to 10,000 characters).");
  const db = new SQL.Database(snapshot);
  try {
    db.run("PRAGMA query_only=ON");
    const statements = db.iterateStatements(query);
    const first = statements.next();
    if (first.done) throw Error("Enter a query.");
    const stmt = first.value;
    const columns=stmt.getColumnNames(), values=[];
    while (values.length<101 && stmt.step()) values.push(stmt.get(null,{useBigInt:true}));
    const truncated=values.length>100;
    if (!statements.next().done) throw Error("Only one query at a time.");
    return {columns,values:values.slice(0,100),truncated};
  } finally { db.close(); }
}
if (typeof module !== "undefined") module.exports={parseCSV,readCSV,compare,inspectSQL,paise,FREE_BYTES};

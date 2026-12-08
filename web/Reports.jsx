import React, { useEffect, useRef, useState } from "react";
const groupLabels = {
  none: "Individual trades",
  asset: "Pair/Asset",
  setup: "Setup",
  direction: "Direction",
  result: "Result",
  day: "Day",
  week: "Week",
  month: "Month"
};
const displayNumber = (value, suffix = "") => value == null ? "—" : new Intl.NumberFormat(undefined, {
  maximumFractionDigits: 2
}).format(Number(value)) + suffix;
function initialSpec(options) {
  return {
    date_from: "",
    date_to: "",
    asset: "",
    setup: "",
    direction: "",
    result: "",
    review_status: "all",
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
    group_by: "none",
    columns: [...options.trade_defaults],
    sort_by: "opened_at",
    sort_direction: "desc",
    page_size: 10
  };
}
export default function Reports({
  api,
  send
}) {
  const [options, setOptions] = useState(null);
  const [draft, setDraft] = useState(null);
  const [lastSpec, setLastSpec] = useState(null);
  const [report, setReport] = useState(null);
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [attempt, setAttempt] = useState(0);
  const resultsHeading = useRef(null);
  useEffect(() => {
    const controller = new AbortController();
    setError("");
    api("/reports/options", {
      signal: controller.signal
    }).then(value => {
      setOptions(value);
      setDraft(initialSpec(value));
    }).catch(failure => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [attempt]);
  const spec = draft && {
    ...draft,
    date_from: draft.date_from || null,
    date_to: draft.date_to || null
  };
  const changed = !!lastSpec && JSON.stringify(spec) !== JSON.stringify(lastSpec);
  const grouped = draft?.group_by !== "none";
  const columns = options ? grouped ? options.group_columns : options.trade_columns : [];
  const sorts = options ? grouped ? options.group_sorts : options.trade_sorts : [];
  function set(key, value) {
    setDraft(previous => ({
      ...previous,
      [key]: value
    }));
    setNotice("");
  }
  async function run(configuration, page = 1) {
    if (busy || exporting) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await send("/reports/run", "POST", {
        ...configuration,
        page
      });
      setReport(result);
      setLastSpec(configuration);
      requestAnimationFrame(() => {
        resultsHeading.current?.focus({
          preventScroll: true
        });
        resultsHeading.current?.scrollIntoView({
          block: "start"
        });
      });
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }
  async function download() {
    if (!lastSpec || busy || exporting || changed) return;
    setExporting(true);
    setError("");
    setNotice("");
    try {
      const blob = await api("/reports/export", {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify(lastSpec),
        responseType: "blob"
      });
      const url = URL.createObjectURL(blob),
        link = document.createElement("a");
      link.href = url;
      link.download = "journal-report.csv";
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      setNotice("CSV download started. It includes all matching rows.");
    } catch (failure) {
      setError(failure.message);
    } finally {
      setExporting(false);
    }
  }
  return <div className="vstack gap-3 min-w-0">
    <header><h1 className="fs-2xl mb-0">Custom reports</h1><p className="mb-0">Choose the trades, fields, and comparisons you want to review.</p></header>
    <div className="app-feedback"><div role="status" aria-atomic="true">{notice && <p className="alert theme-success mb-0">{notice}</p>}</div>{error && <p role="alert" className="alert theme-danger mb-0">{error}</p>}</div>
    {!options && (error ? <button onClick={() => setAttempt(value => value + 1)} className="btn-outline theme-primary">Try again</button> : <p role="status" className="mb-0">Loading report options…</p>)}
    {options && draft && <form className="card card-body p-3 report-builder" onSubmit={event => {
      event.preventDefault();
      if (draft.columns.length) run(spec);
    }}>
      <fieldset disabled={busy || exporting} className="vstack gap-3 min-w-0 border-0 p-0">
        <h2 className="fs-xl mb-0">Report options</h2>
        <div className="d-grid grid-cols-2 gap-3 lg:grid-cols-4">
          <label className="form-label d-grid gap-2 min-w-0 m-0">From date<input type="date" value={draft.date_from} max={draft.date_to || undefined} onChange={event => set("date_from", event.target.value)} className="form-control" /></label>
          <label className="form-label d-grid gap-2 min-w-0 m-0">To date<input type="date" value={draft.date_to} min={draft.date_from || undefined} onChange={event => set("date_to", event.target.value)} className="form-control" /></label>
          <label className="form-label d-grid gap-2 min-w-0 m-0">Pair/Asset<select aria-label="Report asset" value={draft.asset} onChange={event => set("asset", event.target.value)} className="form-control"><option value="">All assets</option>{options.assets.map(item => <option key={item}>{item}</option>)}</select></label>
          <label className="form-label d-grid gap-2 min-w-0 m-0">Setup<select aria-label="Report setup" value={draft.setup} onChange={event => set("setup", event.target.value)} className="form-control"><option value="">All setups</option>{options.setups.map(item => <option key={item}>{item}</option>)}</select></label>
          <label className="form-label d-grid gap-2 min-w-0 m-0">Direction<select aria-label="Report direction" value={draft.direction} onChange={event => set("direction", event.target.value)} className="form-control"><option value="">All directions</option><option>Long</option><option>Short</option></select></label>
          <label className="form-label d-grid gap-2 min-w-0 m-0">Result<select aria-label="Report result" value={draft.result} onChange={event => set("result", event.target.value)} className="form-control"><option value="">All results</option><option>Win</option><option>Loss</option><option>Break-even</option></select></label>
          <label className="form-label d-grid gap-2 min-w-0 m-0">Review status<select aria-label="Report review status" value={draft.review_status} onChange={event => set("review_status", event.target.value)} className="form-control"><option value="all">All trades</option><option value="reviewed">Reviewed</option><option value="unreviewed">Needs review</option></select></label>
          <label className="form-label d-grid gap-2 min-w-0 m-0">Group by<select aria-label="Report grouping" value={draft.group_by} onChange={event => {
              const value = event.target.value,
                group = value !== "none";
              setDraft(previous => ({
                ...previous,
                group_by: value,
                columns: [...(group ? options.group_defaults : options.trade_defaults)],
                sort_by: group ? "group" : "opened_at",
                sort_direction: group ? "asc" : "desc"
              }));
            }} className="form-control">{Object.entries(groupLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
          <label className="form-label d-grid gap-2 min-w-0 m-0">Sort by<select aria-label="Report sort field" value={draft.sort_by} onChange={event => set("sort_by", event.target.value)} className="form-control">{sorts.map(key => <option key={key} value={key}>{key === "opened_at" ? "Trade date and time" : columns.find(column => column.key === key)?.label ?? key}</option>)}</select></label>
          <label className="form-label d-grid gap-2 min-w-0 m-0">Order<select aria-label="Report sort order" value={draft.sort_direction} onChange={event => set("sort_direction", event.target.value)} className="form-control"><option value="desc">Descending</option><option value="asc">Ascending</option></select></label>
        </div>
        <small className="fg-3">Dates include the full selected days in {draft.timezone}. Leave either date blank for an open-ended range.</small>
        <details className="report-column-options"><summary className="fw-semibold py-2">Columns · {draft.columns.length} selected</summary>
          <div className="d-flex flex-wrap gap-2 my-2"><button type="button" onClick={() => set("columns", columns.map(column => column.key))} className="btn-outline theme-primary">Select all columns</button><button type="button" onClick={() => set("columns", [...(grouped ? options.group_defaults : options.trade_defaults)])} className="btn-outline theme-primary">Default columns</button><button type="button" onClick={() => set("columns", [])} className="btn-outline theme-primary">Clear columns</button></div>
          <div className="report-columns d-grid grid-cols-2 lg:grid-cols-3 gap-2">{columns.map(column => <label key={column.key} className="form-label d-inline-flex align-items-center gap-2 m-0 py-1"><input type="checkbox" checked={draft.columns.includes(column.key)} onChange={event => set("columns", event.target.checked ? [...draft.columns, column.key] : draft.columns.filter(key => key !== column.key))} className="check theme-primary" />{column.label}</label>)}</div>
        </details>
        {!draft.columns.length && <p className="mb-0">Choose at least one report column.</p>}
        <div className="d-flex flex-wrap gap-2"><button className="btn-solid theme-primary" disabled={busy || exporting || !draft.columns.length}>{busy ? "Running…" : "Run report"}</button><button type="button" onClick={() => setDraft(initialSpec(options))} className="btn-outline theme-primary">Reset options</button></div>
      </fieldset>
    </form>}
    {report && <section className="report-results vstack gap-3 min-w-0" aria-label="Report results" aria-busy={busy}>
      <header className="d-flex flex-wrap align-items-center justify-content-between gap-3"><h2 ref={resultsHeading} tabIndex={-1} className="fs-xl mb-0">Report results</h2><button type="button" disabled={busy || exporting || changed || !report.row_count} onClick={download} className="btn-outline theme-primary">{exporting ? "Downloading…" : "Download CSV"}</button></header>
      {changed && <p className="alert theme-success mb-0">Options have changed. Run the report to update these results and enable export.</p>}
      <p role="status" className="mb-0">{report.summary.trades} matching {report.summary.trades === 1 ? "trade" : "trades"}{report.group_by !== "none" ? ` · ${report.row_count} groups` : ""} · {report.timezone}</p>
      <dl className="performance-metrics row row-cols-2 md:row-cols-5 g-3 m-0 report-summary mb-0">{[["Trades", report.summary.trades], ["Win Rate", displayNumber(report.summary.win_rate, "%")], ["PNL Sum", displayNumber(report.summary.pnl, "%")], ["Avg RR Ratio", displayNumber(report.summary.avg_rr)], ["Avg Trade Rate", displayNumber(report.summary.avg_trade_rate)]].map(([label, value]) => <div key={label} className="d-grid gap-1 rounded-3 bg-1 p-3"><dt className="fg-3 fs-sm fw-normal">{label}</dt><dd className="fs-xl fw-bold font-tabular-nums mb-0 text-break">{value}</dd></div>)}</dl>
      <small className="fg-3">PNL sums recorded trade percentages, not compounded account return. Win rate includes break-even trades. Missing values display as —.</small>
      {!report.rows.length ? <p className="alert theme-secondary mb-0">No trades match these report options.</p> : <>
        <p className="fg-3 fs-sm mb-0">Scroll the table sideways to see additional columns.</p>
        <div className="table-responsive border rounded-3" role="region" aria-label="Report data" tabIndex={0}>
          <table className="report-table table table-striped table-hover align-top mb-0"><caption className="visually-hidden">Custom report results</caption><thead><tr>{report.columns.map(column => <th key={column.key} scope="col">{column.label}</th>)}</tr></thead>
            <tbody>{report.rows.map((row, index) => <tr key={index}>{report.columns.map(column => <td key={column.key}>{row[column.key] == null || row[column.key] === "" ? "—" : String(row[column.key])}</td>)}</tr>)}</tbody>
          </table>
        </div>
        <p className="trade-count fg-3 fs-sm mb-2 mb-0">{(report.page - 1) * report.page_size + 1}–{Math.min(report.page * report.page_size, report.row_count)} of {report.row_count} rows</p>
        {report.page_count > 1 && <section className="pager d-grid grid-cols-3 align-items-end gap-2 mt-3" aria-label="Report pagination">
          <button type="button" disabled={busy || exporting || report.page === 1} onClick={() => run(lastSpec, report.page - 1)} className="btn-outline theme-primary">Previous</button>
          <label className="form-label d-grid gap-2 min-w-0 m-0">Page<select aria-label="Report page" value={report.page} disabled={busy || exporting} onChange={event => run(lastSpec, Number(event.target.value))} className="form-control">{Array.from({
                length: report.page_count
              }, (_, i) => <option key={i + 1} value={i + 1}>{i + 1} of {report.page_count}</option>)}</select></label>
          <button type="button" disabled={busy || exporting || report.page === report.page_count} onClick={() => run(lastSpec, report.page + 1)} className="btn-outline theme-primary">Next</button>
        </section>}
      </>}
    </section>}
  </div>;
}

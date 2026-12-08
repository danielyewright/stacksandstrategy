import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "bootstrap/dist/css/bootstrap.css";
import "./style.css";
import Performance from "./Performance.jsx";
import Reports from "./Reports.jsx";
import ThemeMode from "./ThemeMode.jsx";
async function api(path, options = {}) {
  const {
    responseType,
    ...fetchOptions
  } = options;
  const response = await fetch("/api" + path, fetchOptions);
  if (response.status === 204) return;
  if (response.ok && responseType === "blob") return response.blob();
  const data = await response.json().catch(() => {
    throw new Error("The journal server is unavailable.");
  });
  if (!response.ok) {
    const message = Array.isArray(data.detail) ? data.detail.map(issue => issue.loc.at(-1) + " — " + issue.msg).join(". ") : data.detail;
    throw Object.assign(new Error(message || "Request failed."), {
      status: response.status
    });
  }
  return data;
}
function send(path, method, data) {
  return api(path, {
    method,
    headers: {
      "Content-Type": "application/json"
    },
    body: JSON.stringify(data)
  });
}
function localInput(date) {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}
function BackButton({
  onClick,
  children
}) {
  return <button type="button" className="btn-text theme-primary d-inline-flex align-items-center gap-1 p-0 mb-3 align-self-start" onClick={onClick}>
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false"><path d="m15 18-6-6 6-6" /></svg>
    {children}
  </button>;
}
const dateLabel = date => new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium"
}).format(new Date(date));
const tradeFields = [["setup", "Setup Name"], ["asset", "Pair/Asset"], ["direction", "Direction"], ["size", "Position Size"], ["rr_ratio", "RR Ratio"], ["stop", "Stop Loss"], ["target", "Take Profit"], ["result", "Result"], ["point_gain_loss", "Point Gain/Loss"], ["equity", "Equity"], ["pnl", "PNL (%)"], ["trade_rate", "Trade Rate"]];
const reviewFields = [["mindset", "How am I feeling about this trade?"], ["adherence", "Is the trade in accordance with my rules?"], ["execution", "Analysis and Execution"], ["management", "Trade Management"], ["mistakes", "Errors"], ["adjustment", "What needs to be improved"], ["notes", "Comments and Notes"]];
const checkinFields = [["adherence", "Is the trade in accordance with my rules?"], ["mistakes", "Errors"], ["adjustment", "What needs to be improved"]];
function TradeForm({
  trade,
  save,
  cancel,
  busy
}) {
  const initial = trade?.details ?? {};
  const [fields, setFields] = useState(() => {
    const local = localInput(trade ? new Date(trade.opened_at) : new Date());
    return {
      date: local.slice(0, 10),
      time: local.slice(11, 16),
      ...Object.fromEntries(tradeFields.map(([key]) => [key, initial[key] ?? ""]))
    };
  });
  const complete = Object.values(fields).every(value => String(value).trim() !== "");
  const set = (key, value) => setFields(previous => ({
    ...previous,
    [key]: value
  }));
  return <form className="card card-body p-3 trade-form vstack gap-3" onSubmit={event => {
    event.preventDefault();
    if (busy || !complete) return;
    const {
      date,
      time,
      ...values
    } = fields;
    values.asset = values.asset.trim().toUpperCase();
    values.setup = values.setup.trim();
    values.opened_at = new Date(date + "T" + time).toISOString();
    save(values);
  }}>
    <h1 className="fs-2xl mb-0">{trade ? "Edit trade" : "Log trade"}</h1>
    <div className="d-grid grid-cols-2 gap-3">
      <label className="form-label d-grid gap-2 min-w-0 m-0">Date<input type="date" required value={fields.date} onChange={event => set("date", event.target.value)} className="form-control" /></label>
      <label className="form-label d-grid gap-2 min-w-0 m-0">Time<input type="time" required value={fields.time} onChange={event => set("time", event.target.value)} className="form-control" /></label>
      {tradeFields.map(([key, label]) => <label key={key} className="form-label d-grid gap-2 min-w-0 m-0">{label}{key === "direction" || key === "result" || key === "trade_rate" ? <select aria-label={label} required value={fields[key]} onChange={event => set(key, event.target.value)} className="form-control">
              <option value="">Select</option>
              {(key === "direction" ? ["Long", "Short"] : key === "result" ? ["Win", "Loss", "Break-even"] : Array.from({
            length: 10
          }, (_, index) => index + 1)).map(value => <option key={value} value={value}>{key === "trade_rate" ? value + " / 10" : value}</option>)}
            </select> : <input required type={key === "asset" || key === "setup" ? "text" : "number"} maxLength={key === "asset" ? 32 : key === "setup" ? 120 : undefined} step="any" min={key === "size" ? "0.0000000001" : key === "rr_ratio" ? "0" : undefined} value={fields[key]} onChange={event => set(key, event.target.value)} className="form-control" />}</label>)}
    </div>
    {!complete && <small className="fg-3">Fill in every field to save the trade.</small>}
    <div className="d-flex flex-wrap gap-2"><button className="btn-solid theme-primary" disabled={busy || !complete}>Save trade</button><button type="button" onClick={cancel} className="btn-outline theme-primary">Cancel</button></div>
  </form>;
}
function TradeReview({
  trade,
  save,
  upload,
  back,
  edit,
  busy
}) {
  const [review, setReview] = useState(trade.review ?? {});
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const missingFields = tradeFields.filter(([key]) => trade.details[key] == null || String(trade.details[key]).trim() === "").map(([, label]) => label);
  if (!trade.opened_at) missingFields.push("Date and Time");
  const reviewLocked = missingFields.length > 0;
  const hasChanges = reviewFields.some(([key]) => (review[key] ?? "") !== (trade.review?.[key] ?? ""));
  const set = (key, value) => setReview(previous => ({
    ...previous,
    [key]: value
  }));
  if (previewOpen) return <>
    <BackButton onClick={() => setPreviewOpen(false)}>Trade review</BackButton>
    <CheckIn savedReview={trade.review} trade={trade} />
  </>;
  return <>
    <BackButton onClick={back}>Trade log</BackButton>
    <header className="d-flex align-items-center justify-content-between gap-3 mb-3">
      <div><h1 className="fs-2xl mb-0">{trade.details.asset} · {trade.details.direction}</h1><p className="mb-0">{trade.details.setup || "Trade review"}</p><small className="fg-3">{dateLabel(trade.opened_at)} · {trade.details.result || "—"}</small></div>
      <button onClick={edit} className="btn-outline theme-primary">Edit trade</button>
    </header>
    <div className="d-grid grid-cols-1 xl:grid-cols-2 gap-3 align-items-start">
      <div className="vstack gap-3 min-w-0">
        <section className="card card-body p-3 trade-details">
          <button className="btn-text theme-primary d-flex justify-content-between w-100 xl:d-none" onClick={() => setDetailsOpen(!detailsOpen)} aria-expanded={detailsOpen}>Trade details <span aria-hidden="true">{detailsOpen ? "−" : "+"}</span></button>
          <div className={detailsOpen ? "details-content d-block" : "details-content d-none xl:d-block"}>
            <h2 className="fs-xl mb-0">Trade details</h2>
            <dl className="mb-0"><div className="d-flex justify-content-between gap-3 py-2 border-top"><dt className="fw-medium">Date</dt><dd className="mb-0 font-tabular-nums">{dateLabel(trade.opened_at)}</dd></div><div className="d-flex justify-content-between gap-3 py-2 border-top"><dt className="fw-medium">Time</dt><dd className="mb-0 font-tabular-nums">{new Date(trade.opened_at).toLocaleTimeString([], {
                    hour: "numeric",
                    minute: "2-digit"
                  })}</dd></div>{tradeFields.map(([key, name]) => <div key={key} className="d-flex justify-content-between gap-3 py-2 border-top"><dt className="fw-medium">{name}</dt><dd className="mb-0 font-tabular-nums">{trade.details[key] == null ? "—" : key === "trade_rate" ? trade.details[key] + " / 10" : key === "pnl" ? trade.details[key] + "%" : trade.details[key]}</dd></div>)}</dl>
          </div>
        </section>
        <section className="card card-body p-3 chart vstack gap-3">
          <h2 className="fs-xl mb-0">Chart</h2>
          {trade.has_chart && <a href={"/api/trades/" + trade.id + "/chart"} target="_blank" rel="noreferrer"><img src={"/api/trades/" + trade.id + "/chart?v=" + (trade.chartVersion ?? "")} alt={trade.details.asset + " trade chart"} className="img-fluid w-100 object-fit-contain" /></a>}
          <label className="form-label d-grid gap-2 m-0 min-w-0">{trade.has_chart ? "Replace chart" : "Upload chart"}<input aria-label={trade.has_chart ? "Replace chart" : "Upload chart"} type="file" accept="image/png,image/jpeg,image/webp" disabled={busy} onChange={event => {
              const file = event.target.files[0];
              if (file) upload(file);
              event.target.value = "";
            }} className="form-control" /></label>
          <small className="fg-3">PNG, JPEG or WebP · up to 5 MB</small>
        </section>
      </div>
      <form className="card card-body p-3 review vstack gap-3" aria-busy={saving} onSubmit={async event => {
        event.preventDefault();
        if (busy || saving || !hasChanges || reviewLocked) return;
        setSaving(true);
        try {
          await save(review);
        } finally {
          setSaving(false);
        }
      }}>
        <h2 className="fs-xl mb-0">Review</h2>
        {reviewLocked && <div className="alert theme-success mb-0" role="status">
          <p className="mb-0">Complete the trade log before entering a review.</p>
          <p className="mb-0">Missing: {missingFields.join(", ")}.</p>
          <button type="button" disabled={busy} onClick={edit} className="btn-outline theme-primary">Complete trade log</button>
        </div>}
        <fieldset className="vstack gap-3 min-w-0 border-0 p-0" disabled={reviewLocked}>
        {reviewFields.map(([key, label], index) => <React.Fragment key={key}>
          {index === 0 && <h3 className="fs-lg mt-2 mb-0">Mindset</h3>}
          {index === 2 && <h3 className="fs-lg mt-2 mb-0">Trade Breakdown</h3>}
          <label className="form-label d-grid gap-2 min-w-0 m-0">{label}<textarea aria-label={label} rows={key === "notes" ? 5 : 3} maxLength={["adherence", "mistakes", "adjustment"].includes(key) ? 1000 : 4000} value={review[key] ?? ""} onChange={event => set(key, event.target.value)} className="form-control" /></label>
        </React.Fragment>)}
        <div className="d-flex flex-wrap gap-2 review-actions bg-body py-2"><button className="btn-solid theme-primary" disabled={busy || saving || !hasChanges}>{saving ? "Saving…" : "Save review"}</button><button type="button" disabled={saving} onClick={() => setPreviewOpen(true)} className="btn-outline theme-primary">Discord check-in</button></div>
        </fieldset>
      </form>
    </div>
  </>;
}
function CheckIn({
  savedReview,
  trade
}) {
  const [adherence, setAdherence] = useState(savedReview?.adherence ?? "");
  const [mistakes, setMistakes] = useState(savedReview?.mistakes ?? "");
  const [adjustment, setAdjustment] = useState(savedReview?.adjustment ?? "");
  const [sendNotice, setSendNotice] = useState("");
  const [sendError, setSendError] = useState("");
  const [sending, setSending] = useState(false);
  const [sentValues, setSentValues] = useState(null);
  const values = JSON.stringify({
    adherence,
    mistakes: mistakes.trim(),
    adjustment: adjustment.trim(),
    trade_id: trade?.id ?? null
  });
  async function sendToDiscord() {
    if (sending || sentValues === values) return;
    setSending(true);
    setSendNotice("");
    setSendError("");
    try {
      const result = await send("/checkins/discord", "POST", JSON.parse(values));
      setSentValues(values);
      setSendNotice(result.message);
    } catch (failure) {
      setSendError(failure.message);
    } finally {
      setSending(false);
    }
  }
  const fields = [[checkinFields[0][1], adherence.trim()], [checkinFields[1][1], mistakes.trim()], [checkinFields[2][1], adjustment.trim()]].filter(([, value]) => value);
  return <div className="card card-body p-3 trade-form vstack gap-3">
    <h1 className="fs-2xl mb-0">Discord check-in</h1>
    <p className="mb-0">Choose what to share, then send your check-in to the connected Discord channel.</p>
    <fieldset className="vstack gap-3 min-w-0 border-0 p-0" disabled={sending}>
    <label className="form-label d-grid gap-2 min-w-0 m-0">Is the trade in accordance with my rules?<textarea aria-label="Is the trade in accordance with my rules?" rows={3} maxLength={1000} value={adherence} onChange={event => {
          setAdherence(event.target.value);
          setSendNotice("");
        }} className="form-control" /></label>
    <label className="form-label d-grid gap-2 min-w-0 m-0">Errors<textarea aria-label="Errors" rows={3} maxLength={1000} value={mistakes} onChange={event => {
          setMistakes(event.target.value);
          setSendNotice("");
        }} className="form-control" /></label>
    <label className="form-label d-grid gap-2 min-w-0 m-0">What needs to be improved<textarea aria-label="What needs to be improved" rows={3} maxLength={1000} value={adjustment} onChange={event => {
          setAdjustment(event.target.value);
          setSendNotice("");
        }} className="form-control" /></label>
    </fieldset>
    <h2 className="fs-xl mb-0">Message preview</h2>
    <div className="discord-embed card card-body p-3 border-start border-4 border-primary bg-1 text-break"><h3 className="fs-lg mb-0">Trade check-in</h3>{fields.map(([name, value]) => <div key={name}><strong>{name}</strong><p className="mb-0">{value}</p></div>)}{trade?.has_chart && <img src={"/api/trades/" + trade.id + "/chart?v=" + (trade.chartVersion ?? "")} alt="Trade chart included with the Discord check-in" className="img-fluid w-100 object-fit-contain" />}<small className="fg-3">Stacks &amp; Strategy</small></div>
    <button type="button" className="btn-solid theme-primary" disabled={sending || sentValues === values || !fields.length} onClick={sendToDiscord}>{sending ? "Sending…" : sentValues === values ? "Sent to Discord" : "Send to Discord"}</button>
    <div role="status" aria-atomic="true">{sendNotice && <p className="alert theme-success mb-0">{sendNotice}</p>}</div>
    {sendError && <p role="alert" className="alert theme-danger mb-0">{sendError}</p>}
  </div>;
}
function App() {
  const [trades, setTrades] = useState([]);
  const [signedIn, setSignedIn] = useState(null);
  const [registration, setRegistration] = useState(false);
  const [page, setPage] = useState("journal");
  const [selected, setSelected] = useState(null);
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState(false);
  const [journalPage, setJournalPage] = useState(1);
  const journalHeading = useRef(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const trade = trades.find(item => item.id === selected);
  const visibleTrades = trades.filter(item => (!filter || !item.review) && (item.details.asset + " " + item.details.setup).toLowerCase().includes(query.trim().toLowerCase()));
  const pageSize = 10;
  const pageCount = Math.max(1, Math.ceil(visibleTrades.length / pageSize));
  const currentPage = Math.min(journalPage, pageCount);
  const pageStart = (currentPage - 1) * pageSize;
  const pageTrades = visibleTrades.slice(pageStart, pageStart + pageSize);
  useEffect(() => {
    setJournalPage(current => Math.min(current, pageCount));
  }, [pageCount]);
  function changeJournalPage(next) {
    setJournalPage(Math.max(1, Math.min(next, pageCount)));
    requestAnimationFrame(() => {
      journalHeading.current?.focus({
        preventScroll: true
      });
      journalHeading.current?.scrollIntoView({
        block: "start"
      });
    });
  }
  function refresh() {
    return api("/trades").then(items => {
      setTrades(items);
      setSignedIn(true);
    });
  }
  useEffect(() => {
    refresh().catch(failure => {
      setSignedIn(false);
      if (failure.status !== 401) setError(failure.message);
    });
  }, []);
  function navigate(destination, id = null) {
    setError("");
    setNotice("");
    setPage(destination);
    setSelected(id);
  }
  async function run(action) {
    setError("");
    setNotice("");
    setBusy(true);
    try {
      await action();
    } catch (failure) {
      if (failure.status === 401 && signedIn) {
        setSignedIn(false);
        setTrades([]);
        navigate("journal");
      }
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }
  function signOut() {
    return run(async () => {
      await api("/logout", {
        method: "POST"
      });
      setSignedIn(false);
      setTrades([]);
      setQuery("");
      setFilter(false);
      setJournalPage(1);
      navigate("journal");
    });
  }
  if (signedIn === null) return <main className="container py-5"><p role="status" className="mb-0">Loading journal…</p></main>;
  if (!signedIn) return <main className="auth container mx-auto py-5 px-3 vstack gap-3">
    <div className="d-flex align-items-center justify-content-between gap-2"><div className="fw-bold fs-lg mb-0">Stacks &amp; Strategy</div><ThemeMode /></div>
    <form className="card card-body p-3 trade-form vstack gap-3" key={String(registration)} onSubmit={event => {
      event.preventDefault();
      const values = Object.fromEntries(new FormData(event.currentTarget));
      run(async () => {
        if (registration) await send("/register", "POST", values);
        await send("/login", "POST", values);
        await refresh();
      });
    }}>
      <h1 className="fs-2xl mb-0">{registration ? "Create account" : "Sign in"}</h1>
      {error && <p role="alert" className="alert theme-danger mb-0">{error}</p>}
      <label className="form-label d-grid gap-2 min-w-0 m-0">Username<input name="username" required minLength={3} maxLength={32} autoComplete="username" className="form-control" /></label>
      <label className="form-label d-grid gap-2 min-w-0 m-0">Password<input name="password" required type="password" minLength={12} maxLength={128} autoComplete={registration ? "new-password" : "current-password"} className="form-control" /></label>
      {registration && <label className="form-label d-grid gap-2 min-w-0 m-0">Invitation code<input name="invite" required autoComplete="off" className="form-control" /></label>}
      <button className="btn-solid theme-primary" disabled={busy}>{registration ? "Create account" : "Sign in"}</button>
      <button type="button" className="btn-text theme-primary" onClick={() => {
        setRegistration(!registration);
        setError("");
      }}>{registration ? "Back to sign in" : "Use an invitation code"}</button>
    </form>
  </main>;
  return <div className="app-shell d-flex align-items-start">
    <aside className="app-sidebar bg-body border-end">
      <header className="app-topbar navbar bg-body border-bottom d-flex align-items-center justify-content-between gap-2 px-3 py-2 lg:align-items-start">
        <div className="navbar-brand fw-bold fs-md lg:fs-lg me-0 mb-0">Stacks &amp; Strategy</div>
        <div className="d-flex align-items-center gap-1"><ThemeMode /><button className="btn-text theme-primary" onClick={signOut} disabled={busy}>Sign out</button></div>
      </header>
      <nav className="app-nav nav nav-pills nav-justified gap-1 bg-body p-2 rounded-0 fw-bold" aria-label="Main navigation">
        <button className={!["checkin", "performance", "reports"].includes(page) ? "nav-link active fw-bold" : "nav-link fw-bold"} aria-current={!["checkin", "performance", "reports"].includes(page) ? "page" : undefined} onClick={() => navigate("journal")}>Journal</button>
        <button className={page === "performance" ? "nav-link active fw-bold" : "nav-link fw-bold"} aria-current={page === "performance" ? "page" : undefined} onClick={() => navigate("performance")}>Performance</button>
        <button className={page === "reports" ? "nav-link active fw-bold" : "nav-link fw-bold"} aria-current={page === "reports" ? "page" : undefined} onClick={() => navigate("reports")}>Reports</button>
        <button className={page === "checkin" ? "nav-link active fw-bold" : "nav-link fw-bold"} aria-current={page === "checkin" ? "page" : undefined} onClick={() => navigate("checkin")}>Check-in</button>
      </nav>
    </aside>
    <main className="app-main flex-fill min-w-0">
      <div className="app-feedback">
        <div role="alert">{error && <p className="alert theme-danger mb-0">{error}</p>}</div>
        <div role="status" aria-atomic="true">{notice && <p className="alert theme-success mb-0">{notice}</p>}</div>
      </div>
      {page === "journal" && <>
        <header className="d-flex flex-wrap align-items-center justify-content-between gap-3 mb-3"><h1 ref={journalHeading} tabIndex={-1} className="fs-2xl mb-0">Trade log</h1><button className="btn-solid theme-primary" onClick={() => navigate("new")}>Log trade</button></header>
        <input type="search" aria-label="Search trades" placeholder="Search trades" value={query} onChange={event => {
          setQuery(event.target.value);
          setJournalPage(1);
        }} className="form-control" />
        <div className="nav nav-pills gap-2 my-3"><button className={!filter ? "nav-link active" : "nav-link"} aria-pressed={!filter} onClick={() => {
            setFilter(false);
            setJournalPage(1);
          }}>All trades</button><button className={filter ? "nav-link active" : "nav-link"} aria-pressed={filter} onClick={() => {
            setFilter(true);
            setJournalPage(1);
          }}>Needs review</button></div>
        <p className="trade-count fg-3 fs-sm mb-2 mb-0" role="status" aria-atomic="true">{visibleTrades.length ? `${pageStart + 1}–${pageStart + pageTrades.length} of ${visibleTrades.length} trades` : "0 trades"}</p>
        {visibleTrades.length === 0 && <p className="alert theme-secondary mb-0">{trades.length ? "No trades match this view." : "Your journal is empty. Log a trade to get started."}</p>}
        <ul className="trades list-group list-unstyled gap-2 mb-0">{pageTrades.map(item => <li key={item.id}><button onClick={() => navigate("review", item.id)} className="list-group-item list-group-item-action rounded-3 border w-100 d-flex align-items-center justify-content-between gap-3">
          <span className="d-grid gap-1 min-w-0 text-break"><strong>{item.details.asset} · {item.details.direction}</strong><span className="d-grid gap-1 min-w-0 text-break">{item.details.setup || item.details.result}</span><small className="fg-3">{dateLabel(item.opened_at)}</small></span>
          <span className={item.review ? "badge badge-subtle rounded-pill theme-success" : "badge badge-subtle rounded-pill theme-primary"}>{item.review ? "Reviewed" : "Needs review"}</span>
        </button></li>)}</ul>
        {pageCount > 1 && <section className="pager d-grid grid-cols-3 align-items-end gap-2 mt-3" aria-label="Trade log pagination">
          <button type="button" disabled={currentPage === 1} onClick={() => changeJournalPage(currentPage - 1)} aria-label="Previous page" className="btn-outline theme-primary">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m15 18-6-6 6-6" /></svg>Previous
          </button>
          <label className="form-label d-grid gap-2 min-w-0 m-0">Page<select aria-label="Trade log page" value={currentPage} onChange={event => changeJournalPage(Number(event.target.value))} className="form-control">
            {Array.from({
                length: pageCount
              }, (_, index) => <option key={index + 1} value={index + 1}>{index + 1} of {pageCount}</option>)}
          </select></label>
          <button type="button" disabled={currentPage === pageCount} onClick={() => changeJournalPage(currentPage + 1)} aria-label="Next page" className="btn-outline theme-primary">Next
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m9 6 6 6-6 6" /></svg>
          </button>
        </section>}
      </>}
      {(page === "new" || page === "edit") && <TradeForm key={page + selected} trade={trade} busy={busy} cancel={() => trade ? navigate("review", trade.id) : navigate("journal")} save={values => run(async () => {
        const saved = await send(trade ? "/trades/" + trade.id : "/trades", trade ? "PUT" : "POST", values);
        await refresh();
        navigate("review", saved.id);
        setNotice("Trade saved.");
      })} />}
      {page === "review" && trade && <TradeReview key={trade.id} trade={trade} busy={busy} back={() => navigate("journal")} edit={() => navigate("edit", trade.id)} save={values => run(async () => {
        await send("/trades/" + trade.id + "/review", "PUT", values);
        await refresh();
        setNotice("Review saved.");
      })} upload={file => run(async () => {
        await api("/trades/" + trade.id + "/chart", {
          method: "PUT",
          body: file
        });
        setTrades(items => items.map(item => item.id === trade.id ? {
          ...item,
          has_chart: true,
          chartVersion: Date.now()
        } : item));
        setNotice("Chart uploaded.");
      })} />}
      {page === "checkin" && <><BackButton onClick={() => trade ? navigate("review", trade.id) : navigate("journal")}>{trade ? "Trade review" : "Trade log"}</BackButton><CheckIn /></>}
      {page === "performance" && <Performance api={api} send={send} />}
      {page === "reports" && <Reports api={api} send={send} />}
    </main>
  </div>;
}
createRoot(document.getElementById("root")).render(<App />);

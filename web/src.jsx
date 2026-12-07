import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

async function api(path, options = {}) {
  const response = await fetch("/api" + path, options);
  if (response.status === 204) return;
  const data = await response.json().catch(() => {
    throw new Error("The journal server is unavailable.");
  });
  if (!response.ok) {
    const message = Array.isArray(data.detail)
      ? data.detail.map((issue) => issue.loc.at(-1) + " — " + issue.msg).join(". ")
      : data.detail;
    throw Object.assign(new Error(message || "Request failed."), { status: response.status });
  }
  return data;
}

function send(path, method, data) {
  return api(path, {
    method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
  });
}

function localInput(date) {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

const dateLabel = (date) => new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date(date));
const detailFields = [
  ["size", "Position size"], ["entry", "Entry price"], ["exit", "Exit price"],
  ["stop", "Stop loss"], ["target", "Take profit"], ["pnl", "P&L"], ["equity", "Equity"],
];
const reviewFields = [
  ["mindset", "Mindset"], ["execution", "Analysis and execution"],
  ["management", "Trade management"], ["mistakes", "Mistakes"], ["lesson", "Lesson learned"],
  ["adjustment", "What will you change next time?"], ["notes", "Additional notes"],
];

function TradeForm({ trade, save, cancel, busy }) {
  const initial = trade?.details ?? {};
  return (
    <form className="panel trade-form" onSubmit={(event) => {
      event.preventDefault();
      const values = Object.fromEntries(new FormData(event.currentTarget));
      values.asset = values.asset.trim().toUpperCase();
      values.opened_at = new Date(values.opened_at).toISOString();
      for (const [key] of detailFields) values[key] = values[key] || null;
      save(values);
    }}>
      <h1>{trade ? "Edit trade" : "Log trade"}</h1>
      <div className="form-grid">
        <label>Asset<input name="asset" required maxLength={32} placeholder="ES" defaultValue={initial.asset} /></label>
        <label>Setup<input name="setup" maxLength={120} placeholder="Opening range retest" defaultValue={initial.setup} /></label>
        <label>Direction<select name="direction" defaultValue={initial.direction}><option>Long</option><option>Short</option></select></label>
        <label>Position status<select name="status" defaultValue={initial.status}><option>Open</option><option>Closed</option></select></label>
        <label className="wide">Entry date and time<input type="datetime-local" name="opened_at" required defaultValue={localInput(trade ? new Date(trade.opened_at) : new Date())} /></label>
      </div>
      <details open={Boolean(trade)}>
        <summary>Prices, size and outcome</summary>
        <div className="form-grid">
          {detailFields.map(([key, label]) => <label key={key}>{label}<input name={key} type="number" step="any" min={key === "size" ? "0.0000000001" : undefined} defaultValue={initial[key] ?? ""} /></label>)}
        </div>
      </details>
      <div className="actions"><button className="primary" disabled={busy}>Save trade</button><button type="button" onClick={cancel}>Cancel</button></div>
    </form>
  );
}

function TradeReview({ trade, save, upload, back, edit, busy }) {
  const [review, setReview] = useState(trade.review ?? {});
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);
  const set = (key, value) => setReview((previous) => ({ ...previous, [key]: value }));
  if (previewOpen) return <>
    <button className="link" onClick={() => setPreviewOpen(false)}>‹ Trade review</button>
    <CheckIn adherenceDefault={review.adherence} />
  </>;
  return <>
    <button className="link" onClick={back}>‹ Trade log</button>
    <header className="trade-header">
      <div><h1>{trade.details.asset} · {trade.details.direction}</h1><p>{trade.details.setup || "Trade review"}</p><small>{dateLabel(trade.opened_at)} · {trade.details.status}</small></div>
      <button onClick={edit}>Edit trade</button>
    </header>
    <div className="review-layout">
      <div className="context">
        <section className="panel trade-details">
          <button className="details-toggle" onClick={() => setDetailsOpen(!detailsOpen)} aria-expanded={detailsOpen}>Trade details <span aria-hidden="true">{detailsOpen ? "−" : "+"}</span></button>
          <div className={detailsOpen ? "details-content expanded" : "details-content"}>
            <h2>Trade details</h2>
            <dl>{detailFields.map(([key, name]) => <div key={key}><dt>{name}</dt><dd>{trade.details[key] ?? "—"}</dd></div>)}</dl>
          </div>
        </section>
        <section className="panel chart">
          <h2>Chart</h2>
          {trade.has_chart && <a href={"/api/trades/" + trade.id + "/chart"} target="_blank" rel="noreferrer"><img src={"/api/trades/" + trade.id + "/chart?v=" + (trade.chartVersion ?? "")} alt={trade.details.asset + " trade chart"} /></a>}
          <label className="upload">{trade.has_chart ? "Replace chart" : "Upload chart"}<input aria-label={trade.has_chart ? "Replace chart" : "Upload chart"} type="file" accept="image/png,image/jpeg,image/webp" disabled={busy} onChange={(event) => {
            const file = event.target.files[0];
            if (file) upload(file);
            event.target.value = "";
          }} /></label>
          <small>PNG, JPEG or WebP · up to 5 MB</small>
        </section>
      </div>
      <form className="panel review" onSubmit={(event) => {
        event.preventDefault();
        save(review);
      }}>
        <h2>Review</h2>
        <fieldset><legend>Did you follow your rules?</legend>
          <div className="segmented">{["Yes", "Partly", "No"].map((choice) => <label key={choice}>
            <input required type="radio" name="adherence" checked={review.adherence === choice} onChange={() => set("adherence", choice)} /><span>{choice}</span>
          </label>)}</div>
        </fieldset>
        {reviewFields.map(([key, label]) => <label key={key}>{label}<textarea rows={2} maxLength={["mistakes","lesson","adjustment"].includes(key) ? 1000 : 4000} value={review[key] ?? ""} onChange={(event) => set(key, event.target.value)} /></label>)}
        <label>Execution quality<select value={review.rating ?? ""} onChange={(event) => set("rating", event.target.value ? Number(event.target.value) : null)}>
          <option value="">Select a rating</option>{Array.from({ length: 10 }, (_, index) => <option key={index} value={index + 1}>{index + 1} / 10</option>)}
        </select></label>
        <div className="actions review-actions"><button className="primary" disabled={busy}>Save review</button><button type="button" onClick={() => setPreviewOpen(true)}>Preview Discord check-in</button></div>
      </form>
    </div>
  </>;
}

function CheckIn({ adherenceDefault }) {
  const [adherence, setAdherence] = useState(adherenceDefault ?? "");
  const [lesson, setLesson] = useState("");
  const [adjustment, setAdjustment] = useState("");
  const [sendNotice, setSendNotice] = useState("");
  function sendToDiscord() {
    // Wire the preview message to a server-side Discord integration later.
    setSendNotice("Discord sending isn't configured yet. Your check-in has not been sent.");
  }
  const message = ["**Trade check-in**", adherence && "**Rule adherence:** " + adherence, lesson.trim() && "**Lesson:** " + lesson.trim(), adjustment.trim() && "**Next session:** " + adjustment.trim()].filter(Boolean).join("\n");
  return <div className="panel trade-form">
    <h1>Discord check-in</h1>
    <p>Choose what to share and preview your Discord check-in. Sending will be available once Discord is connected.</p>
    <label>Rule adherence<select value={adherence} onChange={(event) => { setAdherence(event.target.value); setSendNotice(""); }}><option value="">Skip</option><option>Yes</option><option>Partly</option><option>No</option></select></label>
    <label>Lesson learned<textarea maxLength={750} value={lesson} onChange={(event) => { setLesson(event.target.value); setSendNotice(""); }} /></label>
    <label>Next session<textarea maxLength={750} value={adjustment} onChange={(event) => { setAdjustment(event.target.value); setSendNotice(""); }} /></label>
    <h2>Message preview</h2>
    <pre>{message}</pre>
    <button type="button" className="primary" disabled={!adherence && !lesson.trim() && !adjustment.trim()} onClick={sendToDiscord}>Send to Discord</button>
    {sendNotice && <p role="status" className="notice">{sendNotice}</p>}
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
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const trade = trades.find((item) => item.id === selected);

  function refresh() {
    return api("/trades").then((items) => { setTrades(items); setSignedIn(true); });
  }

  useEffect(() => {
    refresh().catch((failure) => {
      setSignedIn(false);
      if (failure.status !== 401) setError(failure.message);
    });
  }, []);

  function navigate(destination, id = null) {
    setError(""); setNotice(""); setPage(destination); setSelected(id);
  }

  async function run(action) {
    setError(""); setNotice(""); setBusy(true);
    try { await action(); }
    catch (failure) {
      if (failure.status === 401 && signedIn) {
        setSignedIn(false); setTrades([]); navigate("journal");
      }
      setError(failure.message);
    } finally { setBusy(false); }
  }

  if (signedIn === null) return <main><p role="status">Loading journal…</p></main>;
  if (!signedIn) return <main className="auth">
    <div className="brand">Stacks &amp; Strategy</div>
    <form className="panel trade-form" key={String(registration)} onSubmit={(event) => {
      event.preventDefault();
      const values = Object.fromEntries(new FormData(event.currentTarget));
      run(async () => {
        if (registration) await send("/register", "POST", values);
        await send("/login", "POST", values);
        await refresh();
      });
    }}>
      <h1>{registration ? "Create account" : "Sign in"}</h1>
      {error && <p role="alert" className="error">{error}</p>}
      <label>Username<input name="username" required minLength={3} maxLength={32} autoComplete="username" /></label>
      <label>Password<input name="password" required type="password" minLength={12} maxLength={128} autoComplete={registration ? "new-password" : "current-password"} /></label>
      {registration && <label>Invitation code<input name="invite" required autoComplete="off" /></label>}
      <button className="primary" disabled={busy}>{registration ? "Create account" : "Sign in"}</button>
      <button type="button" className="link" onClick={() => { setRegistration(!registration); setError(""); }}>{registration ? "Back to sign in" : "Use an invitation code"}</button>
    </form>
  </main>;

  const visibleTrades = trades.filter((item) => (!filter || !item.review) &&
    (item.details.asset + " " + item.details.setup).toLowerCase().includes(query.trim().toLowerCase()));
  return <div className="shell">
    <aside>
      <div className="brand">Stacks &amp; Strategy</div>
      <nav aria-label="Main navigation">
        <button aria-current={page !== "checkin" ? "page" : undefined} onClick={() => navigate("journal")}>Journal</button>
        <button aria-current={page === "checkin" ? "page" : undefined} onClick={() => navigate("checkin")}>Check-ins</button>
      </nav>
      <button className="signout" disabled={busy} onClick={() => run(async () => {
        await api("/logout", { method: "POST" });
        setSignedIn(false); setTrades([]); setQuery(""); setFilter(false); navigate("journal");
      })}>Sign out</button>
    </aside>
    <main>
      {error && <p role="alert" className="error">{error}</p>}
      {notice && <p role="status" className="notice">{notice}</p>}
      {page === "journal" && <>
        <header className="log-header"><h1>Trade log</h1><button className="primary log-action" onClick={() => navigate("new")}>Log trade</button></header>
        <input type="search" aria-label="Search trades" placeholder="Search trades" value={query} onChange={(event) => setQuery(event.target.value)} />
        <div className="filters"><button aria-pressed={!filter} onClick={() => setFilter(false)}>All trades</button><button aria-pressed={filter} onClick={() => setFilter(true)}>Needs review</button></div>
        {visibleTrades.length === 0 && <p className="empty">{trades.length ? "No trades match this view." : "Your journal is empty. Log a trade to get started."}</p>}
        <ul className="trades">{visibleTrades.map((item) => <li key={item.id}><button onClick={() => navigate("review", item.id)}>
          <span><strong>{item.details.asset} · {item.details.direction}</strong><span>{item.details.setup || item.details.status}</span><small>{dateLabel(item.opened_at)}</small></span>
          <span className={item.review ? "badge reviewed" : "badge"}>{item.review ? "Reviewed" : "Needs review"}</span>
        </button></li>)}</ul>
      </>}
      {(page === "new" || page === "edit") && <TradeForm key={page + selected} trade={trade} busy={busy}
        cancel={() => trade ? navigate("review", trade.id) : navigate("journal")}
        save={(values) => run(async () => {
          const saved = await send(trade ? "/trades/" + trade.id : "/trades", trade ? "PUT" : "POST", values);
          await refresh(); navigate("review", saved.id); setNotice("Trade saved.");
        })} />}
      {page === "review" && trade && <TradeReview key={trade.id} trade={trade} busy={busy}
        back={() => navigate("journal")} edit={() => navigate("edit", trade.id)}
        save={(values) => run(async () => {
          await send("/trades/" + trade.id + "/review", "PUT", values);
          await refresh(); setNotice("Review saved.");
        })}
        upload={(file) => run(async () => {
          await api("/trades/" + trade.id + "/chart", { method: "PUT", body: file });
          setTrades((items) => items.map((item) => item.id === trade.id ? { ...item, has_chart: true, chartVersion: Date.now() } : item));
          setNotice("Chart uploaded.");
        })} />}
      {page === "checkin" && <><button className="link" onClick={() => trade ? navigate("review", trade.id) : navigate("journal")}>‹ {trade ? "Trade review" : "Trade log"}</button><CheckIn /></>}
    </main>
  </div>;
}

createRoot(document.getElementById("root")).render(<App />);



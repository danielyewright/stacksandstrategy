import React, { useEffect, useState } from "react";
const emotions = ["Confident", "Stressed", "Excited", "FOMO", "Good", "Anxiety"];
const prompts = [["emotion_triggers", "What caused you to feel this way? Can you identify a trigger or pattern in your behavior?"], ["emotional_plan", "Now that you're aware of your emotional patterns, how can you ensure similar or different feelings in the future?"], ["feelings_influence", "Do you believe your feelings influenced your decision-making before placing trades?"]];
const blankReflection = () => ({
  emotions: [],
  emotion_triggers: "",
  emotional_plan: "",
  feelings_influence: "",
  mistakes: Array.from({
    length: 6
  }, () => ({
    text: "",
    checked: false
  })),
  mistake_plan: "",
  positives: Array.from({
    length: 6
  }, () => ({
    text: "",
    checked: false
  })),
  positive_plan: ""
});
const format = (value, suffix = "") => value == null ? "—" : new Intl.NumberFormat(undefined, {
  maximumFractionDigits: 2
}).format(Number(value)) + suffix;
function Reflection({
  batch,
  send,
  onSaved
}) {
  const [draft, setDraft] = useState(() => batch.reflection ?? blankReflection());
  const [saved, setSaved] = useState(() => JSON.stringify(batch.reflection ?? blankReflection()));
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const dirty = JSON.stringify(draft) !== saved;
  function set(key, value) {
    setDraft(previous => ({
      ...previous,
      [key]: value
    }));
    setNotice("");
  }
  function checklist(key, title) {
    return <fieldset className="vstack gap-2 min-w-0 border-0 p-0"><legend className="form-label fs-md mb-2">{title}</legend>
      {draft[key].map((item, index) => <div className="d-flex align-items-center gap-2" key={index}>
        <input type="checkbox" aria-label={`${key === "mistakes" ? "Mistake" : "Positive occurrence"} ${index + 1} marked`} checked={item.checked} onChange={event => set(key, draft[key].map((entry, i) => i === index ? {
          ...entry,
          checked: event.target.checked
        } : entry))} className="check theme-primary" />
        <input type="text" aria-label={`${key === "mistakes" ? "Mistake" : "Positive occurrence"} ${index + 1}`} maxLength={1000} value={item.text} onChange={event => set(key, draft[key].map((entry, i) => i === index ? {
          ...entry,
          text: event.target.value
        } : entry))} className="form-control" />
      </div>)}
    </fieldset>;
  }
  return <form onSubmit={async event => {
    event.preventDefault();
    if (busy || !dirty) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await send(`/performance/${batch.batch_index}`, "PUT", draft);
      setDraft(result);
      setSaved(JSON.stringify(result));
      onSaved(result);
      setNotice("Performance review saved.");
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }} className="vstack gap-3">
    <div className="app-feedback"><div role="status" aria-atomic="true">{notice && <p className="alert theme-success mb-0">{notice}</p>}</div>{error && <p role="alert" className="alert theme-danger mb-0">{error}</p>}</div>
    <fieldset disabled={busy} className="d-grid grid-cols-1 xl:grid-cols-2 gap-3 min-w-0 border-0 p-0">
      <section className="card card-body p-3 vstack gap-3 min-w-0">
        <h2 className="fs-xl mb-0">Mindset</h2>
        <fieldset className="border-0 p-0"><legend className="form-label fs-md mb-2">Which emotions did you encounter in these {batch.metrics.trades} trades?</legend>
          <div className="d-flex flex-wrap gap-3">{emotions.map(emotion => <label key={emotion} className="form-label d-inline-flex align-items-center gap-2 m-0 py-1"><input type="checkbox" checked={draft.emotions.includes(emotion)} onChange={event => set("emotions", event.target.checked ? [...draft.emotions, emotion] : draft.emotions.filter(item => item !== emotion))} className="check theme-primary" />{emotion}</label>)}</div>
        </fieldset>
        {prompts.map(([key, label]) => <label key={key} className="form-label d-grid gap-2 min-w-0 m-0">{label}<textarea aria-label={label} rows={4} maxLength={4000} value={draft[key]} onChange={event => set(key, event.target.value)} className="form-control" /></label>)}
      </section>
      <section className="card card-body p-3 vstack gap-3 min-w-0">
        <h2 className="fs-xl mb-0">Review and improvement</h2>
        {checklist("mistakes", "Summarize the mistakes made in these trades.")}
        <label className="form-label d-grid gap-2 min-w-0 m-0">What steps can I take to improve?<textarea aria-label="Steps to improve after mistakes" rows={4} maxLength={4000} value={draft.mistake_plan} onChange={event => set("mistake_plan", event.target.value)} className="form-control" /></label>
        {checklist("positives", "List all the improvements / positive occurrences during the trades.")}
        <label className="form-label d-grid gap-2 min-w-0 m-0">What steps can I take to improve?<textarea aria-label="Steps to build on positive occurrences" rows={4} maxLength={4000} value={draft.positive_plan} onChange={event => set("positive_plan", event.target.value)} className="form-control" /></label>
      </section>
    </fieldset>
    <div className="d-flex flex-wrap gap-2 performance-actions py-3 bg-1"><button className="btn-solid theme-primary" disabled={busy || !dirty}>{busy ? "Saving…" : "Save performance review"}</button></div>
  </form>;
}
export default function Performance({
  api,
  send
}) {
  const [data, setData] = useState(null);
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
    setError("");
    api("/performance?timezone=" + encodeURIComponent(timezone), {
      signal: controller.signal
    }).then(result => {
      setData(result);
      setSelected(result.batches.at(-1)?.batch_index ?? null);
    }).catch(failure => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [attempt]);
  const batch = data?.batches.find(item => item.batch_index === selected);
  return <div className="vstack gap-3">
    <header><h1 className="fs-2xl mb-0">Trade performance</h1><p className="mb-0">Review your results and habits in groups of 10 trades.</p></header>
    {error && <div><p role="alert" className="alert theme-danger mb-0">{error}</p><button onClick={() => setAttempt(value => value + 1)} className="btn-outline theme-primary">Try again</button></div>}
    {!data && !error && <p role="status" className="mb-0">Loading performance…</p>}
    {data && !data.batches.length && <p className="alert theme-secondary mb-0">Log your first trade to start tracking performance.</p>}
    {batch && <>
      <div className="d-grid gap-2">
        <label className="form-label d-grid gap-2 min-w-0 m-0">Trades<select aria-label="Trades" value={selected} onChange={event => setSelected(Number(event.target.value))} className="form-control">
          {data.batches.map(item => <option key={item.batch_index} value={item.batch_index}>Trades {item.start}–{item.end}{item.metrics.trades < 10 ? ` · ${item.metrics.trades}/10` : ""}</option>)}
        </select></label>
        <p className="mb-0">{batch.metrics.trades < 10 ? `Group in progress · ${batch.metrics.trades} of 10 trades logged. You can save reflections now.` : "Complete group · 10 trades logged."}</p>
      </div>
      <section className="card card-body p-3" aria-label="Performance summary">
        <dl className="performance-metrics row row-cols-2 md:row-cols-5 g-3 m-0 mb-0">
          {[["Trades", `${batch.start}–${batch.end}`], ["Wins", batch.metrics.wins], ["Losses", batch.metrics.losses], ["Win Rate", format(batch.metrics.win_rate, "%")], ["Equity", format(batch.metrics.equity)], ["PNL", format(batch.metrics.pnl, "%")], ["Profitable Days", batch.metrics.profitable_days == null ? "—" : `${batch.metrics.profitable_days} / ${batch.metrics.trading_days}`], ["Avg Daily Close", format(batch.metrics.avg_daily_close)], ["Avg Win", format(batch.metrics.avg_win, "%")], ["Avg Loss", format(batch.metrics.avg_loss, "%")]].map(([name, value]) => <div key={name} className="d-grid gap-1 rounded-3 bg-1 p-3"><dt className="fg-3 fs-sm fw-normal">{name}</dt><dd className="fs-xl fw-bold font-tabular-nums mb-0 text-break">{value}</dd></div>)}
        </dl>
        {!!batch.metrics.break_even && <small className="fg-3">{batch.metrics.break_even} break-even {batch.metrics.break_even === 1 ? "trade" : "trades"} included in the trade count and win-rate denominator.</small>}
        {!!batch.metrics.missing_pnl && <p className="alert theme-danger mb-0">{batch.metrics.missing_pnl} trades need PNL values before group PNL and profitable days can be calculated.</p>}
        <details className="mt-3"><summary className="fw-semibold py-2">How these numbers are calculated</summary>
          <p className="mb-0">Groups follow the order trades were logged. Win Rate is wins divided by all trades, including break-even results. PNL sums recorded trade percentages; it is not a compounded account return. Avg Win and Avg Loss average the recorded PNL percentages for winning and losing trades.</p>
          <p className="mb-0">Equity is the latest recorded equity by trade date. Profitable Days counts trade dates whose combined PNL is above zero. Avg Daily Close averages each trading day's last recorded equity. Dates use {data.timezone}; only days with trades in this group are included. Missing values display as —.</p>
        </details>
      </section>
      <Reflection key={batch.batch_index} batch={batch} send={send} onSaved={reflection => setData(previous => ({
        ...previous,
        batches: previous.batches.map(item => item.batch_index === batch.batch_index ? {
          ...item,
          reflection
        } : item)
      }))} />
    </>}
  </div>;
}

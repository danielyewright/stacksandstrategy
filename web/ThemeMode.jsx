import React, { useEffect, useId, useRef, useState, useSyncExternalStore } from "react";

const modes = [{ value: "light", label: "Light" }, { value: "dark", label: "Dark" }, { value: "auto", label: "Auto" }];
// Bootstrap Icons (MIT); license: /licenses/bootstrap-icons.txt
const modePaths = {
  "light": [
    "M8 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8M8 0a.5.5 0 0 1 .5.5v2a.5.5 0 0 1-1 0v-2A.5.5 0 0 1 8 0m0 13a.5.5 0 0 1 .5.5v2a.5.5 0 0 1-1 0v-2A.5.5 0 0 1 8 13m8-5a.5.5 0 0 1-.5.5h-2a.5.5 0 0 1 0-1h2a.5.5 0 0 1 .5.5M3 8a.5.5 0 0 1-.5.5h-2a.5.5 0 0 1 0-1h2A.5.5 0 0 1 3 8m10.657-5.657a.5.5 0 0 1 0 .707l-1.414 1.415a.5.5 0 1 1-.707-.708l1.414-1.414a.5.5 0 0 1 .707 0m-9.193 9.193a.5.5 0 0 1 0 .707L3.05 13.657a.5.5 0 0 1-.707-.707l1.414-1.414a.5.5 0 0 1 .707 0m9.193 2.121a.5.5 0 0 1-.707 0l-1.414-1.414a.5.5 0 0 1 .707-.707l1.414 1.414a.5.5 0 0 1 0 .707M4.464 4.465a.5.5 0 0 1-.707 0L2.343 3.05a.5.5 0 1 1 .707-.707l1.414 1.414a.5.5 0 0 1 0 .708"
  ],
  "dark": [
    "M6 .278a.77.77 0 0 1 .08.858 7.2 7.2 0 0 0-.878 3.46c0 4.021 3.278 7.277 7.318 7.277q.792-.001 1.533-.16a.79.79 0 0 1 .81.316.73.73 0 0 1-.031.893A8.35 8.35 0 0 1 8.344 16C3.734 16 0 12.286 0 7.71 0 4.266 2.114 1.312 5.124.06A.75.75 0 0 1 6 .278",
    "M10.794 3.148a.217.217 0 0 1 .412 0l.387 1.162c.173.518.579.924 1.097 1.097l1.162.387a.217.217 0 0 1 0 .412l-1.162.387a1.73 1.73 0 0 0-1.097 1.097l-.387 1.162a.217.217 0 0 1-.412 0l-.387-1.162A1.73 1.73 0 0 0 9.31 6.593l-1.162-.387a.217.217 0 0 1 0-.412l1.162-.387a1.73 1.73 0 0 0 1.097-1.097zM13.863.099a.145.145 0 0 1 .274 0l.258.774c.115.346.386.617.732.732l.774.258a.145.145 0 0 1 0 .274l-.774.258a1.16 1.16 0 0 0-.732.732l-.258.774a.145.145 0 0 1-.274 0l-.258-.774a1.16 1.16 0 0 0-.732-.732l-.774-.258a.145.145 0 0 1 0-.274l.774-.258c.346-.115.617-.386.732-.732z"
  ],
  "auto": [
    "M8 15A7 7 0 1 0 8 1zm0 1A8 8 0 1 1 8 0a8 8 0 0 1 0 16"
  ]
};
function ModeIcon({ mode }) {
  return <svg width="20" height="20" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true" focusable="false">
    {modePaths[mode].map((path, index) => <path key={index} d={path} />)}
  </svg>;
}

export default function ThemeMode() {
  const preference = useSyncExternalStore(window.journalTheme.subscribe, window.journalTheme.getPreference);
  const [open, setOpen] = useState(false);
  const wrapper = useRef(null), trigger = useRef(null), items = useRef([]);
  const menuId = useId();
  const current = modes.find(mode => mode.value === preference);
  useEffect(() => {
    if (!open) return;
    items.current[modes.findIndex(mode => mode.value === preference)]?.focus();
    const outside = event => { if (!wrapper.current?.contains(event.target)) setOpen(false); };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);
  function close() { setOpen(false); trigger.current?.focus(); }
  return <div ref={wrapper} className="position-relative" onKeyDown={event => {
    if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); close(); }
    else if (event.key === "Tab") setOpen(false);
    else if (["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
      event.preventDefault();
      if (!open) { setOpen(true); return; }
      const index = items.current.indexOf(document.activeElement);
      const next = event.key === "Home" ? 0 : event.key === "End" ? 2 : (index + (event.key === "ArrowDown" ? 1 : 2)) % 3;
      items.current[next]?.focus();
    }
  }}>
    <button ref={trigger} type="button" className="btn-text theme-primary fg-body gap-2" aria-label={`Color mode: ${current.label}`} title={`Color mode: ${current.label}`} aria-haspopup="menu" aria-expanded={open} aria-controls={menuId} onClick={() => setOpen(value => !value)}>
      <ModeIcon mode={preference} /><span className="d-none sm:d-inline">{current.label}</span><svg width="12" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false"><path d="m4 6 4-4 4 4M4 10l4 4 4-4" /></svg>
    </button>
    {open && <div id={menuId} role="menu" aria-label="Color mode" className="menu show position-absolute top-100 mt-1 theme-menu">
      {modes.map((mode, index) => <button key={mode.value} ref={element => { items.current[index] = element; }} type="button" role="menuitemradio" aria-checked={preference === mode.value} tabIndex={-1} className={`menu-item py-5 ${preference === mode.value ? "selected" : ""}`} onClick={() => { window.journalTheme.setPreference(mode.value); close(); }}>
        <ModeIcon mode={mode.value} /><span>{mode.label}</span>{preference === mode.value && <span className="ms-auto" aria-hidden="true">✓</span>}
      </button>)}
    </div>}
  </div>;
}

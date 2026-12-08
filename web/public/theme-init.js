/* Apply the stored mode before the app and its CSS render. */
(() => {
  const storageKey = "stacksandstrategy.color-mode";
  const choices = ["light", "dark", "auto"];
  const system = window.matchMedia("(prefers-color-scheme: dark)");
  const valid = value => choices.includes(value) ? value : "auto";
  let preference = "auto";
  try { preference = valid(localStorage.getItem(storageKey)); } catch { /* Storage can be disabled. */ }

  function apply() {
    const resolved = preference === "auto" ? system.matches ? "dark" : "light" : preference;
    document.documentElement.dataset.bsTheme = resolved;
    document.documentElement.dataset.colorMode = preference;
    document.documentElement.style.colorScheme = resolved;
    const chrome = document.querySelector('meta[name="theme-color"]');
    if (chrome) chrome.content = resolved === "dark" ? "#0b0d10" : "#ffffff";
    window.dispatchEvent(new Event("journal-theme-change"));
  }
  window.journalTheme = Object.freeze({
    getPreference: () => preference,
    setPreference(value) {
      preference = valid(value);
      try { localStorage.setItem(storageKey, preference); } catch { /* Keep the current tab usable. */ }
      apply();
    },
    subscribe(listener) {
      window.addEventListener("journal-theme-change", listener);
      return () => window.removeEventListener("journal-theme-change", listener);
    },
  });
  system.addEventListener("change", () => { if (preference === "auto") apply(); });
  window.addEventListener("storage", event => {
    if (event.key === storageKey || event.key === null) { preference = valid(event.newValue); apply(); }
  });
  apply();
})();

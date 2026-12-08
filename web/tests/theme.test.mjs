import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../public/theme-init.js', import.meta.url), 'utf8');
function setup({ stored = null, dark = false, blocked = false, meta = true } = {}) {
  const window = new EventTarget(), system = new EventTarget();
  system.matches = dark; window.matchMedia = () => system;
  const root = { dataset: {}, style: {} }, chrome = { content: '' };
  let saved = stored;
  const storage = {
    getItem() { if (blocked) throw new Error('Storage blocked'); return saved; },
    setItem(key, value) { if (blocked) throw new Error('Storage blocked'); saved = value; },
  };
  vm.runInNewContext(source, { window, document: { documentElement: root, querySelector: () => meta ? chrome : null }, localStorage: storage, Event });
  return { window, system, root, chrome, saved: () => saved,
    os(value) { system.matches = value; system.dispatchEvent(new Event('change')); },
    storage(value) { const event = new Event('storage'); event.key = 'stacksandstrategy.color-mode'; event.newValue = value; window.dispatchEvent(event); },
  };
}

test('first render follows the OS when no preference is stored', () => {
  const app = setup({ dark: true });
  assert.equal(app.root.dataset.bsTheme, 'dark');
  assert.equal(app.root.dataset.colorMode, 'auto');
  assert.equal(app.root.style.colorScheme, 'dark');
  assert.equal(app.chrome.content, '#0b0d10');
});
test('saved explicit mode overrides the OS on first render', () => {
  const app = setup({ dark: true, stored: 'light' });
  assert.equal(app.root.dataset.bsTheme, 'light');
  app.os(false); app.os(true);
  assert.equal(app.root.dataset.bsTheme, 'light');
});
test('selection persists and auto follows later OS changes', () => {
  const app = setup();
  app.window.journalTheme.setPreference('dark');
  assert.equal(app.saved(), 'dark');
  assert.equal(app.root.dataset.bsTheme, 'dark');
  app.window.journalTheme.setPreference('auto');
  assert.equal(app.root.dataset.bsTheme, 'light');
  app.os(true); assert.equal(app.root.dataset.bsTheme, 'dark');
  app.os(false); assert.equal(app.root.dataset.bsTheme, 'light');
});
test('stored selections are synchronized from other tabs', () => {
  const app = setup();
  app.storage('dark'); assert.equal(app.window.journalTheme.getPreference(), 'dark');
  app.storage(null); assert.equal(app.window.journalTheme.getPreference(), 'auto');
});
test('invalid values fall back to auto', () => {
  const app = setup({ stored: 'invalid', dark: true });
  assert.equal(app.window.journalTheme.getPreference(), 'auto');
  app.window.journalTheme.setPreference('unsupported');
  assert.equal(app.root.dataset.bsTheme, 'dark');
});
test('blocked browser storage does not break rendering or selection', () => {
  const app = setup({ blocked: true });
  assert.doesNotThrow(() => app.window.journalTheme.setPreference('dark'));
  assert.equal(app.root.dataset.bsTheme, 'dark');
});
test('subscribers are notified and can unsubscribe', () => {
  const app = setup(); let calls = 0;
  const unsubscribe = app.window.journalTheme.subscribe(() => calls++);
  app.window.journalTheme.setPreference('dark');
  assert.equal(calls, 1); unsubscribe();
  app.window.journalTheme.setPreference('light'); assert.equal(calls, 1);
});
test('missing theme-color metadata does not prevent theme initialization', () => {
  assert.equal(setup({ meta: false, dark: true }).root.dataset.bsTheme, 'dark');
});

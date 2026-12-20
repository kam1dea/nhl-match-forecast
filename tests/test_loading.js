// Run from the project root: node tests/test_loading.js
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync("static/loading.js", "utf8");

async function setup(path, initialRunning, states) {
  const callbacks = {};
  const text = {textContent: ""};
  const indicator = {hidden: true, querySelector: () => text};
  const document = {
    querySelector: query => query === "#loading-indicator" ? indicator :
      query === "[data-update-running]" && initialRunning ? {} : null,
    addEventListener: (name, callback) => { callbacks[name] = callback; },
  };
  let nextTimer;
  const window = {setTimeout: callback => { nextTimer = callback; }, addEventListener: () => {}};
  let reloads = 0;
  const location = {pathname: path, search: "", href: "http://localhost" + path,
    origin: "http://localhost", reload: () => { reloads++; }};
  const fetch = async () => ({ok:true, json:async () => ({running:states.shift()})});
  vm.runInNewContext(source, {document, window, location, fetch, URL});
  callbacks.DOMContentLoaded();
  await new Promise(setImmediate);
  return {indicator, text, callbacks, reloads: () => reloads,
    next: async () => { nextTimer(); await new Promise(setImmediate); }};
}

(async () => {
  const page = await setup("/history", false, [true, false]);
  assert.equal(page.indicator.hidden, false);
  assert.equal(page.text.textContent, "Обновление данных…");
  await page.next();
  assert.equal(page.indicator.hidden, true);
  assert.equal(page.reloads(), 0);

  const update = await setup("/update", true, [false]);
  assert.equal(update.reloads(), 1);
  console.log("Loading indicator checks passed.");
})().catch(error => { console.error(error); process.exitCode = 1; });

// Run from the project root: node tests/test_time.js
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

class Element {
  constructor(className = "") {
    this.className = className;
    this.children = [];
    this.dataset = {};
  }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = [...children]; }
  querySelectorAll(selector) {
    const result = [];
    const className = selector.slice(1);
    const visit = node => {
      if (node.className === className) result.push(node);
      for (const child of node.children) visit(child);
    };
    for (const child of this.children) visit(child);
    return result;
  }
}

const history = new Element();
const later = new Element("history-card");
later.dataset.matchUtc = "2026-12-20T01:00:00Z";
const earlier = new Element("history-card");
earlier.dataset.matchUtc = "2026-12-19T22:00:00Z";
history.append(later, earlier);
const callbacks = {};
const selector = {
  options: [], value: "",
  append() {},
  addEventListener(name, callback) { callbacks[name] = callback; },
};
const document = {
  addEventListener(name, callback) { callbacks[name] = callback; },
  querySelector(query) {
    if (query === "#display-zone") return selector;
    if (query === "#history-matches") return history;
    return null;
  },
  querySelectorAll() { return []; },
  createElement() { return new Element(); },
};
const localStorage = {getItem: () => "Europe/Moscow", setItem() {}};
vm.runInNewContext(fs.readFileSync("static/time.js", "utf8"), {document, localStorage, Intl, Date});
callbacks.DOMContentLoaded();
assert.equal(history.children.length, 1, "Moscow groups both matches on the same date");
assert.equal(history.children[0].children[1].children[0], earlier, "matches remain chronological");
selector.value = "UTC";
callbacks.change();
assert.equal(history.children.length, 2, "UTC separates matches into two dates");
console.log("Time-zone grouping checks passed.");

const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

const app = readFileSync("dashboard/app.js", "utf8");
const start = Date.parse("2026-12-22T03:00:00Z");
const hour = 3600000;

function open(now, mode, legacy = false) {
  const elements = Object.fromEntries(["status", "app", "refresh"].map((name) => [name, {}]));
  const location = { hash: "#monitor" };
  const window = {
    outlook: {
      start: legacy ? undefined : new Date(start).toISOString(),
      origin: new Date(start - (legacy ? 1 : 2) * hour).toISOString(),
      published: start - 45000,
      data_mode: mode,
      values: Array.from({ length: 24 }, () => [5]),
      model: "SARIMAX", version: 12, fields: { aqi: ["AQI"] },
      alerts: [], agents: [], report: { editor: "template" }, events: [], checks: [],
    },
    scrollTo() {},
    setInterval(callback) { this.refreshClock = callback; },
  };
  class Clock extends Date {
    static now() { return now; }
  }
  runInNewContext(app, {
    window, location, Date: Clock,
    document: { getElementById: (name) => elements[name], querySelector: () => ({}) },
  });
  return {
    status: () => elements.status.innerHTML,
    activity: () => {
      location.hash = "#activity";
      window.onhashchange();
      return elements.app.innerHTML;
    },
    tick: (time) => {
      now = time;
      window.refreshClock();
    },
  };
}

test("a live dashboard changes state as issuance and expiry boundaries pass", () => {
  const view = open(start - 1, "production");
  assert.match(view.status(), /class="dot".*Upcoming forecast/);
  view.tick(start);
  assert.match(view.status(), /Forecast in progress/);
  assert.doesNotMatch(view.status(), /class="dot"/);
  view.tick(start + 24 * hour);
  assert.match(view.status(), /Archived forecast/);
  assert.match(view.activity(), /Archived advisories/);
});

test("both local preview modes are visible and omit the live indicator", () => {
  for (const [mode, label] of [["demo", "synthetic data"], ["provider-preview", "cloud writes paused"]]) {
    const view = open(start - 1, mode);
    assert.ok(view.status().includes(label));
    assert.doesNotMatch(view.status(), /class="dot"/);
  }
});

test("a legacy snapshot retains explicit expiration and validity times", () => {
  const view = open(start + 25 * hour, undefined, true);
  assert.match(view.status(), /Archived forecast.*forecast hours elapsed/);
  assert.match(view.status(), /Valid/);
});

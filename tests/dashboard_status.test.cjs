const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");

const app = readFileSync("dashboard/app.js", "utf8");
const start = Date.parse("2026-12-22T03:00:00Z");
const hour = 3600000;

function open(now, mode, legacy = false) {
  const elements = Object.fromEntries(["status", "app", "refresh", "type", "checks", "history-filter", "history"].map((name) => [name, {}]));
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
  let incoming;
  const update = runInNewContext(app + "\ncheckForUpdate", {
    AbortSignal,
    fetch: async () => ({ok: true, text: async () => "window.outlook=" + JSON.stringify(incoming) + ";"}),
    window, location, Date: Clock,
    document: { getElementById: (name) => elements[name], querySelector: () => ({}) },
  });
  return {
    update: async (changes) => {
      incoming = {...window.outlook, ...changes};
      await update();
    },
    elements,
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

test("an open tab accepts a newer complete snapshot and ignores older or partial data", async () => {
  const view = open(start - 1, "production");
  const before = view.status();
  const fresh = {
    version: 19, origin: new Date(start - hour).toISOString(),
    published: start + 100, start: new Date(start + hour).toISOString(),
    agents: [{}, {}, {}, {}], report: { text: "Briefing",
      start: new Date(start + hour).toISOString(), origin_utc: new Date(start - hour).toISOString() },
    explanation: {parts: Array.from({ length: 24 }, () => [[5, 0, 0]])},
  };
  await view.update({ ...fresh, values: [] });
  assert.equal(view.status(), before);
  await view.update({ ...fresh, explanation: {parts: []} });
  assert.equal(view.status(), before);
  await view.update({ ...fresh, report: { ...fresh.report, start: new Date(start).toISOString() } });
  assert.equal(view.status(), before);
  const event = { kind: "drift", time: fresh.origin, metric: "aqi", drift_type: "data" };
  fresh.events = [
    { ...event, action: "training_requested" },
    { ...event, action: "training_requested" },
    { ...event, action: "cooldown" },
  ];
  const { type, history, "history-filter": filter } = view.elements;
  type.value = "model";
  type.onchange();
  filter.value = "training_requested";
  filter.onchange();
  await view.update(fresh);
  assert.equal(type.value, "model");
  assert.equal(filter.value, "training_requested");
  assert.match(view.elements.app.innerHTML, /3 events .* 1 distinct training request /);
  assert.match(history.innerHTML, /training requested/);
  assert.doesNotMatch(history.innerHTML, /cooldown/);
  filter.value = "all";
  filter.onchange();
  assert.match(history.innerHTML, /cooldown/);
  assert.match(view.status(), /v19/);
  await view.update({ ...fresh, published: start, version: 11 });
  assert.match(view.status(), /v19/);
});

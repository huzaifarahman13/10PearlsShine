const $ = (id) => document.getElementById(id),
  d = window.outlook;
if (!d) {
  $("app").textContent = "Forecast unavailable. Refresh to try again.";
  throw Error("Missing outlook");
}
const fields = Object.keys(d.fields),
  names = Object.values(d.fields).map((x) => x[0]),
  units = [" / 5", "°C", " mm", "%", "%", "", " km/h", "°"];
const fmt = (x, n = 1) => (x == null ? "—" : Number(x).toFixed(n)),
  esc = (x) =>
    String(x ?? "—")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;");
const time = (v, day = true) =>
  new Date(v).toLocaleString("en-GB", {
    timeZone: "Asia/Karachi",
    day: day ? "numeric" : undefined,
    month: day ? "short" : undefined,
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
const times = d.values.map((_, i) => (d.start ? Date.parse(d.start) : Date.parse(d.origin) + 3600000) + 3600000 * i);
const demo = d.data_mode === "demo";
const providerPreview = d.data_mode === "provider-preview";
const forecastState = (now = Date.now()) => {
  if (demo || providerPreview) return "preview";
  if (now >= times.at(-1) + 3600000) return "expired";
  return now >= times[0] ? "underway" : "future";
};
let displayedState;
const paths = [
  "M3 8h12a3 3 0 1 0-3-3M3 12h16a3 3 0 1 1-3 3M3 16h6a3 3 0 1 1-3 3",
  "M9 14V5a3 3 0 0 1 6 0v9a5 5 0 1 1-6 0M12 8v10M18 5h3M18 9h2",
  "M5 14a4 4 0 1 1 1-8 6 6 0 0 1 11 2 3 3 0 0 1 1 6M9 14l-2 5m7-5-3 8m8-8-2 5",
  "",
  "M12 2C9 7 5 10 5 15a7 7 0 1 0 14 0c0-5-4-8-7-13ZM9 15q0 3 3 3",
  "M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2",
  "M2 8h12a3 3 0 1 0-3-3M2 12h17a3 3 0 1 0-3-3M2 16h12a3 3 0 1 1-3 3",
];
const colors = [
  "#228371",
  "#ce6747",
  "#5075c1",
  "",
  "#27899a",
  "#c4811a",
  "#7959b3",
];
const icon = (i) =>
  `<span class="icon" style="background:${colors[i]}16;color:${colors[i]}"><svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="${paths[i]}"/></svg></span>`;
function landscape() {
  const tower = (x, y) =>
    `<g transform="translate(${x} ${y})"><path fill="#625980" d="M-6 175L-3 38L0 0L3 38L6 175Z"/><path fill="#ebcdd0" d="M-6 175L-3 38L0 30V175Z"/><path d="M-5 39h10M-5 48h10M-5 90h10" stroke="#605178" stroke-width="2"/></g>`;
  return `<svg viewBox="0 0 1200 270" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="fade"><stop offset=".15" stop-color="white" stop-opacity="0"/><stop offset=".52" stop-color="white"/></linearGradient><mask id="mist"><rect width="1200" height="270" fill="url(#fade)"/></mask></defs><g mask="url(#mist)">
<circle cx="800" cy="103" r="86" fill="#fff2cf" opacity=".28"/><circle cx="800" cy="103" r="64" fill="#fff2cf" opacity=".4"/><circle cx="800" cy="103" r="48" fill="#fff4d2"/>
<g fill="#fff7e9" opacity=".58"><path d="M409 90q50-8 80-7q40-28 81-3q48-6 93 10Z"/><path d="M887 78q50-12 86-9q66-34 113 0l86 9Z"/><path d="M605 127q83-25 134-7l135 7Z"/></g>
<path fill="#c8acc7" d="M0 160L381 152 440 128 494 139 580 95 626 107 650 100 743 142 791 134 835 155 922 110 972 124 1064 98 1100 105 1200 56V270H0Z"/>
<path fill="#ac98bb" d="M0 202L390 113 440 144 495 147 589 178 640 145 704 161 747 140 860 189 938 151 997 165 1102 125 1146 127 1200 105V270H0Z"/>
<path fill="#847da6" d="M0 255L400 160 506 195 577 159 610 165 649 187 723 192 810 225 940 177 1020 180 1080 160 1145 169 1200 148V270H0Z"/>
<path fill="#716990" d="M0 270V200Q430 131 700 220T1200 174V270Z"/>
<g fill="none" stroke="#695576" stroke-linecap="round" stroke-width="2"><path d="M650 65q7 0 12 6q4-8 13-9M683 47q5 0 9 4q3-6 10-7M704 76q5 0 9 4q3-6 10-7"/></g>
${tower(909, 75)}${tower(1022, 75)}
<path fill="#5e557c" d="M853 213L967 114 1082 213V252H853Z"/>
<path fill="#fff0dd" d="M846 214L967 114 900 214Z"/><path fill="#d5c1cd" d="M967 114L900 214 967 191Z"/><path fill="#eed9d6" d="M967 114V191L1034 214Z"/><path fill="#b3a1bb" d="M967 114L1034 214H1088Z"/>
<path fill="#f9e3ce" d="M903 219H1031V242H903Z"/><path stroke="#716283" stroke-width="7" stroke-dasharray="3 6" d="M904 230H1031"/><path stroke="#625576" stroke-width="2" d="M967 114V96"/>
${tower(854, 48)}${tower(1080, 48)}
<path fill="#524c72" d="M0 270V220Q366 135 655 235Q779 253 848 232L906 245Q985 229 1040 242Q1136 201 1200 212V270Z"/>
${Array.from({ length: 90 }, (_, i) => {
  let x = 515 + i * 8,
    y = 233 + 19 * Math.sin(i / 23) - ((i * 29) % 17);
  return '<path fill="#524c72" d="M' + x + " " + y + 'l-7 27h14Z"/>';
}).join("")}
<path fill="#413e63" d="M420 270Q490 206 720 256T1200 235V270Z"/></g></svg>`;
}
let hour = Math.max(
    0,
    times.findIndex((t) => t + 3600000 > Date.now()),
  ),
  metric = 1,
  audience = "general_public",
  page;
const pages = {
  forecast: "Forecast",
  activity: "Agent activity",
  insights: "Insights",
  monitor: "Monitoring",
};
const val = (i, x) =>
  fmt(x, [3, 4, 7].includes(i) ? 0 : i === 2 ? 2 : 1) + units[i];
const options = () =>
  names
    .map(
      (n, i) =>
        `<option value="${i}" ${metric === i ? "selected" : ""}>${n}</option>`,
    )
    .join("");
const table = (headers, rows) =>
  '<div class="scroll"><table><thead><tr>' +
  headers.map((x) => "<th>" + esc(x) + "</th>").join("") +
  "</tr></thead><tbody>" +
  rows
    .map(
      (r) =>
        "<tr>" + r.map((c) => "<td>" + esc(c) + "</td>").join("") + "</tr>",
    )
    .join("") +
  "</tbody></table></div>";
const stat = (a, b) =>
  '<div class="stat"><span>' + esc(a) + "</span><b>" + esc(b) + "</b></div>";
function render() {
  page = location.hash.slice(1);
  if (!Object.hasOwn(pages, page)) page = "forecast";
  document.querySelector("nav").innerHTML = Object.entries(pages)
    .map(
      ([k, v]) =>
        `<a href="#${k}" class="${k === page ? "active" : ""}">${v}</a>`,
    )
    .join("");
  displayedState = forecastState();
  const labels = {
    expired: "Archived forecast · all forecast hours elapsed",
    underway: "Forecast in progress",
    preview: demo ? "Evaluator demo · synthetic data" : "Provider preview · cloud writes paused",
    future: "Upcoming forecast",
  };
  const className = displayedState === "future" ? "" : "late";
  const dot = displayedState === "future" ? '<i class="dot"></i>' : "";
  $("status").innerHTML = `<div class="row"><span class="${className}">${dot}${labels[displayedState]}</span><span>${d.model} v${d.version}</span></div>
  <p>Input hour ${time(d.origin)} PKT · Forecast generated ${time(d.published)} PKT · Valid ${time(times[0])}–${time(times.at(-1) + 3600000)} PKT</p>`;
  $("app").innerHTML = { forecast, activity, insights, monitor }[page]();
  if ($("metric"))
    $("metric").onchange = (e) => {
      metric = +e.target.value;
      render();
    };
  if ($("hour"))
    $("hour").oninput = (e) => {
      hour = +e.target.value;
      update();
    };
  if (page === "forecast" || page === "insights") update();
  if ($("audience"))
    $("audience").onchange = (e) => {
      audience = e.target.value;
      render();
    };
}
function forecast() {
  const archived = displayedState === "expired";
  return `<section class="hero">${landscape()}<h1>Islamabad</h1><small id="date"></small><div class="temp" id="temp"></div><span class="tag" id="range"></span><a class="tag alert" href="#activity">${archived ? "Archived advisories" : d.alerts.length + (d.alerts.length === 1 ? " alert" : " alerts")} ↗</a></section>
<div class="tiles" id="tiles"></div><div class="columns"><div><section class="panel"><div class="row"><h2>${archived ? "Archived hourly outlook" : "Hourly outlook"}</h2><select id="metric" aria-label="Chart metric">${options()}</select></div><div class="chart" id="chart"></div>${scrub()}<details><summary>All 24 hours</summary>${table(
    ["PKT", ...names],
    d.values.map((r, j) => [time(times[j]), ...r.map((x, i) => val(i, x))]),
  )}</details></section></div>
<section class="panel"><div class="eyebrow">Weather desk · ${time(d.report.start || Date.parse(d.report.origin_utc) + 3600000)}</div><h2>${archived ? "Archived Islamabad briefing" : "Islamabad briefing"}</h2><p>${esc(d.report.text).replace("elevated uv", "elevated UV")}</p><a href="#activity" class="tag">View advisories ↗</a></section></div>`;
}
function scrub() {
  return (
    '<div class="row"><span id="readout" class="readout"></span><small>Choose an hour</small></div><input id="hour" type="range" class="slider" min="0" max="23" aria-label="Forecast hour" value="' +
    hour +
    '">'
  );
}
function update() {
  let v = d.values[hour],
    t = d.values.map((r) => r[1]);
  $("readout").textContent = time(times[hour]) + " · " + val(metric, v[metric]);
  $("hour").value = hour;
  if (page === "insights") {
    explanation();
    return;
  }
  $("date").textContent = time(times[hour]) + " PKT · Forecast";
  $("temp").innerHTML = fmt(v[1]) + "<sup>°C</sup>";
  $("range").textContent =
    "↑ " + fmt(Math.max(...t)) + "°   ↓ " + fmt(Math.min(...t)) + "°  ·  24h";
  const sub = [
    d.air_source === "open_meteo_cams_estimate" ? "CAMS estimate · 1–5" : "OpenWeather 1–5",
    "24h high " + fmt(Math.max(...t)) + "°",
    val(3, v[3]) + " chance",
    "",
    "Relative humidity",
    v[5] >= 3 ? "Elevated UV" : "Below 3",
    val(7, v[7]) +
      " " +
      ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(v[7] / 45) % 8],
  ];
  $("tiles").innerHTML = [1, 0, 2, 4, 5, 6]
    .map(
      (i) =>
        `<button class="tile" aria-pressed="${metric === i}" data-i="${i}"><span class="label">${icon(i)}${["Air quality", "Temperature", "Rain", "", "Humidity", "UV index", "Wind"][i]}</span><strong>${fmt(v[i], i === 4 ? 0 : i === 2 ? 2 : 1)}<em>${units[i]}</em></strong><small>${sub[i]}</small></button>`,
    )
    .join("");
  document.querySelectorAll(".tile").forEach(
    (b) =>
      (b.onclick = () => {
        metric = +b.dataset.i;
        $("metric").value = metric;
        update();
      }),
  );
  chart();
}
function chart() {
  const el = $("chart"),
    w = Math.max(255, el.clientWidth),
    pad = 36,
    span = w - pad - 21,
    vs = d.values.map((r) => r[metric]),
    lo = Math.min(...vs),
    hi = Math.max(...vs),
    x = (i) => pad + (i * span) / 23,
    y = (v) => (hi === lo ? 82 : 145 - ((v - lo) * 125) / (hi - lo));
  let line = vs.map((v, i) => x(i) + "," + y(v)).join(" "),
    s = "";
  for (let i = 0; i < 5; i++) {
    let v = lo + ((hi - lo) * i) / 4;
    if (hi === lo && i) continue;
    s += `<path stroke="#ebe8f3" stroke-dasharray="4 4" d="M${pad} ${y(v)}H${w - 10}"/><text x="0" y="${y(v) + 4}">${fmt(v, hi - lo < 1 ? 2 : 1)}</text>`;
  }
  for (let i of w < 440 ? [0, 8, 16, 23] : [0, 4, 8, 12, 16, 20, 23])
    s += `<text x="${x(i)}" y="174" text-anchor="middle">${time(times[i], false)}</text>`;
  el.innerHTML = `<svg viewBox="0 0 ${w} 190" style="font-size:11px;fill:#76738c" role="img" aria-label="${names[metric]} by hour"><defs><linearGradient id="area" x2="0" y2="1"><stop stop-color="#a48de4" stop-opacity=".45"/><stop offset="1" stop-color="#a48de4" stop-opacity=".04"/></linearGradient></defs>${s}<polygon points="${pad},154 ${line} ${x(23)},154" fill="url(#area)"/><polyline points="${line}" stroke="#8161c3" stroke-width="3" stroke-linejoin="round" fill="none"/><path stroke="#8877b7" stroke-dasharray="4 3" d="M${x(hour)} 5V155"/><circle cx="${x(hour)}" cy="${y(vs[hour])}" r="6" stroke="white" stroke-width="3" fill="#6342a7"/></svg>`;
  el.onclick = (e) => {
    hour = Math.min(
      23,
      Math.max(
        0,
        Math.round(
          ((e.clientX - el.getBoundingClientRect().left - pad) * 23) / span,
        ),
      ),
    );
    update();
  };
}
function activity() {
  let labels = {
    forecast: "Forecast",
    alert: "Alert",
    weather_report: "Weather report",
    drift: "Drift",
  };
  return `<h1>Agent activity</h1><div class="columns"><section class="panel"><div class="row"><h2>${displayedState === "expired" ? "Archived advisories" : "Advisories"}</h2><select id="audience" aria-label="Advice for">${Object.entries(
    {
      general_public: "General public",
      sensitive_groups: "Sensitive groups",
      outdoor_workers: "Outdoor workers",
    },
  )
    .map(
      ([k, v]) =>
        `<option value="${k}" ${audience === k ? "selected" : ""}>${v}</option>`,
    )
    .join("")}</select></div>
${d.alerts.map((a) => `<div class="notice"><h3>${esc(a.title)}</h3><p>${esc(a.advice[audience])}</p>Peak ${val(fields.indexOf(a.metric), a.peak)} at ${time(a.peak_utc)} PKT<details><summary>Affected hours (${a.hours_utc.length})</summary>${a.hours_utc.map((t) => time(t)).join(" · ")}</details></div>`).join("") || "<p>No screening thresholds reached.</p>"}
<small>${displayedState === "expired" ? "These advisories apply to an elapsed forecast window." : "Experimental screening rules for this project."} See <a href="https://www.pmd.gov.pk/">official advisories</a> for current guidance.</small></section>
<section class="panel"><h2>Latest run</h2>${Object.keys(labels)
    .map((k) => {
      let a = d.agents.find((a) => a.agent === k);
      return stat(
        labels[k],
        (a?.action || a?.status || "—") +
          " · " +
          (a?.latency_ms ?? "—") +
          " ms",
      );
    })
    .join(
      "",
    )}<p class="note">192 values · ${d.alerts.length} alerts · ${d.agents.reduce((a, b) => a + b.llm_calls, 0)} LLM calls</p><p>Bulletin editor · ${esc(d.report.editor || "template")}. Forecast figures refresh hourly. The desk reviews the order of facts daily and when alerts change.</p><a href="#monitor">Drift and failures ↗</a></section></div>`;
}
function insights() {
  let m = d.eda[metric],
    r = d.correlations.find((v) => v["Unnamed: 0"] === fields[metric]);
  return `<div class="row"><h1>Forecast insights</h1><select id="metric" aria-label="Explore metric">${options()}</select></div>
<div class="columns"><section class="panel"><div class="eyebrow">${d.model} v${d.version} · Grouped SHAP</div><h2>What shaped this forecast?</h2>${scrub()}<div id="why"></div></section>
<section class="panel"><div class="eyebrow">15 Nov – 12 Dec 2026 · Pilot</div><h2>${names[metric]} history</h2>${stat("Observed hours", m.observed)}${stat("Missing hours", m.missing)}${stat("Mean", val(metric, m.mean))}${stat("24h similarity", fmt(m.lag_24_similarity, 2))}${m.min == null ? "" : stat("Range", val(metric, m.min) + " to " + val(metric, m.max))}${
    r
      ? "<details><summary>Correlations</summary>" +
        fields
          .slice(0, 7)
          .map((k, i) => (i === metric ? "" : stat(names[i], fmt(r[k], 2))))
          .join("") +
        "</details>"
      : "<small>Wind direction uses a circular mean.</small>"
  }</section></div>
${d.validation?.length ? `<section class="panel"><h2>Deployed model · ${d.model} v${d.version}</h2>
<p>${names[metric]} · Validation ending ${time(d.validation_end)} PKT · Direct leads 1–24 h</p>
${table(["RMSE","MAE","R²","Pairs"], d.validation.filter(s => s.metric === fields[metric]).map(s => [fmt(s.rmse,3),fmt(s.mae,3),fmt(s.r2,3),s.n]))}</section>` : ""}
<section class="panel"><h2>${demo ? "Model comparison · Synthetic holdout" : "Model comparison · Pilot week"}</h2><p>${demo ? "Credential-free demo" : "6–12 December 2026"} · ${names[metric]}. Lower RMSE and MAE indicate smaller errors. Higher R² indicates a better fit.</p>${table(
    ["Model", "RMSE", "MAE", "R²", "Pairs"],
    d.scores
      .filter((s) => s.metric === fields[metric])
      .map((s) => [
        s.model.replace("previous_day", "Previous day"),
        fmt(s.rmse, 3),
        fmt(s.mae, 3),
        fmt(s.r2, 3),
        s.n,
      ]),
  )}</section>
<section class="panel"><h2>Explore the training data</h2>${["daily_patterns", "timeseries", "distributions"].map((k, i) => `<details ${i ? "" : "open"}><summary>${["Daily patterns", "Time series", "Distributions"][i]}</summary><a href="${k}.png" target="_blank"><img loading="lazy" alt="${k}" src="${k}.png"></a></details>`).join("")}</section>`;
}
function explanation() {
  let e = d.explanation;
  if (!e) {
    $("why").textContent = "Waiting for a matching forecast and model version.";
    return;
  }
  let [base, a, b] = e.parts[hour][metric],
    max = Math.max(Math.abs(a), Math.abs(b), 0.0001);
  $("why").innerHTML =
    stat("Reference", val(metric, base)) +
    [a, b]
      .map(
        (v, i) =>
          stat(e.labels[i], (v > 0 ? "+" : "") + fmt(v, 3) + units[metric]) +
          `<div class="bar"><i style="width:${(Math.abs(v) / max) * 100}%;background:${v < 0 ? "#36938c" : "#9675d2"}"></i></div>`,
      )
      .join("") +
    stat("Forecast", val(metric, d.values[hour][metric])) +
    `<p class="note">${d.model === "SARIMAX" ? "The reference is the fitted average level. The daily cycle and recent readings adjust it for this hour." : "The reference uses training medians. The two groups show the effects of restoring each set of features."} ${d.guidance === "previous_day2" ? "The second group includes Open-Meteo forecasts issued 48 hours before each target for air quality, rain and wind direction." : d.guidance === "unavailable" ? "Archived guidance was unavailable. This forecast uses local model inputs only." : ""} These contributions explain the model output. ${metric === 7 ? "Angles wrap at 360°." : ""}</p>`;
}
let driftType = "data", historyFilter = "all";
function monitor() {
  const drift = d.events.filter(e => e.kind === "drift"),
    failures = d.events.filter(e => e.kind === "failure"),
    requests = new Set(drift.filter(e => e.action === "training_requested").map(e => e.time)),
    active = d.checks.filter(c => c.status === "drift").length;
  return `<h1>Monitoring</h1><section class="panel"><div class="row"><h2>Latest drift checks</h2><select id="type" aria-label="Drift type"><option value="data">Input data</option><option value="mixed">Live error · all direct leads</option><option value="model">Forecast error · +24 h</option></select></div><div id="checks"></div></section>
<section class="panel"><div class="row"><h2>Drift history · Last five days</h2><select id="history-filter" aria-label="Drift history filter"><option value="all">All events</option><option value="training_requested">Training requested</option><option value="cooldown">Cooldown</option><option value="training_paused">Training paused</option></select></div>
<p class="history-summary">${drift.length} events · ${requests.size} distinct training request${requests.size === 1 ? "" : "s"} · ${active} of ${d.checks.length} checks currently flagged</p>
<div id="history" class="log"></div></section>
<section class="panel"><h2>Failed calls · Last five days</h2>${
    failures.length
      ? '<div class="log">' + table(
          ["Logged (PKT)", "Model", "Agent", "Error", "Fallback"],
          failures.map((e) => [time(e.issued || e.time), e.version ? "v" + e.version : "–",
            e.agent, e.error_type, e.fallback]),
        ) + "</div>"
      : "No failed calls recorded in the recent ledger."
  }</section>`;
}
function showHistory() {
  historyFilter = $("history-filter").value;
  const events = d.events.filter(e => e.kind === "drift" &&
    (historyFilter === "all" || e.action === historyFilter));
  $("history").innerHTML = events.length
    ? table(["Issued (PKT)", "Model", "Type", "Metric", "Score", "Limit", "Action"],
        events.map(e => [time(e.issued || e.time), e.version ? "v" + e.version : "–",
          e.drift_type, names[fields.indexOf(e.metric)],
          fmt(e.score, 3), fmt(e.threshold, 3), e.action.replaceAll("_", " ")]))
    : "<p>No drift events match this filter.</p>";
}
function bindMonitoring() {
  if (!$("type")) return;
  $("type").value = driftType;
  $("type").onchange = checks;
  $("history-filter").value = historyFilter;
  $("history-filter").onchange = showHistory;
  checks();
  showHistory();
}
function checks() {
  const k = $("type").value;
  driftType = k;
  $("checks").innerHTML =
    "<p>" +
    (k === "data"
      ? "Compare the last 72 hours with training data. Each field needs 48 readings. A distance above 0.40 flags a shift."
      : k === "mixed" ? "Latest eligible forecast per observed hour, issued before its target. Compare 24 or more distinct hours with 1.5 times the pooled validation RMSE for the matching versions and leads."
      : "Compare +24h errors with 1.5 times the usual validation RMSE. Each metric needs 24 matched hours in the last 72. Lead is measured from the last completed input hour.") +
    "</p>" +
    table(
      ["Metric", "Hours", "Score", "Limit", "Status"],
      d.checks
        .filter((c) => c.drift_type === k)
        .map((c) => [
          names[fields.indexOf(c.metric)],
          c.n,
          fmt(c.score, 3),
          fmt(c.threshold, 3),
          {
            ok: "Within range",
            drift: "Drift flagged",
            insufficient: "Collecting " + c.n + (k === "data" ? " / 48 readings" : " / 24 pairs"),
          }[c.status],
        ]),
    );
}
function start() {
  render();
  bindMonitoring();
  window.scrollTo(0, 0);
}
$("refresh").onclick = () => location.reload();
window.onhashchange = start;
window.setInterval(() => {
  if (displayedState !== forecastState()) start();
}, 30000);
window.onresize = () => {
  if (page === "forecast") chart();
};
start();

// A Pages tab may stay open across many updates. Preserve the selected view,
// audience and metric. Ignore old CDN responses and incomplete deployments.
let checking = false;
async function checkForUpdate() {
  if (checking || document.hidden || demo || providerPreview || location.protocol === "file:") return;
  checking = true;
  try {
    const response = await fetch("outlook.js?t=" + Date.now(), { cache: "no-store", signal: AbortSignal.timeout(12000) });
    if (!response.ok) return;
    const raw = (await response.text()).trim();
    if (!raw.startsWith("window.outlook=")) return;
    const next = JSON.parse(raw.slice("window.outlook=".length).replace(/;$/, ""));
    const first = Date.parse(next.start);
    if (next.data_mode !== "production" || !(next.published > d.published) ||
        !(Date.parse(next.origin) >= Date.parse(d.origin)) || !Number.isFinite(first) ||
        Object.keys(next.fields).join() !== fields.join() ||
        next.values.length !== 24 || !next.values.every(row =>
          row.length === fields.length && row.every(Number.isFinite)) ||
        !next.report?.text || Date.parse(next.report.start) !== first ||
        Date.parse(next.report.origin_utc) !== Date.parse(next.origin) ||
        next.agents.length !== 4 || !Array.isArray(next.checks) || !Array.isArray(next.events) ||
        next.explanation?.parts?.length !== 24 || !next.explanation.parts.every(row =>
          row.length === fields.length && row.every(parts =>
            parts.length === 3 && parts.every(Number.isFinite)))) return;
    Object.assign(d, next);
    times.forEach((_, i) => { times[i] = first + i * 3600000; });
    hour = Math.max(0, times.findIndex(t => t + 3600000 > Date.now()));
    render();
    bindMonitoring();
  } catch {
    // Keep the last verified snapshot with its actual age during a network outage.
  } finally {
    checking = false;
  }
}
if (location.protocol === "https:") {
  window.setInterval(checkForUpdate, 120000);
  document.addEventListener("visibilitychange", checkForUpdate);
}

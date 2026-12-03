// Shared by every page: layout, API calls and how results are shown.

const CSRF_TOKEN = document.querySelector('meta[name="csrf-token"]').content;

async function postJSON(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": CSRF_TOKEN },
    body: JSON.stringify(body),
  });
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error(response.status === 400
      ? "Your session expired. Refresh the page (Cmd+R / Ctrl+R) and try again."
      : `The server answered with HTTP ${response.status}.`);
  }
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  Object.entries(attrs).forEach(([k, v]) => node.setAttribute(k, v));
  children.forEach((c) => node.append(c));
  return node;
}

function showError(container, message) {
  container.replaceChildren(el("div", { class: "notice error", role: "alert" }, message));
}

const fmt = (s) => (s < 1 ? `${(s * 1000).toFixed(0)} ms` : `${s.toFixed(2)} s`);

// ---------- busy state on the run button ----------

function setBusy(form, busy, text = "Testing…") {
  const button = form.querySelector(".runButton");
  if (!button) return;
  if (busy) {
    button.dataset.label = button.querySelector("span").textContent;
    button.disabled = true;
    button.querySelector(".icon")?.classList.add("hidden");
    button.querySelector("span").textContent = text;
    button.prepend(el("i", { class: "spinner" }));
  } else {
    button.disabled = false;
    button.querySelector(".spinner")?.remove();
    button.querySelector("span").textContent = button.dataset.label;
  }
}

// ---------- results ----------

function metric(value, label, explain) {
  return el("div", { class: "metric" },
    el("div", { class: "value" }, value),
    el("div", { class: "label" }, label),
    el("div", { class: "explain" }, explain));
}

function histogram(report) {
  const times = report.requests.filter((r) => r.status !== null).map((r) => r.seconds);
  if (times.length < 2) return null;
  const min = Math.min(...times), max = Math.max(...times);
  const bins = Math.min(30, Math.max(8, Math.round(Math.sqrt(times.length) * 2)));
  const width = (max - min) / bins || 1;
  const counts = new Array(bins).fill(0);
  times.forEach((t) => { counts[Math.min(bins - 1, Math.floor((t - min) / width))]++; });
  const peak = Math.max(...counts);

  const bars = el("div", { class: "bars" });
  counts.forEach((n, i) => {
    const from = min + i * width;
    const bar = el("div", {
      class: `bar${from + width > report.latency.p95 ? " slow" : ""}`,
      style: `height:${(n / peak) * 100}%`,
      title: `${n} request(s) took ${fmt(from)}–${fmt(from + width)}`,
    });
    bars.append(bar);
  });
  return el("div", { class: "chart" },
    el("div", { class: "chartTitle" }, "How long requests took"),
    bars,
    el("div", { class: "barAxis" }, el("span", {}, fmt(min)), el("span", {}, fmt(max))),
    el("div", { class: "legend" },
      el("span", {}, el("i", { style: "background:#a5b4fc" }), "most requests"),
      el("span", {}, el("i", { style: "background:#fbbf24" }), "slowest 5%")));
}

function dataTable(container, headings, rows) {
  const table = el("table");
  container.append(table);
  new simpleDatatables.DataTable(table, { data: { headings, data: rows }, perPage: 10 });
}

function renderReport(report, { allRequests = false } = {}) {
  const v = report.verdict;
  const lat = report.latency;
  const failed = report.total_requests - report.success_count;
  const card = el("section", { class: "card reportCard" });

  card.append(el("div", { class: `verdict ${v.level}` },
    el("span", { class: "badge" }, v.label),
    el("div", {}, el("p", {}, v.headline), el("p", { class: "url" }, report.url))));

  card.append(el("div", { class: "metrics" },
    metric(fmt(lat.p50), "Typical response", "Half of all requests were faster than this (median)"),
    metric(fmt(lat.p95), "95% within", "Only 1 in 20 requests was slower than this"),
    metric(fmt(lat.p99), "Slowest 1%", "The worst-case wait most visitors could hit"),
    metric(`${report.success_percentage.toFixed(0)}%`, "Success rate",
      failed ? `${failed} of ${report.total_requests} requests failed` : "Every request got a valid answer"),
    metric(`${report.throughput_rps.toFixed(1)}/s`, "Requests per second",
      `${report.total_requests} requests, ${report.concurrency} at a time, in ${report.duration_seconds.toFixed(1)} s`)));

  const chart = histogram(report);
  if (chart) card.append(chart);

  const more = el("details", { class: "more" }, el("summary", {}, "Technical details"));
  const codes = Object.entries(report.status_counts).map(([c, n]) => `${c} × ${n}`).join(", ");
  more.append(
    el("p", {}, el("b", {}, "Responses: "), codes),
    el("p", {}, el("b", {}, "Fastest / average / slowest: "),
      `${fmt(lat.min)} / ${fmt(lat.mean)} / ${fmt(lat.max)} · p90 ${fmt(lat.p90)}`),
    el("p", { class: "summaryText" }, report.summary_message));
  const rows = (allRequests ? report.requests : report.slow_requests).map((r) => [
    String(r.number), String(r.user + 1), String(r.status ?? r.error), (r.seconds * 1000).toFixed(0),
  ]);
  if (rows.length) {
    more.append(el("h3", {}, allRequests ? "Every request" : "Requests slower than average"));
    card.append(more);
    dataTable(more, ["Request", "Visitor", "Status", "Time (ms)"], rows);
  } else {
    card.append(more);
  }
  return card;
}

// ---------- progress ticks in the menu ----------

const DONE_KEYS = ["loadTest", "multiLoadTest", "multiScenarioTest", "healthCheck"];

function markDone(key) {
  document.querySelector(`.navDone.${key}`)?.classList.add("active");
  localStorage.setItem(`dot:${key}`, "done");
}

// ---------- presets ----------

function setupPresets() {
  document.querySelectorAll(".presets").forEach((group) => {
    const inputs = group.dataset.targets.split(",").map((id) => document.getElementById(id));
    const buttons = group.querySelectorAll(".preset");
    buttons.forEach((button) => button.addEventListener("click", () => {
      button.dataset.values.split(",").forEach((v, i) => { inputs[i].value = v; });
      buttons.forEach((b) => b.classList.toggle("selected", b === button));
    }));
    inputs.forEach((input) => input.addEventListener("input", () => {
      buttons.forEach((b) => b.classList.toggle("selected",
        b.dataset.values === inputs.map((x) => x.value).join(",")));
    }));
    buttons[0]?.click();
  });
}

document.addEventListener("DOMContentLoaded", () => {
  DONE_KEYS.forEach((key) => { if (localStorage.getItem(`dot:${key}`)) markDone(key); });
  document.getElementById("menuToggle").addEventListener("click", () => {
    document.body.classList.toggle("menuOpen");
  });
  setupPresets();
});

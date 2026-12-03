const urls = [];
const urlList = document.getElementById("urlList");
const newUrl = document.getElementById("newUrl");
const emptyList = document.getElementById("emptyList");

function drawUrlList() {
  urlList.replaceChildren(...urls.map((url, i) => {
    const remove = el("button", { type: "button", "aria-label": `Remove ${url}`, title: "Remove" }, "✕");
    remove.addEventListener("click", () => { urls.splice(i, 1); drawUrlList(); });
    return el("li", { class: "urlChip" }, el("span", {}, url), remove);
  }));
  emptyList.hidden = urls.length > 0;
}

function addUrl() {
  const value = newUrl.value.trim();
  if (value && !urls.includes(value)) urls.push(value);
  newUrl.value = "";
  newUrl.focus();
  drawUrlList();
}

document.getElementById("addUrlButton").addEventListener("click", addUrl);
newUrl.addEventListener("keydown", (e) => {
  if (e.key === "Enter") { e.preventDefault(); addUrl(); }
});

function comparison(reports) {
  const fastest = Math.min(...reports.map((r) => r.latency.p95));
  const body = reports.map((r) => el("tr", {},
    el("td", {}, el("span", { class: `pill ${r.verdict.level}` }, r.verdict.label)),
    el("td", { class: "urlCell" }, r.url),
    el("td", { class: "num" }, fmt(r.latency.p50)),
    el("td", { class: "num" }, fmt(r.latency.p95),
      reports.length > 1 && r.latency.p95 === fastest ? " ★" : ""),
    el("td", { class: "num" }, `${r.success_percentage.toFixed(0)}%`),
    el("td", { class: "num" }, `${r.throughput_rps.toFixed(1)}/s`)));
  return el("section", { class: "card" },
    el("h2", {}, "Side by side"),
    el("div", { class: "tableWrap" }, el("table", { class: "plain" },
      el("thead", {}, el("tr", {}, ...["Result", "Page", "Typical", "95% within", "Success", "Requests/s"]
        .map((h) => el("th", {}, h)))),
      el("tbody", {}, ...body))),
    el("p", { class: "hint" }, "★ fastest page. Details for each page follow below."));
}

document.getElementById("multiLoadTestForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target;
  const results = document.getElementById("tablesContainer");
  if (newUrl.value.trim()) addUrl();  // typed but not added yet
  if (!urls.length) { showError(results, "Add at least one page to compare."); return; }
  setBusy(form, true, `Testing ${urls.length} page(s)…`);
  try {
    const reports = await postJSON("/multi-load-test", {
      urls,
      num_requests: form.num_requests.value,
      concurrency: form.concurrency.value,
    });
    results.replaceChildren(comparison(reports), ...reports.map((r) => renderReport(r)));
    results.scrollIntoView({ behavior: "smooth", block: "start" });
    markDone("multiLoadTest");
  } catch (err) {
    showError(results, err.message);
  } finally {
    setBusy(form, false);
  }
});

drawUrlList();

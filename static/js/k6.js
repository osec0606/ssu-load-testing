const container = document.getElementById("stages_container");
const countField = document.getElementById("stages_count");
const DEFAULT_STAGES = [["30s", 10], ["1m", 10], ["30s", 0]];

function renumber() {
  [...container.children].forEach((row, i) => {
    const n = i + 1;
    row.querySelector(".stageNo").textContent = `Stage ${n}`;
    const [duration, target] = row.querySelectorAll("input");
    duration.name = duration.id = `duration${n}`;
    target.name = target.id = `target${n}`;
    row.querySelectorAll("label")[0].htmlFor = duration.id;
    row.querySelectorAll("label")[1].htmlFor = target.id;
  });
  countField.value = container.children.length;
  document.getElementById("addStageButton").disabled = container.children.length >= K6_LIMITS.stages;
}

function addStage(duration = "30s", target = 10) {
  const remove = el("button", { type: "button", class: "btn secondary", title: "Remove stage" }, "✕");
  const row = el("div", { class: "stageRow" },
    el("span", { class: "stageNo" }),
    el("div", {}, el("label", {}, "Duration"),
      el("input", { type: "text", required: "", pattern: "\\d+(ms|s|m|h)", value: duration, placeholder: "30s" })),
    el("div", {}, el("label", {}, "Visitors"),
      el("input", { type: "number", required: "", min: "0", max: String(K6_LIMITS.vus), value: String(target) })),
    remove);
  remove.addEventListener("click", () => {
    if (container.children.length > 1) { row.remove(); renumber(); }
  });
  container.append(row);
  renumber();
}

document.getElementById("addStageButton").addEventListener("click", () => addStage());
document.getElementById("requestsForm").addEventListener("submit", (e) => setBusy(e.target, true, "Starting on k6 Cloud…"));
DEFAULT_STAGES.forEach(([d, t]) => addStage(d, t));

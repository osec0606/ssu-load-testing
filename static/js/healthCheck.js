const button = document.getElementById("checkButton");
const list = document.getElementById("healthStatus");

button.addEventListener("click", async () => {
  button.disabled = true;
  list.querySelectorAll(".pill").forEach((p) => { p.className = "pill neutral"; p.textContent = "Checking…"; });
  try {
    const response = await fetch("/health_check", { headers: { Accept: "application/json" } });
    const data = await response.json();
    list.replaceChildren(...Object.entries(data).map(([server, status]) =>
      el("li", { class: "server" }, el("span", {}, server),
        el("span", { class: `pill ${status === "Healthy" ? "good" : "bad"}` }, status))));
    markDone("healthCheck");
  } catch (err) {
    list.replaceChildren(el("li", { class: "notice error" }, `Could not run the check: ${err.message}`));
  } finally {
    button.disabled = false;
  }
});

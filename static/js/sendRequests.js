document.getElementById("multiScenarioTest").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target;
  const results = document.getElementById("tablesContainer");
  setBusy(form, true, `Simulating ${form.num_users.value} visitors…`);
  try {
    const report = await postJSON("/send_requests", {
      url: form.url.value,
      num_users: form.num_users.value,
      num_requests_per_user: form.num_requests_per_user.value,
    });
    results.replaceChildren(renderReport(report, { allRequests: true }));
    results.scrollIntoView({ behavior: "smooth", block: "start" });
    markDone("multiScenarioTest");
  } catch (err) {
    showError(results, err.message);
  } finally {
    setBusy(form, false);
  }
});

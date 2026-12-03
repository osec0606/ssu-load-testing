document.getElementById("loadTestForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target;
  const results = document.getElementById("results");
  setBusy(form, true, `Sending ${form.num_requests.value} requests…`);
  try {
    const report = await postJSON("/load-test", {
      url: form.url.value,
      num_requests: form.num_requests.value,
      concurrency: form.concurrency.value,
    });
    results.replaceChildren(renderReport(report));
    results.scrollIntoView({ behavior: "smooth", block: "start" });
    markDone("loadTest");
  } catch (err) {
    showError(results, err.message);
  } finally {
    setBusy(form, false);
  }
});

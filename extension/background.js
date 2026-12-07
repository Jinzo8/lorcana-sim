// Talks to the local advice server (python -m advisor.server). Content scripts can't reach
// localhost directly because of the page's CORS / private-network rules, so they ask us.
const SERVER = "http://127.0.0.1:8765";

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  if (!msg || !msg.lorcanaAdvisor) return;
  const req = msg.lorcanaAdvisor;
  const opts = req.body !== undefined
    ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(req.body) }
    : {};
  fetch(SERVER + req.path, opts)
    .then(async (r) => reply({ ok: r.ok, data: await r.json() }))
    .catch((e) => reply({ ok: false, error: "Advice server not reachable (" + e.message + "). Start it with: python -m advisor.server" }));
  return true; // async reply
});

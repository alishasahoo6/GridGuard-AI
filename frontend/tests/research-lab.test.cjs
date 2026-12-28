const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const ts = require("typescript");

const source = fs.readFileSync(require.resolve("../src/lib/research.ts"), "utf8");
const {outputText} = ts.transpileModule(source, {compilerOptions: {
  module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022,
}});
function client(fetch, origin = "http://127.0.0.1:3000") {
  const api = {};
  new Function("exports", "window", "fetch", outputText)(api, {location:{origin}}, fetch);
  return api;
}
const lookup = {endpoint:"predictions", track:"confirmation_365", scenario:"clean", id:"001Ab"};
const signal = new AbortController().signal;

test("an invalid origin, missing key or invalid ID prevents a lookup before network access", async t => {
  const fetch = t.mock.fn();
  await assert.rejects(client(fetch, "https://example.org").readResearch(lookup, "test", signal), /Local access/);
  await assert.rejects(client(fetch).readResearch(lookup, "", signal), /Local access/);
  await assert.rejects(client(fetch).readResearch({...lookup, id:"a/b"}, "test", signal), /exact saved/);
  assert.equal(fetch.mock.callCount(), 0);
});

test("lookup preserves case and zeros, omits credentials and rejects an unmatched result", async t => {
  const fetch = t.mock.fn(async () => Response.json({
    schema_version:"7.9.v1", protocol_id:"test", research_only:true, deployment_ready:false,
    automatic_enforcement:false, label_type:"retrospective_proxy", panel:{track:lookup.track},
    scenario:lookup.scenario, consumer_id:"001ab", items:[],
  }));
  await assert.rejects(client(fetch).readResearch(lookup, "test", signal, "test"), /does not match/);
  assert.equal(fetch.mock.callCount(), 1);
  const [url, options] = fetch.mock.calls[0].arguments;
  assert.equal(url.href, "http://127.0.0.1:8000/api/v1/research/predictions/001Ab?track=confirmation_365&scenario=clean");
  assert.equal(options.headers.Authorization, "Bearer test");
  assert.equal(options.cache, "no-store");
  assert.equal(options.redirect, "error");
  assert.equal(options.credentials, "omit");
  assert.equal(options.referrerPolicy, "no-referrer");
});

test("undefined rates stay distinct from measured zeros and unsupported history lengths", () => {
  const {metric, switchHistory} = client();
  assert.equal(metric(null, "precision"), "Unavailable");
  assert.equal(metric(0, "precision"), "0.00%");
  const panels = ["development_365","development_1035","external_365","confirmation_1035"].map(track => ({track}));
  assert.equal(switchHistory(panels, panels[0], 1035), panels[1]);
  assert.equal(switchHistory(panels, panels[2], 1035), panels[3]);
});

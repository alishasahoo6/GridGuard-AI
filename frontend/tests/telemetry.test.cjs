const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const ts = require("typescript");

function client(fetch, origin = "http://127.0.0.1:3000") {
  function load(file) {
    const source = fs.readFileSync(require.resolve("../src/lib/" + file + ".ts"), "utf8");
    const { outputText } = ts.transpileModule(source, { compilerOptions: {
      module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022,
    } });
    const api = {};
    new Function("exports", "window", "fetch", "require", outputText)(
      api, { location: { origin } }, fetch, () => load("research"),
    );
    return api;
  }
  return load("telemetryApi");
}

const meter = {
  source: "simulated_stream_meter", origin: "virtual_fleet", is_simulated: true,
  device_id: "meter", session_id: "first", interval_ms: 1000,
};

test("telemetry refuses nonlocal pages, missing keys and unsafe responses", async t => {
  const fetch = t.mock.fn(async () => Response.json({ ...meter, next_after: 2 ** 53 }));
  const { telemetryApi } = client(fetch);
  await assert.rejects(client(fetch, "https://example.org").telemetryApi.getFleet("test"), { status: 403 });
  await assert.rejects(telemetryApi.getFleet(""), { status: 401 });
  assert.equal(fetch.mock.callCount(), 0);
  await assert.rejects(telemetryApi.getMeasurements("test", "a/b"), /identifier/);
  const [url, init] = fetch.mock.calls[0].arguments;
  assert.equal(url, "http://127.0.0.1:8000/api/v1/telemetry/simulated/devices/a%2Fb/measurements?after=0&limit=25");
  assert.equal(init.cache, "no-store");
  assert.equal(init.redirect, "error");
  assert.equal(init.credentials, "omit");
  assert.equal(init.referrerPolicy, "no-referrer");
  assert.equal(init.headers.Authorization, "Bearer test");
  const foreign = client(async () => Response.json({ ...meter, is_simulated: false }));
  await assert.rejects(foreign.telemetryApi.getFleet("test"), /simulated AC/);
});

test("latest measurements follow sparse journal IDs without falling back to the oldest page", async () => {
  const { telemetryApi } = client();
  const rows = Array.from({ length: 235 }, (_, i) => ({ source_id: i * 8 + 1, kind: "reading" }));
  rows.push({ source_id: 1900, kind: "gap", missing: 4 });
  rows.push({ source_id: 1910, kind: "reading", values: { voltage: 0, current: null } });
  telemetryApi.getMeasurements = async (_, device, after, limit) => {
    const items = rows.filter(r => r.source_id > after).slice(0, limit);
    return { ...meter, device_id: device, progress: { cursor: 4000 }, items,
      next_after: items.at(-1)?.source_id ?? after };
  };
  const page = await telemetryApi.getLatestMeasurements("test", meter.device_id);
  assert.deepEqual(page.items, rows.slice(-100));
  assert.equal(page.next_after, 1910);
});

test("diagnostics page through skipped IDs and reject a stalled cursor or changed session", async () => {
  const { readPages } = client();
  const items = Array.from({ length: 100 }, (_, i) => ({ id: i * 4 + 1 }));
  const full = { ...meter, items, next_after: 397 };
  const all = await readPages(meter, async after => {
    if (!after) return full;
    assert.equal(after, 397);
    return { ...meter, items: [{ id: 409 }], next_after: 409 };
  });
  assert.equal(all.length, 101);
  assert.equal(all.at(-1).id, 409);
  await assert.rejects(readPages(meter, async () => full), /did not advance/);
  await assert.rejects(readPages(meter, async after => after
    ? { ...full, session_id: "restarted" } : full), /session changed/);
});

test("empty fleet and rejected private requests remain distinct", async () => {
  const empty = client(async () => Response.json({ ...meter, devices: [] }));
  const result = await empty.readSnapshot("test");
  assert.equal(result.device, undefined);
  assert.deepEqual(result.measurements, []);
  for (const status of [401, 403, 503]) {
    const failed = client(async () => new Response(null, { status }));
    await assert.rejects(failed.readSnapshot("test"), { status });
  }
});

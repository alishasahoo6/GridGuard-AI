const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const ts = require("typescript");
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
function loadComponent(name) {
  const source = fs.readFileSync(require.resolve("../src/" + name + ".tsx"), "utf8");
  const { outputText } = ts.transpileModule(source, { compilerOptions: {
    jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022
  }});
  const components = {};
  const localRequire = id => id.startsWith("@/") ? loadComponent(id.slice(2)) : require(id);
  new Function("exports", "require", outputText)(components, localRequire);
  return components;
}
const components = loadComponent("components/ResearchEvidence");
test("case card preserves measured zero, missing score, status and draft disclosure", t => {
  // Seed the first evidence request only. The actual dashboard and review form render together.
  const row = {
    track:"example", meter:"meter", date:"2026-01-01", status:"unconfirmed", score:null,
    measurements:{complete_energy_kwh:0}, verification:["Check logs"]
  };
  const useState = React.useState;
  t.mock.method(React, "useState", () => useState({path:"ceew", data:[row]}), {times:1});
  const html = renderToStaticMarkup(React.createElement(components.CeewEvidence));
  for (const pattern of [/unconfirmed/, /Score: Unavailable/, /0\.00 kWh/, /Persisted locally in SQLite/,
    /Demonstration/, /Save Review Revision/, /Supporting Evidence/, /Check logs/]) assert.match(html,pattern);
});
test("Indian view identifies cohort while asynchronous evidence is pending", () => {
  const html = renderToStaticMarkup(React.createElement(components.CeewEvidence));
  assert.match(html,/Loading Indian CEEW investigation workspace/);
  assert.doesNotMatch(html,/proxy flag/);
});

test("review form defaults to demonstration with saving disabled until history loads", () => {
  const html = renderToStaticMarkup(React.createElement(components.ReviewForm,
    {cohort:"ceew",subject:"example-track:example-meter:example-date"}));
  assert.match(html, /value="demonstration" selected/);
  assert.match(html, /<fieldset disabled/);
  assert.doesNotMatch(html, /I independently verified/);
  for (const value of ["pending","inspection required","benign explanation verified",
    "confirmed electrical issue","confirmed theft","inconclusive"]) assert.ok(html.includes(value));
});

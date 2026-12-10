const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const ts = require("typescript");
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const source = fs.readFileSync(require.resolve("../src/components/ResearchEvidence.tsx"), "utf8");
const { outputText } = ts.transpileModule(source, { compilerOptions: {
  jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022
}});
const components = {};
new Function("exports", "require", outputText)(components, require);
test("case card preserves measured zero, missing score, status and draft disclosure", () => {
  const html = renderToStaticMarkup(React.createElement(components.RecordPanel, {row:{
    status:"unconfirmed", score:null, measurements:{zero_energy_slots:0}, verification:["Check logs"]
  }}));
  for (const pattern of [/unconfirmed/, /Unavailable/, /zero energy slots · 0/, /Saved locally/, /Demonstration/, /Save review revision/, /Supporting inspection evidence/, /Check logs/]) assert.match(html,pattern);
});
test("Indian view identifies cohort while asynchronous evidence is pending", () => {
  const html = renderToStaticMarkup(React.createElement(components.CeewEvidence));
  assert.match(html,/Indian CEEW telemetry/);
  assert.match(html,/Loading evidence/);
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

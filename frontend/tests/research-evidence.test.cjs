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
  for (const pattern of [/unconfirmed/, /Unavailable/, /zero energy slots · 0/, /Draft entries stay in this view/, /Check logs/]) assert.match(html,pattern);
});
test("Indian view identifies cohort while asynchronous evidence is pending", () => {
  const html = renderToStaticMarkup(React.createElement(components.CeewEvidence));
  assert.match(html,/Indian CEEW telemetry/);
  assert.match(html,/Loading evidence/);
  assert.doesNotMatch(html,/proxy flag/);
});

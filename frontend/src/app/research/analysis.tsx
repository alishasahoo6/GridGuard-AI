import {useState} from "react";
import {
  colors, modelName, number, percent, scenarioNames, type Budget, type Gap, type Model, type Slices,
} from "@/lib/research";
import {Bars, GapChart, Series} from "./charts";
import {Card, ModelComparison, Name, Resource, Toggle, type Selection} from "./shared";

function Capacity({items}: {items: Budget[]}) {
  const sizes = [...new Set(items.map(row => row.inspections))].sort((a,b) => a-b);
  const [size, setSize] = useState(sizes.includes(100) ? 100 : sizes[0]);
  const [field, setField] = useState<"precision" | "recall">("precision");
  const points = sizes.map(k => {
    const value = (m: Model) => items.find(r => r.inspections === k && r.model === m)?.[field];
    return {label:number(k), rocket:value("rocket"), clean:value("clean"), robust:value("robust")};
  });
  const selected = items.filter(row => row.inspections === size);
  return <>
    <Card title="Inspection budget" subtitle="Choose a saved ranking depth. This analysis uses known proxies and creates no inspection list."
      action={<Toggle label="Inspection capacity" options={sizes.map(k => ({id:String(k), name:number(k)}))}
        value={String(size)} change={s => setSize(Number(s))}/>}>
      <ModelComparison label="Inspection yield" headings={["Inspections", "Proxy positives", "Proxy negatives", "Precision", "Recall", "Lift"]}
        rows={selected.map(row => ({model:row.model, values:[
          number(row.inspections), number(row.positives_found), number(row.other_flags),
          percent(row.precision), percent(row.recall), number(row.lift,2) + "×",
        ]}))}/>
    </Card>
    <div className="lab-grid">
      <Card title="Proxy positives found" subtitle={`Within the first ${number(size)} ranked consumers`}>
        <div aria-live="polite" className="lab-yield">{selected.map(row =>
          <div key={row.model}>
            <div><Name model={row.model}/><strong>{number(row.positives_found)} <span>/ {number(size)}</span></strong></div>
            <div className="lab-track"><i style={{width:percent(row.precision,3),background:colors[row.model]}}/></div>
          </div>)}
        </div>
        <p className="lab-note">The unfilled portion represents proxy negatives. Lift compares precision with the panel’s positive rate.</p>
      </Card>
      <Card title="Budget trade-offs" subtitle="Saved inspection capacities" action={
        <Toggle label="Budget metric" value={field} change={setField}
          options={[{id:"precision",name:"Precision"}, {id:"recall",name:"Recall"}]}/>}>
        <Series rows={points} label={field + " by inspection capacity"} format={v => percent(v,2)}/>
      </Card>
    </div>
  </>;
}

export function Budgets({panel, scenario}: Selection) {
  return <Resource query={{endpoint:"budgets",track:panel.track,scenario}}>
    {data => <Capacity items={data.items}/>}
  </Resource>;
}

function GapDetail({items}: {items: Gap[]}) {
  const scenarios = [...new Set(items.map(r => r.scenario))];
  const [chosen, choose] = useState(scenarios.includes("recent90") ? "recent90" : scenarios[0]);
  const rows = items.filter(r => r.scenario === chosen);
  const support = rows[0];
  return <Card title="Stress comparison" subtitle="Changes are measured against the same model on intact histories."
    action={<select aria-label="Deletion window" value={chosen} onChange={e => choose(e.target.value as Gap["scenario"])}>
      {scenarios.map(s => <option key={s} value={s}>{scenarioNames[s]}</option>)}
    </select>}>
    <ModelComparison label="Gap effects" headings={["AP","AP change","P@500","False +","FP change","False −","Flagged","FP at 35% recall"]}
      rows={rows.map(r => ({model:r.model, values:[
        number(r.ap,4), number(r.ap_change,4), percent(r.p500), number(r.fp),
        (r.fp_change > 0 ? "+" : "") + number(r.fp_change), number(r.fn), number(r.alerts), number(r.fp35),
      ]}))}/>
    <div className="lab-split">
      <div>Mean readings removed <strong>{number(support.mean_removed,1)}</strong></div>
      <div>Mean readings remaining <strong>{number(support.mean_observed,1)}</strong></div>
      <div>Consumers unchanged <strong>{number(support.unchanged)}</strong></div>
    </div>
    <p className="lab-note">These are simulated deletions. Earlier gaps affect the first 670 days of long histories and are excluded from the recent-gap charts.</p>
  </Card>;
}

export function Robustness({panel}: Selection) {
  return <Resource query={{endpoint:"robustness",track:panel.track}}>{data => <>
    <div className="lab-grid">
      <GapChart items={data.items} fixed/>
      <GapChart items={data.items} initial="fp" fixed/>
    </div>
    <GapDetail items={data.items}/>
  </>}</Resource>;
}

const groups: Record<string,string> = {
  high_load:"High load · training P90 or above", other_load:"Below training P90",
  long_gap:"Missing run ≥ 30 days", short_gap:"Missing run < 30 days",
  low_coverage:"Coverage < 75%", high_coverage:"Coverage ≥ 75%",
  long_zero:"Zero run ≥ 30 days", short_zero:"Zero run < 30 days",
  observed_zero_only:"All observed values zero",
};
function SliceDetail({items}: {items: Slices[]}) {
  const choices = [...new Set(items.map(r => r.subgroup))];
  const [slice, choose] = useState(choices[0]);
  const rows = items.filter(r => r.subgroup === slice);
  const support = rows[0];
  return <>
    <Card title="Subgroup errors" subtitle="Overlapping groups use the original terminal year. Counts refer to proxy labels."
      action={<select aria-label="Subgroup" value={slice} onChange={e => choose(e.target.value)}>
        {choices.map(id => <option key={id} value={id}>{groups[id] ?? id}</option>)}
      </select>}>
      <div className="lab-split" aria-live="polite">
        <div>Consumers <strong>{number(support.n)}</strong></div>
        <div>Proxy positives <strong>{number(support.positives)}</strong></div>
        <div>Proxy negatives <strong>{number(support.negatives)}</strong></div>
      </div>
      <ModelComparison label="Subgroup performance" headings={["False +","False −","True +","True −","FP rate","Recall","Precision","F1"]}
        rows={rows.map(r => ({model:r.model, values:[
          number(r.false_positives), number(r.false_negatives), number(r.true_positives), number(r.true_negatives),
          percent(r.false_positive_rate), percent(r.recall), percent(r.precision), number(r.f1,4),
        ]}))}/>
    </Card>
    <div className="lab-grid">
      {(["false_positives","false_negatives"] as const).map(field => {
        const label = field === "false_positives" ? "False positives" : "False negatives";
        return <Card key={field} title={label} subtitle={groups[slice] ?? slice}>
          <Bars rows={rows.map(r => ({label:modelName[r.model], value:r[field], fill:colors[r.model]}))}
            label={label} format={n => number(n)}/>
        </Card>;
      })}
    </div>
  </>;
}

export function Subgroups({panel,scenario}: Selection) {
  return <Resource query={{endpoint:"subgroups",track:panel.track,scenario}}>
    {data => <SliceDetail items={data.items}/>}
  </Resource>;
}

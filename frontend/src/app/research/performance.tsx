import {useState} from "react";
import {ChevronDown, Fingerprint, Info} from "lucide-react";
import {
  colors, metric, metricNames, modelName, models, number, percent, scenarioNames,
  type Matched, type Metric, type Model, type Performance, type Policies, type Scores,
} from "@/lib/research";
import {Card, Digest, ModelComparison, Name, Resource, Table, Toggle, type Selection} from "./shared";
import {Bars, GapChart} from "./charts";

const metrics = Object.keys(metricNames) as Metric[];
const archived: Record<string, string> = {
  full_unweighted: "HGB · unweighted", full_weighted: "HGB · weighted",
  hist_gradient_boosting: "Gradient boosting", isolation_forest: "Isolation Forest",
  legacy_iforest: "Legacy forest", logistic_regression: "Logistic regression",
  random_forest: "Random forest", statistical: "Statistical",
};
const tests: Record<string, string> = {
  phase71: "Phase 7.1", phase6: "Phase 6", legacy: "Legacy", external: "External",
};
const metricHeadings = [...Object.values(metricNames), "P@100", "P@500"];

function metricValues(row: Performance) {
  return [...metrics.map(key => metric(row[key],key)), percent(row.p100), percent(row.p500)];
}

function ModelTable({data}: {data: Scores}) {
  const [mode, change] = useState<"metrics" | "counts" | "intervals">("metrics");
  const counts = mode === "counts";
  const intervals = mode === "intervals";
  const headings = counts ? ["Flagged", "True +", "False +", "True −", "False −", "FP rate", "FP at 35% recall"] :
    intervals ? Object.values(metricNames) : metricHeadings;
  return <Card title="Frozen model comparison"
    subtitle={scenarioNames[data.scenario] + " · " + (intervals ? "95% bootstrap intervals" : "Original fold-specific cutoffs")}
    action={<Toggle label="Comparison view" value={mode} change={change}
      options={[{id:"metrics", name:"Metrics"}, {id:"counts", name:"Counts"}, {id:"intervals", name:"95% intervals"}]}/>}>
    <ModelComparison phases label="Frozen model comparison" headings={headings}
      rows={data.items.map(row => ({
        model:row.model,
        values:counts ? [
          number(row.alerts), number(row.true_positives), number(row.false_positives), number(row.true_negatives),
          number(row.false_negatives), percent(row.false_positive_rate), number(row.fp35),
        ] : intervals ? metrics.map(k => {
          const bound = data.intervals.find(i => i.reference === "absolute" && i.model === row.model && i.metric === k);
          return bound ? number(bound.low, 3) + " – " + number(bound.high, 3) : "Unavailable";
        }) : metricValues(row),
      }))}/>
    {intervals && <p className="lab-note">Intervals condition on the saved fits and roster. Training and model selection uncertainty are excluded.</p>}
  </Card>;
}

function Evolution({data, matched}: {data: Scores; matched?: Matched}) {
  const [field, setField] = useState<Metric>("ap");
  const testIds = [...new Set(matched?.items.map(r => r.original_test))];
  const [test, choose] = useState(testIds[0]);
  const intersection = matched?.items.filter(r => r.original_test === test);
  const rows = intersection ? [...intersection.filter(r => !models.includes(r.model as Model)),
    ...intersection.filter(r => models.includes(r.model as Model))] : data.items;
  const stage = data.panel.stage === "development" ? "Development only" : scenarioNames[data.scenario];
  const comparison = intersection ? tests[test] + " · " + number(intersection[0]?.matched_n) + " matched consumers" : stage;
  const labels = rows.map(r => ({
    label: modelName[r.model as Model] ?? archived[r.model] ?? r.model, value:r[field],
    fill: colors[r.model as Model] ?? "#788ba7",
  }));
  return <Card title={matched ? "Performance evolution" : "Performance by model"} subtitle={comparison}
    action={<select aria-label="Performance metric" value={field} onChange={e => setField(e.target.value as Metric)}>
      {metrics.map(k => <option key={k} value={k}>{k === "ap" ? "Average precision" : metricNames[k]}</option>)}
    </select>}>
    {testIds.length > 1 && <Toggle label="Original test intersection" value={test} change={choose}
      options={testIds.map(id => ({id, name:tests[id]}))}/>}
    <Bars rows={labels} label={metricNames[field]} format={n => metric(n,field)}/>
    {matched ? <details className="lab-data">
      <summary>Matched baseline table</summary>
      <p>Intact histories on one archived test intersection. Historical intersections overlap and cannot be pooled.</p>
      <Table label="Archived test intersection" headings={["Model", ...metricHeadings]}>
        {rows.map((r,i) => <tr key={r.model}><th scope="row">{labels[i].label}</th>
          {metricValues(r).map((value,j) => <td key={metricHeadings[j]}>{value}</td>)}</tr>)}
      </Table>
    </details> : <p className="lab-note"><Info size={14}/> Archived test comparisons are available for intact final panels only.</p>}
  </Card>;
}

function PoliciesPanel({data, panel}: {data: Policies; panel: Selection["panel"]}) {
  return <details className="lab-card lab-provenance">
    <summary><Fingerprint size={17}/> Model and artifact provenance <ChevronDown size={16}/></summary>
    <div className="lab-split">
      {models.map(m => <div key={m}><Name model={m}/><p>{data.models[m]}</p></div>)}
    </div>
    <Table label="Frozen fold policies" headings={["Model", "Training folds", "Training rows", "Threshold", "Tree weight", "CNN weight", "Calibration"]}>
      {data.fits.filter(f => f.history_days === panel.history_days).map(f =>
        <tr key={f.model + f.training_folds}><th scope="row">{modelName[f.model]}</th>
          <td>{f.training_folds}</td><td>{number(f.training_rows)}</td><td>{f.threshold}</td>
          <td>{percent(f.rocket_weight,0)}</td><td>{percent(f.cnn_weight,0)}</td><td>{f.calibration}</td>
        </tr>)}
    </Table>
    <p>Python {data.python} · {number(data.verified_input_count)} frozen inputs · Scores at or above each fold threshold received a research flag.</p>
    <Digest label="Protocol" value={data.protocol_id}/>
    {Object.entries(data.artifacts).map(([key, value]) => <Digest key={key} label={key} value={value}/>)}
  </details>;
}

export function PerformanceView({panel, scenario}: Selection) {
  const track = panel.track;
  return <>
    <Resource query={{endpoint:"metrics",track,scenario}}>{data => <>
      <ModelTable data={data}/>
      <div className="lab-grid">
        {panel.stage === "final" && scenario === "clean" ?
          <Resource query={{endpoint:"comparisons",track}}>{matched => <Evolution data={data} matched={matched}/>}</Resource>
          : <Evolution data={data}/>}
        <Resource query={{endpoint:"robustness",track}}>{response => <GapChart items={response.items}/>}</Resource>
      </div>
    </>}</Resource>
    <Resource query={{endpoint:"models"}}>{data => <PoliciesPanel data={data} panel={panel}/>}</Resource>
  </>;
}

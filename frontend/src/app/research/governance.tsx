import {useState} from "react";
import {CircleCheck, CircleX, LockKeyhole, Search, ShieldAlert} from "lucide-react";
import {
  number, percent, scenarioNames, validId, type Acceptance, type Check, type Prediction,
} from "@/lib/research";
import {Card, Digest, ModelComparison, Name, Resource, Table, Toggle, type Selection} from "./shared";

function ConsumerResult({data}: {data: Prediction}) {
  return <Card title="Saved predictions" subtitle={`${scenarioNames[data.scenario]} · ${number(data.readings_removed)} readings removed · ${data.panel.proxy} proxy`}>
    <ModelComparison label="Saved consumer scores" headings={["Phase","Proxy score","Frozen cutoff","Saved flag","Training folds"]}
      rows={data.items.map(({fit, score, saved_flag}) => ({model:fit.model, values:[
        fit.phase, number(score,6), number(fit.threshold,6), saved_flag ? "Above or at cutoff" : "Below cutoff", fit.training_folds,
      ]}))}/>
    <p className="lab-note">Flags reflect the archived fold cutoffs. These scores cannot establish theft or trigger any action.</p>
    {data.items.map(({fit, score_key, score}) => <details key={fit.model} className="lab-data">
      <summary><Name model={fit.model}/> · Fit details</summary>
      <p>{number(fit.history_days)} days · {number(fit.training_rows)} training rows · Fold pair {fit.training_folds} · {fit.calibration} calibration</p>
      <p>MiniROCKET {percent(fit.rocket_weight,0)}{fit.cnn_arm && ` · CNN (${fit.cnn_arm}) ${percent(fit.cnn_weight,0)}`}</p>
      <p>Saved value {score} · Threshold {fit.threshold} · Array {score_key}</p>
      <Digest label="Tree SHA-256" value={fit.tree_sha256}/>
      {fit.cnn_sha256 && <Digest label="CNN SHA-256" value={fit.cnn_sha256}/>}
    </details>)}
    <details className="lab-data"><summary>Verified artifacts</summary>
      <Digest label="Protocol" value={data.protocol_id}/>
      {Object.entries(data.artifacts).map(([file, digest]) => <Digest key={file} label={file} value={digest}/>)}
    </details>
  </Card>;
}

export function Lookup({panel, scenario}: Selection) {
  const [input, setInput] = useState("");
  const [id, setId] = useState("");
  return <>
    <Card title="Consumer prediction lookup"
      subtitle="Enter a known ID from this panel. Match case and preserve leading zeros. No live scoring is performed.">
      <form className="lab-lookup" autoComplete="off" onSubmit={e => {
        e.preventDefault();
        if (validId(input)) setId(input);
      }}>
        <label>Exact consumer ID
          <input value={input} autoComplete="off" autoCapitalize="none" maxLength={64} required
            pattern="[A-Za-z0-9_\-]+" spellCheck={false} onChange={e => {setInput(e.target.value); setId("");}}/>
        </label>
        <button className="lab-primary" disabled={!validId(input) || id === input}><Search size={16}/> Look up</button>
        <button type="button" className="lab-action" onClick={() => {setInput(""); setId("");}}>Clear</button>
      </form>
      <p className="lab-note"><LockKeyhole size={14}/> Authorized local access only. Changing the selection clears the result.</p>
    </Card>
    {id && <Resource query={{endpoint:"predictions", id, track:panel.track, scenario}}>
      {data => <ConsumerResult data={data}/>}
    </Resource>}
  </>;
}

const descriptions: Record<string,string> = {
  positives:"Proxy positives", negatives:"Proxy negatives", high_load_positives:"High-load proxy positives",
  high_load_negatives:"High-load proxy negatives", valid_draws:"Valid bootstrap draws",
  retained_fraction:"Eligible consumers retained", lower_ap_gain:"Clean AP gain · lower 95% bound",
  high_load_fpr:"High-load false positive rate", high_load_recall:"High-load recall",
  lower_gain_vs_rocket:"Robust AP gain vs MiniROCKET · lower bound", lower_gain_vs_clean:"Robust AP gain vs clean · lower bound",
  p500_recent90:"Robust P@500 after 90-day gap", fp_recent90:"Robust false positives after 90-day gap",
  ap:"Clean AP", roc:"Clean ROC-AUC", f1:"Clean F1", p100:"Clean P@100", p500:"Clean P@500",
};
function checkName(row: Check) {
  const label = descriptions[row.measure] ?? row.measure;
  if (row.criterion === "long_targets") return label + " · absolute target";
  if (["clean_f1","clean_budget"].includes(row.criterion)) return label + " vs MiniROCKET";
  return label;
}
function checkValue(row: Check, n: number) {
  if (row.criterion === "support" || row.measure === "fp_recent90") return number(n);
  if (["retained_fraction","high_load_fpr","high_load_recall","p100","p500","p500_recent90"].includes(row.measure))
    return percent(n,2);
  return number(n,5);
}
function Criteria({data, track}: {data: Acceptance; track: string}) {
  const [filter, setFilter] = useState<"all" | "failed">("failed");
  const checks = data.checks.filter(c => c.track === track);
  const failures = checks.filter(c => !c.passed);
  const target = data.p500_feasibility;
  return <>
    <div className="lab-grid">
      <Card title="Deployment blocked" subtitle="Both confirmation tracks failed the frozen criteria."
        action={<ShieldAlert style={{color: "var(--accent-amber)"}} size={21}/>}>
        <ul className="lab-limits">{data.limitations.map(reason => <li key={reason}>{reason}</li>)}</ul>
      </Card>
      <Card title="P@500 feasibility" subtitle="1,035-day confirmation only · original target unchanged">
        <div className="lab-yield">{([
          ["Clean blend",target.observed,"#2dd4bf"],["Maximum possible",target.ceiling,"#60a5fa"],
          ["Frozen target",target.target,"#fbbf24"],
        ] as const).map(([label,value,color]) => <div key={label}>
          <div><span>{label}</span><strong>{percent(value)}</strong></div>
          <div className="lab-track"><i style={{width:percent(value),background:color}}/></div>
        </div>)}</div>
        <p className="lab-note">{target.explanation}</p>
      </Card>
    </div>
    <Card title="Confirmation criteria" subtitle={`${failures.length} of ${checks.length} checks failed · decisions use unrounded values`}
      action={<Toggle label="Filter acceptance checks" value={filter} change={setFilter}
        options={[{id:"failed",name:"Failed"}, {id:"all", name:"All checks"}]}/>}>
      <Table label="Frozen acceptance checks" headings={["Measure","Observed","Requirement","Result"]}>
        {(filter === "failed" ? failures : checks).map(r => <tr key={r.criterion + r.measure}>
          <th scope="row">{checkName(r)}</th><td title={String(r.actual)}>{checkValue(r,r.actual)}</td>
          <td title={String(r.limit)}>{r.comparison} {checkValue(r,r.limit)}</td>
          <td>{r.passed ? <span className="lab-pass"><CircleCheck size={14}/> Pass</span> :
            <span className="lab-fail"><CircleX size={14}/> Fail</span>}</td>
        </tr>)}
      </Table>
    </Card>
  </>;
}
export function Checks({panel}: Selection) {
  return <Resource query={{endpoint:"acceptance"}}>{data => <Criteria data={data} track={panel.track}/>}</Resource>;
}

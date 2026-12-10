"use client";

import { useEffect, useState } from "react";
import { ResponsiveContainer, ScatterChart, Scatter, XAxis, YAxis, Tooltip, Legend } from "recharts";

type Evidence = {
  meter?: string; consumer?: string; date?: string; track?: string; method?: string;
  status: string; interpretation: string; score: number | null; limitations: string;
  alternatives: string[]; verification: string[]; [key: string]: unknown;
};
const base = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const panel = "rounded-lg border border-slate-700 bg-slate-900 p-4 space-y-3";
function useResearch<T>(path: string) {
  const [result,setResult] = useState<{path:string;data?:T;error?:string}>();
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    fetch(base + "/research-evidence/" + path,{signal:controller.signal})
      .then(r => { if (!r.ok) throw Error("Saved research data unavailable"); return r.json(); })
      .then(data => setResult({path,data}))
      .catch(e => { if (!controller.signal.aborted) setResult({path,error:String(e.message)}); });
    return () => controller.abort();
  },[path]);
  return result?.path === path ? result : undefined;
}
const titles: Record<string,string> = {
  score_contributions:"Signed classifier score contributions relative to the reference profile",
  signed_electrical_deviations:"Signed deviations from prior meter history (scaled)",
  ridge_contributions_kwh:"Signed Ridge forecast contributions (kWh)",
  residual_reference:"Forecast used for residual", actual_minus_forecast_kwh:"Actual minus reference forecast (kWh)",
  longest_low_positive_voltage_minutes:"Longest consecutive run with voltage above 0 and below 207 V (minutes)",
  low_positive_voltage_slots:"Three-minute slots with voltage above 0 and below 207 V",
  proxy_outcome:"Classification relative to undated proxy flag"
};
const label = (key:string) => titles[key] ?? key.replaceAll("_"," ");
function Value({value}:{value:unknown}) {
  if (value == null) return <>Unavailable</>;
  if (Array.isArray(value)) return <ul className="list-disc pl-4">{value.map(v=><li key={String(v)}>{String(v)}</li>)}</ul>;
  if (typeof value === "object") return <dl>{Object.entries(value).map(([k,v])=><div key={k}>{label(k)} · <Value value={v}/></div>)}</dl>;
  return <>{typeof value === "number" ? Number(value.toFixed(5)) : String(value)}</>;
}
type Revision = { revision:number; reviewed_at:string; reviewer:string; notes:string; outcome:string;
  inspection_date:string|null; evidence:string; independently_verified:boolean };
const outcomes = ["pending","inspection required","benign explanation verified","confirmed electrical issue","confirmed theft","inconclusive"];
export function ReviewForm({subject,cohort}:{subject:string;cohort:string}) {
  const [mode,setMode]=useState("demonstration");
  return <section><h3>Human verification</h3><label>Record type <select value={mode} onChange={e=>setMode(e.target.value)}>
    <option value="demonstration">Demonstration</option><option value="inspection">Inspection record</option></select></label>
    <HistoryEditor key={JSON.stringify([cohort,subject,mode])} url={base+"/reviews/"+cohort+"/"+encodeURIComponent(subject)+"/"+mode} mode={mode}/></section>;
}
function HistoryEditor({url,mode}:{url:string;mode:string}) {
  const [history,setHistory]=useState<Revision[]>();
  const [error,setError]=useState(""),[busy,setBusy]=useState(false),[generation,reload]=useState(0);
  const [outcome,setOutcome]=useState("pending");
  const confirmed=outcomes.slice(2,5).includes(outcome);
  useEffect(()=>{
    let active=true;
    setHistory(undefined);
    fetch(url,{cache:"no-store"}).then(r=>{if(!r.ok)throw Error("Review history unavailable");return r.json()})
      .then(rows=>{if(active){setHistory(rows);setError("")}}).catch(e=>{if(active)setError(e.message)});
    return ()=>{active=false};
  },[url,generation]);
  async function save(e:React.FormEvent<HTMLFormElement>){
    e.preventDefault();
    if(!history||busy)return;
    const form=e.currentTarget, fields=new FormData(form);
    setBusy(true);setError("");
    try {
      const response=await fetch(url,{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({revision:history.length,reviewer:fields.get("reviewer"),notes:fields.get("notes"),
        outcome,inspection_date:fields.get("inspection_date")||null,evidence:fields.get("evidence"),
        independently_verified:fields.has("verified")})});
      if(!response.ok){
        const detail=(await response.json()).detail;
        throw Error(typeof detail==="string"?detail:"Check the inspection date and required fields.");
      }
      setHistory(await response.json());form.reset();setOutcome("pending");
    } catch(e){setError(e instanceof Error?e.message:"Could not save review")} finally{setBusy(false)}
  }
  return <div className="space-y-3"><p>Saved locally in a separate review history. Reviewer attestations require independent inspection evidence. Reviews are excluded from ML training.</p>
    <button type="button" disabled={busy} onClick={()=>reload(n=>n+1)}>Reload history</button>
    {error && <p role="alert">{error}</p>}
    <ol aria-live="polite">{history?.map(r=><li className="border-b p-2" key={r.revision}>
      Revision {r.revision} · {r.reviewed_at} · {mode} · {r.reviewer} · {r.outcome}
      <p>{r.notes}</p><p>Inspection date: {r.inspection_date??"Unavailable"} · Supporting evidence: {r.evidence||"Unavailable"}</p>
      <p>Independent verification attested: {String(r.independently_verified)}</p></li>)}</ol>
    <form onSubmit={save}><fieldset disabled={busy||!history} className="grid gap-2">
      <label>Reviewer <input name="reviewer" required maxLength={120}/></label>
      <label>Review outcome <select value={outcome} onChange={e=>setOutcome(e.target.value)}>{outcomes.map(o=><option key={o}>{o}</option>)}</select></label>
      <label>Investigation notes <textarea name="notes" required maxLength={4000}/></label>
      <label>Inspection date <input name="inspection_date" type="date" required={confirmed}/></label>
      <label>Supporting inspection evidence or reference <textarea name="evidence" required={confirmed} maxLength={2000}/></label>
      {mode==="inspection"&&<label><input type="checkbox" name="verified" required={confirmed}/> I independently verified the inspection evidence</label>}
      <button type="submit">{busy?"Saving...":"Save review revision"}</button></fieldset></form></div>;
}

export function RecordPanel({row}:{row:Evidence}) {
  return <section className={panel}><h2>Research evidence · {row.status}</h2>
    <dl className="grid gap-3 sm:grid-cols-2">{Object.entries(row).filter(([k])=>k!=="status").map(([k,v])=>
      <div key={k}><dt className="text-cyan-300">{label(k)}</dt><dd><Value value={v}/></dd></div>)}</dl>
    {!row.consumer && <ReviewForm cohort="ceew" subject={[row.track,row.meter,row.date].join(":")}/>}</section>;
}
export function SgccExamples() {
  const result = useResearch<Evidence[]>("sgcc");
  if (!result?.data?.length) return null;
  return <details><summary>SGCC research validation dossiers</summary>
    <ul>{result.data.map(r=><li key={r.consumer}><a className="text-cyan-300 underline"
      href={"/?consumer_id="+encodeURIComponent(String(r.consumer))}>{String(r.proxy_outcome)} {r.consumer}</a></li>)}</ul></details>;
}
export function SgccEvidence({consumer}:{consumer:string}) {
  const result = useResearch<Evidence[]>("sgcc");
  const row = result?.data?.find(r=>r.consumer===consumer);
  return <section><h2>SGCC research classifier · validation</h2>{row ? <RecordPanel row={row}/> :
    <p>{result?.error ?? (result?.data ? "No saved explanation for this consumer." : "Loading explanation…")}</p>}</section>;
}
type Point = {date:string;actual:number;ridge:number};
function Series({track,meter}:{track:string;meter:string}) {
  const result = useResearch<Point[]>("ceew/series?"+new URLSearchParams({track,meter}));
  if (!result?.data?.length) return <p>{result?.error ?? (result?.data ? "No eligible forecasts." : "Loading forecasts…")}</p>;
  const series=result.data.map(r=>({...r,time:Date.parse(r.date)}));
  const tick=(n:number)=>new Date(n).toISOString().slice(0,10);
  return <section className={panel}><h2>Daily actual and Ridge forecast · kWh</h2><p>Points cover eligible validation days only.</p>
    <ResponsiveContainer width="100%" height={240}><ScatterChart><XAxis type="number" dataKey="time" domain={["dataMin","dataMax"]} tickFormatter={tick} tickCount={4}/>
    <YAxis yAxisId="actual" type="number" dataKey="actual" domain={[0,Math.max(...series.flatMap(p=>[p.actual,p.ridge]))]}/>
    <YAxis hide yAxisId="ridge" type="number" dataKey="ridge" domain={[0,Math.max(...series.flatMap(p=>[p.actual,p.ridge]))]}/>
    <Tooltip cursor={false}/><Legend/><Scatter name="Observed kWh" yAxisId="actual" data={series} fill="#22d3ee"/><Scatter name="Ridge kWh" yAxisId="ridge" data={series} fill="#fbbf24"/></ScatterChart></ResponsiveContainer></section>;
}
export function CeewEvidence() {
  const result=useResearch<Evidence[]>("ceew");
  const [track,setTrack]=useState(""),[meter,setMeter]=useState(""),[date,setDate]=useState("");
  const rows=result?.data ?? [];
  const options=(key:string,items:Evidence[])=>Array.from(new Set(items.map(r=>String(r[key]))));
  const tracks=options("track",rows), t=tracks.includes(track)?track:tracks[0];
  const subset=rows.filter(r=>r.track===t), meters=options("meter",subset), m=meters.includes(meter)?meter:meters[0];
  const days=options("date",subset.filter(r=>r.meter===m)).sort(), d=days.includes(date)?date:days[0];
  return <main className="space-y-4"><h1 className="text-2xl font-semibold">Indian CEEW telemetry investigations</h1>
    <p>Frozen validation research · selected meter-days. Candidate interruptions require independent supply records. Electrical deviations describe forest inputs.</p>
    {!rows.length ? <p>{result?.error ?? (result?.data?"No saved cases.":"Loading evidence…")}</p> : <>
    <div className={panel}>{([{name:"District and evaluation track",value:t,list:tracks,set:setTrack},{name:"Meter",value:m,list:meters,set:setMeter},{name:"Evidence date",value:d,list:days,set:setDate}]).map(s=>
      <label className="mr-4 inline-block" key={s.name}>{s.name} <select value={s.value} onChange={e=>s.set(e.target.value)}>{s.list.map(v=><option key={v}>{v}</option>)}</select></label>)}</div>
    <Series track={t} meter={m}/>{subset.filter(r=>r.meter===m && r.date===d).map(r=><RecordPanel key={[t,m,d,r.method].join("/")} row={r}/>)}</>}</main>;
}

"use client";

import {useEffect, useRef, useState, useSyncExternalStore, type FormEvent} from "react";
import {
  BookmarkCheck, ChartColumn, ChartNoAxesCombined, FlaskConical, KeyRound, LockKeyhole,
  ScanSearch, ShieldAlert, Users, Waves,
} from "lucide-react";
import {
  localOrigin, number, percent, readResearch, ResearchAuthError, scenarioNames, switchHistory,
  type Days, type Overview, type Population, type Scenario,
} from "@/lib/research";
import {useOperatorAuth} from "@/components/layout/OperatorAuthContext";
import {Notice, Session, Toggle} from "./shared";
import {PerformanceView} from "./performance";
import {Budgets, Robustness, Subgroups} from "./analysis";
import {Checks, Lookup} from "./governance";
import "./lab.css";

const views = [
  ["performance", "Performance", ChartNoAxesCombined],
  ["budget", "Inspection budget", ChartColumn],
  ["robustness", "Gap robustness", Waves],
  ["subgroups", "Subgroups", Users],
  ["lookup", "Consumer lookup", ScanSearch],
  ["acceptance", "Acceptance", BookmarkCheck],
] as const;
type View = typeof views[number][0];
type SessionData = {access: string; overview: Overview};
const subscribe = () => () => {};
const origin = () => window.location.origin;

export default function ResearchPage() {
  const host = useSyncExternalStore(subscribe, origin, () => "");
  const {token, authError, setToken, clearToken} = useOperatorAuth();
  const [session, setSession] = useState<SessionData>();
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const request = useRef<AbortController | null>(null);

  useEffect(() => {
    function lock() {
      request.current?.abort();
      setSession(undefined);
      setPending(false);
    }
    window.addEventListener("pagehide", lock);
    return () => {
      window.removeEventListener("pagehide", lock);
      lock();
    };
  }, []);

  // Automatically unlock using the shared in-memory operator token from Command Center / Telemetry
  useEffect(() => {
    if (!token) {
      return;
    }
    if (!host || !localOrigin(host) || session?.access === token) {
      return;
    }
    const controller = new AbortController();
    request.current = controller;
    let active = true;
    readResearch({endpoint: "overview"}, token, controller.signal)
      .then(overview => {
        if (!active || controller.signal.aborted) return;
        setError("");
        setSession({overview, access: token});
      })
      .catch(err => {
        if (!active || controller.signal.aborted) return;
        const msg = err instanceof Error ? err.message : "Access unavailable.";
        setError(msg);
        if (err instanceof ResearchAuthError) {
          clearToken("Authentication failed (401): invalid or missing local research key. Key cleared.");
        }
      })
      .finally(() => {
        if (active && !controller.signal.aborted) setPending(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [token, host, session?.access, clearToken]);

  async function unlock(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const input = event.currentTarget.elements.namedItem("research-key") as HTMLInputElement;
    const access = input.value.trim();
    input.value = "";
    if (!access || pending) return;
    setError("");
    setPending(true);
    const controller = new AbortController();
    request.current = controller;
    try {
      const overview = await readResearch({endpoint: "overview"}, access, controller.signal);
      if (!controller.signal.aborted) {
        setToken(access);
        setSession({overview, access});
      }
    } catch (err) {
      if (!controller.signal.aborted) {
        const msg = err instanceof Error ? err.message : "Access unavailable.";
        setError(msg);
        if (err instanceof ResearchAuthError) {
          clearToken("Authentication failed (401): invalid or missing local research key. Key cleared.");
        }
      }
    } finally {
      if (!controller.signal.aborted) setPending(false);
    }
  }

  const activeError = error || authError || "";
  const lockLab = () => {
    setSession(undefined);
    clearToken();
  };

  return <div className="research-lab">
    {session && session.access === token ?
      <Session.Provider value={{access: session.access, protocol: session.overview.protocol_id}}>
        <Lab overview={session.overview} lock={lockLab}/>
      </Session.Provider>
      : <section className="lab-card lab-gate">
        <div className="lab-icon"><FlaskConical size={24}/></div>
        <div className="lab-eyebrow">Restricted workspace</div>
        <h2>ML Research Lab</h2>
        <p>Explore frozen model results and retrospective proxy labels. These scores cannot confirm theft or authorize enforcement.</p>
        {!host ? <p role="status">Checking local access…</p> : localOrigin(host) ?
          token && !activeError ? <p role="status">Unlocking with active operator key…</p> :
          <form onSubmit={unlock} autoComplete="off">
            <label>Local research key
              <input name="research-key" type="password" required autoComplete="off" disabled={pending}/>
            </label>
            {activeError && <Notice message={activeError}/>}
            <button className="lab-primary" disabled={pending}>
              <KeyRound size={16}/>{pending ? "Checking access…" : "Unlock research lab"}
            </button>
            <p>Use the key configured by your local API operator. Reloading locks the lab.</p>
          </form>
          : <Notice message="Access is limited to the authorized local dashboard on port 3000."/>}
      </section>}
  </div>;
}

function cohort(panel: Population) {
  if (panel.stage === "development") return "Development";
  if (panel.track.startsWith("historical")) return "Historical union";
  return panel.source === "External B" ? "External B" : "Confirmation";
}

function Lab({overview, lock}: {overview: Overview; lock: () => void}) {
  const {panels} = overview;
  const [selected, setSelected] = useState(() => panels.find(p => p.track === "confirmation_1035") ?? panels[0]);
  const [scenario, setScenario] = useState<Scenario>("clean");
  const [view, setView] = useState<View>("performance");
  const checking = view === "acceptance";
  const current = checking ? panels.find(p => p.track === "confirmation_" + selected.history_days) : selected;
  if (!current) return <Notice message="The selected panel is unavailable." retry={() => setView("performance")}/>;
  const peers = panels.filter(p => p.history_days === current.history_days);
  const development = current.stage === "development";
  const selection = {panel: current, scenario};
  const choose = (next?: Population) => {
    if (next) {
      setSelected(next);
      if (!next.scenarios.includes(scenario)) setScenario("clean");
    }
  };
  const daysOptions = ([365, 1035] as Days[]).filter(days => panels.some(p => p.history_days === days));

  return <>
    <section className="lab-head" aria-label="Research selection">
      <div>
        <div className="lab-eyebrow"><FlaskConical size={14}/> Frozen models <span>·</span> {current.source}</div>
        <h2>{development ? "Development results" : "Final evaluation"}</h2>
        <p aria-live="polite">{number(current.scored)} consumers <span>·</span> {number(current.positives)} proxy positives ({percent(current.prevalence, 2)})</p>
      </div>
      <div className="lab-filters">
        <div><div className="lab-label">History length</div>
          <Toggle label="History length" options={daysOptions.map(days => ({id:String(days), name:number(days) + " days"}))}
            value={String(current.history_days)}
            change={days => choose(switchHistory(panels, selected, Number(days) as Days))}/>
        </div>
        <label>Evaluation cohort
          <select disabled={checking} value={current.track} onChange={e => choose(peers.find(p => p.track === e.target.value))}>
            {["final","development"].map(stage =>
              <optgroup key={stage} label={stage === "final" ? "Final evaluation" : "Development only"}>
                {peers.filter(p => p.stage === stage).map(p => <option key={p.track} value={p.track}>{cohort(p)}</option>)}
              </optgroup>)}
          </select>
        </label>
        {!checking && view !== "robustness" && <label>Gap scenario
          <select value={scenario} onChange={e => setScenario(e.target.value as Scenario)}>
            {current.scenarios.map(s => <option key={s} value={s}>{scenarioNames[s]}</option>)}
          </select>
        </label>}
        <button className="lab-lock" aria-label="Lock research lab" title="Lock research lab" onClick={lock}>
          <LockKeyhole size={16}/>
        </button>
      </div>
    </section>
    <div className="lab-disclosure"><ShieldAlert size={17}/><span>{overview.disclosure}</span></div>
    <nav className="lab-nav" aria-label="Lab views">
      {views.map(([id, label, Icon]) => <button key={id} aria-pressed={view === id} onClick={() => setView(id)}>
        <Icon size={16}/>{label}
      </button>)}
    </nav>
    <div className="lab-stack" key={current.track + scenario}>
      {view === "performance" && <PerformanceView {...selection}/>}
      {view === "budget" && <Budgets {...selection}/>}
      {view === "robustness" && <Robustness {...selection}/>}
      {view === "subgroups" && <Subgroups {...selection}/>}
      {view === "lookup" && <Lookup {...selection}/>}
      {checking && <Checks {...selection}/>}
    </div>
    <footer className="lab-foot">
      <span>{development ? "Grouped out-of-fold development" : current.decision === "descriptive only" ?
        "Descriptive results only" : "Confirmation criteria unmet"} · {current.proxy} proxies</span>
      <span>Offline research · Deployment blocked</span>
    </footer>
  </>;
}

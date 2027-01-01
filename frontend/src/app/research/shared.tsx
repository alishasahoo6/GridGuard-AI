import {createContext, useContext, useEffect, useState, useSyncExternalStore, type ReactNode} from "react";
import {AlertCircle, LoaderCircle, RotateCcw} from "lucide-react";
import {
  colors, modelName, models, readResearch, ResearchAuthError, type Model, type Population, type Query, type Reports, type Scenario,
} from "@/lib/research";
import {useOperatorAuth} from "@/components/layout/OperatorAuthContext";

export interface Selection {panel: Population; scenario: Scenario}
export const Session = createContext({access: "", protocol: ""});

export function Notice({message, retry}: {message: string; retry?: () => void}) {
  return <div className="lab-notice" role="alert"><AlertCircle size={17} />
    <span>{message}</span>
    {retry && <button className="lab-action" onClick={retry}><RotateCcw size={14}/> Retry</button>}
  </div>;
}

export function Resource<Q extends Query>({query, children}: {
  query: Q; children: (value: Reports[Q["endpoint"]]) => ReactNode;
}) {
  const {access, protocol} = useContext(Session);
  const {clearToken} = useOperatorAuth();
  const [attempt, setAttempt] = useState(0);
  const request = JSON.stringify(query);
  const [result, setResult] = useState<{
    request: string; attempt: number; value?: Reports[Q["endpoint"]]; error?: string;
  }>();
  useEffect(() => {
    const controller = new AbortController();
    readResearch<Q>(JSON.parse(request), access, controller.signal, protocol)
      .then(value => { if (!controller.signal.aborted) setResult({request, attempt, value}); })
      .catch(error => {
        if (controller.signal.aborted) return;
        if (error instanceof ResearchAuthError) clearToken(error.message);
        else setResult({request, attempt, error: error.message || "Research data unavailable."});
      });
    return () => controller.abort();
  }, [access, protocol, request, attempt, clearToken]);

  if (!result || result.request !== request || result.attempt !== attempt)
    return <div className="lab-loading" role="status"><LoaderCircle size={18} className="animate-spin" />
      Loading {query.endpoint}…</div>;
  if (!result.value) return <Notice message={result.error ?? "Unavailable"} retry={() => setAttempt(a => a + 1)} />;
  return children(result.value);
}

export function Card({title, subtitle, action, children}: {
  title: string; subtitle?: ReactNode; action?: ReactNode; children: ReactNode;
}) {
  return <section className="lab-card">
    <div className="lab-card-heading">
      <div><h3>{title}</h3>{subtitle && <p>{subtitle}</p>}</div>
      {action}
    </div>
    {children}
  </section>;
}

export function Name({model}: {model: Model}) {
  return <span className="lab-name">
    <i aria-hidden="true" className={model} style={{background:colors[model]}}/>{modelName[model]}
  </span>;
}

export function Table({label, headings, children}: {label: string; headings: string[]; children: ReactNode}) {
  return <div className="lab-scroll" role="region" tabIndex={0} aria-label={label}>
    <table aria-label={label}>
      <thead><tr>{headings.map(h => <th scope="col" key={h}>{h}</th>)}</tr></thead>
      <tbody>{children}</tbody>
    </table>
  </div>;
}

const phone = () => window.matchMedia("(max-width: 662px)");
function watchWidth(update: () => void) {
  const query = phone();
  query.addEventListener("change", update);
  return () => query.removeEventListener("change", update);
}

// Keep all three models side by side on phones by putting the metrics down the page.
export function ModelComparison({label, headings, rows, phases}: {
  label: string; headings: string[]; rows: {model: Model; values: string[]}[]; phases?: boolean;
}) {
  const compact = useSyncExternalStore(watchWidth, () => phone().matches, () => false);
  const cells = models.map(m => rows.find(r => r.model === m)?.values);
  if (compact) return <div className="lab-compact">
    <Table label={label} headings={["Measure", ...models.map(m => modelName[m])]}>
      {headings.map((name, i) => <tr key={name}>
        <th scope="row">{name}</th>
        {models.map((m, j) => <td key={m}>{cells[j]?.[i] ?? "Unavailable"}</td>)}
      </tr>)}
    </Table>
  </div>;
  return <Table label={label} headings={["Model", ...headings]}>
    {models.map((m, i) => <tr key={m}>
      <th scope="row"><Name model={m}/>{phases && <span className="lab-phase">{m === "rocket" ? "7.3A" : "7.3B"}</span>}</th>
      {headings.map((name, j) => <td key={name}>{cells[i]?.[j] ?? "Unavailable"}</td>)}
    </tr>)}
  </Table>;
}

export function Toggle<T extends string>({label, options, value, change}: {
  label: string; options: {id: T; name: string}[]; value: T; change: (id: T) => void;
}) {
  return <div className="lab-toggle" role="group" aria-label={label}>
    {options.map(({id, name}) => <button key={id} aria-pressed={value === id} onClick={() => change(id)}>
      {name}
    </button>)}
  </div>;
}

export function Digest({label, value}: {label: string; value: string}) {
  return <div className="lab-digest"><span>{label}</span><code>{value}</code></div>;
}

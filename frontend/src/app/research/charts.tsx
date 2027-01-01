import {useState} from "react";
import {
  Bar, BarChart, CartesianGrid, LabelList, Line, LineChart, Tooltip, XAxis, YAxis,
} from "recharts";
import {
  colors, modelName, models, number, type Gap, type Measure, type Model, type Scenario,
} from "@/lib/research";
import {Card, Name, Table, Toggle} from "./shared";

const axis = {tick: {fill: "var(--chart-tick)", fontSize: 11}, tickLine: false, axisLine: false};
const tooltip = {
  contentStyle: {
    background: "var(--chart-tooltip-bg)",
    border: "1px solid var(--chart-tooltip-border)",
    borderRadius: 8,
    fontSize: 12,
    color: "var(--chart-tooltip-text)",
  },
  labelStyle: {color: "var(--chart-tooltip-text)", marginBottom: 4},
  isAnimationActive: false,
};
// Measure the visible chart itself, avoiding a zero-size intermediate wrapper on resize.
const chartSize = {width: "100%", height: "100%"};

export interface BarValue {label: string; value: Measure; fill: string}
export function Bars({label, rows, format}: {
  label: string; rows: BarValue[]; format: (n: Measure) => string;
}) {
  const data = rows.map(r => ({...r, display: format(r.value)}));
  return <figure aria-label={label}>
    <div className="lab-chart" style={{height: Math.max(210, data.length * 36 + 30)}}>
        <BarChart responsive style={chartSize} data={data} layout="vertical" margin={{left:0, right:65, top:0, bottom:0}}
          accessibilityLayer title={label}>
          <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 4" horizontal={false}/>
          <YAxis {...axis} dataKey="label" type="category" width={120} interval={0} tickMargin={10}/>
          <XAxis {...axis} type="number" domain={[0, "auto"]} height={24} tickCount={4} tickMargin={8}/>
          <Tooltip {...tooltip} cursor={{fill:"var(--bg-hover)"}} formatter={v => [format(Number(v)), label]}/>
          <Bar dataKey="value" isAnimationActive={false} barSize={18} radius={[0,4,4,0]}>
            <LabelList dataKey="display" position="right" fill="var(--text-primary)" fontSize={12} offset={8}/>
          </Bar>
        </BarChart>
    </div>
    <figcaption className="sr-only">{data.map(row => row.label + " " + row.display).join(", ")}</figcaption>
  </figure>;
}

export type Point = {label: string} & Record<Model, Measure>;
export function Series({rows, label, format}: {
  rows: Point[]; label: string; format: (value: Measure) => string;
}) {
  return <figure aria-label={label}>
    <div className="lab-chart">
        <LineChart responsive style={chartSize} data={rows} accessibilityLayer title={label} margin={{top:12, right:16, left:0, bottom:0}}>
          <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 4" vertical={false}/>
          <XAxis {...axis} dataKey="label" interval="preserveStartEnd" padding={{left:10, right:5}} tickMargin={9}/>
          <YAxis {...axis} width={43} tickCount={5} domain={["auto","auto"]} tickFormatter={n =>
            Math.abs(n) >= 1000 ? n / 1000 + "k" : String(n)}/>
          <Tooltip {...tooltip} formatter={(v, name) => [format(Number(v)), name]} cursor={{stroke:"var(--chart-axis)"}}/>
          {models.map(m => <Line key={m} dataKey={m} name={modelName[m]} type="linear"
            stroke={colors[m]} strokeWidth={2.6} strokeDasharray={m === "rocket" ? "6 4" : m === "robust" ? "2 3" : undefined}
            strokeLinecap="round" dot={{r:3.6, fill:colors[m], stroke:"var(--bg-surface)", strokeWidth:1.4}} activeDot={{r:5}}
            isAnimationActive={false} connectNulls={false}/>)}
        </LineChart>
    </div>
    <figcaption className="lab-legend">{models.map(m => <Name key={m} model={m}/>)}</figcaption>
    <details className="lab-data">
      <summary>Chart data</summary>
      <Table label={label} headings={["Setting", ...models.map(m => modelName[m])]}>
        {rows.map(row => <tr key={row.label}><th scope="row">{row.label}</th>
          {models.map(m => <td key={m}>{format(row[m])}</td>)}</tr>)}
      </Table>
    </details>
  </figure>;
}

const recent: [Scenario,string][] = [
  ["clean","Intact"], ["recent7","7d"], ["recent30","30d"], ["recent60","60d"], ["recent90","90d"],
];
export function GapChart({items, initial = "ap", fixed = false}: {
  items: Gap[]; initial?: "ap" | "fp"; fixed?: boolean;
}) {
  const [field, setField] = useState(initial);
  const label = field === "ap" ? "Average precision" : "False positives";
  const rows = recent.map(([scenario, text]) => {
    const value = (model: Model) => items.find(r => r.scenario === scenario && r.model === model)?.[field];
    return {label:text, rocket:value("rocket"), clean:value("clean"), robust:value("robust")};
  });
  return <Card title={fixed ? label : "Gap sensitivity"} subtitle={fixed ? "Simulated gaps in the terminal year" : label + " by recent gap length"}
    action={!fixed && <Toggle label="Stress metric" value={field} change={setField}
      options={[{id:"ap", name:"AP"}, {id:"fp",name:"FP"}]}/>}>
    <Series rows={rows} label={label + " by recent gap length"} format={n => number(n, field === "ap" ? 4 : 0)}/>
  </Card>;
}

# Demonstrate GridGuard in ten minutes

[Install and start](setup.md) · [Architecture](architecture.md) · [Interpret the results](evidence.md)

Start with an ordinary checkout and the API and dashboard on loopback. For the live portion, use the hidden key prompt and start the four-meter fleet **before** the walkthrough so it has time to close a 180-second window. Reserve data-dependent steps for an authorized private session. Never share a screen containing account IDs, case histories, network traces or access keys.

## 1. A missing reading and an observed zero

Open [Virtual IoT Streaming Monitor](http://127.0.0.1:3000/streaming). Use five meters, 40 steps and 70% severity. Select `SIM_CONS_001`. Run `SUSTAINED_DROP`. The graph separates load and anomaly score. An alert can lag the change while the processor builds evidence.

Repeat with `PROLONGED_ZERO`, then `COMMUNICATION_BLACKOUT`. Look for a measured flat zero versus a missing section. A message that reports zero still carries information. Silence cannot establish whether the load was energized. This uses a daily clock and no broker.

To reproduce the API part without a browser, run the following in a separate PowerShell terminal.

```powershell
$base = 'http://127.0.0.1:8000/api/v1'
foreach ($scenario in 'SUSTAINED_DROP','PROLONGED_ZERO','COMMUNICATION_BLACKOUT') {
    $body = @{scenario=$scenario; num_meters=5; num_steps=40; severity=0.7; seed=42} | ConvertTo-Json
    $result = Invoke-RestMethod "$base/streaming/simulate" -Method Post -ContentType 'application/json' -Body $body
    [pscustomobject]@{Scenario=$scenario; Processed=$result.readings_processed; Alerts=$result.alerts_triggered.Count}
}
```

Expect 200 processed records per run. Missing values can be represented by a record. For the independent behavioral checks run the following from the root with your application interpreter.

```powershell
.\.venv\Scripts\python.exe -B -c "from src.simulator.scenario_evaluator import evaluate_all_ten_scenarios as run; rows=run(); print([(r.scenario_name,r.is_correct,r.first_alert_category) for r in rows])"
```

The audit saw all ten checks pass, including `COMMUNICATION_DROPOUT` for blackout. That result checks software behavior under defined injections.

## 2. Explain a residual

Open [Transformer & Feeder Analysis](http://127.0.0.1:3000/accounting). Compare the first three transformer cards. Select the first and change the technical loss percentage, keeping input energy fixed. Recalculate. More modeled loss leaves less unexplained energy. Look at the incomplete case and explain why coverage matters. A residual can arise from timing, meter error, wrong mapping or a poor loss estimate.

The topology is synthetic. A provisioned SQLite database can supply actual consumer samples and IDs to this legacy demonstration. Use a data-free checkout for a public presentation. The separate private synchronized engineering study uses fully synthetic scenarios.

## 3. Follow an AC measurement

Open [Grid Command Center](http://127.0.0.1:3000/command-center), enter the local key and use the sidebar. Select current and voltage. A connected API badge cannot attest to broker health. With a fresh installation, an unavailable research card is expected.

In **Live Smart Meters & Diagnostics**, enable auto-refresh. Check device, session, freshness, gaps and pending rows. Switch between power quality, episodes and reports. Wait for a closed interval, open its report and compare the outcome with its coverage. Switch meters and confirm the old detail disappears. A quiet screen is different from an insufficient window.

For an isolated restart demonstration, start a new disposable checkout with `--duration 205`, wait for exit, leave it stopped for over one reporting deadline, then resume the same size and cadence. Watch freshness age and missing counts change. Wait for the affected window to close. Exact totals depend on downtime. Avoid introducing gaps into a journal you intend to preserve. For a browser-only test take the tab offline, refresh, inspect the stale warning, reconnect and retry.

## 4. Inspect the evidence privately

If the [matching archives](setup.md#optional-local-inputs) are available, open **Indian CEEW Investigation**. Change district and split, then select a gap example. Compare measured kWh, forecast and slot counts. An unavailable score stays unavailable. In a consumer dossier, distinguish measured facts from alternative causes. Leave review history unchanged during a read-only demo.

In **ML Research Lab** select confirmation, 1,035 days and intact history. Check 4,222 consumers, 307 proxy positives and clean AP 0.5001. Compare with 365 days, 7,036 consumers and clean AP 0.3120. Switch to gap robustness, then Acceptance. Six of 20 long checks and four of 16 short checks failed. Explain why 307 positives cannot satisfy 350 hits in 500 reviews. Lock the lab and reload to confirm access clears.

## Dashboard checklist

| Route | Visible check | Source or requirement |
|---|---|---|
| `/command-center` | Contact, backlog, episodes and confirmation cards | Key, AC journal and optional frozen lab |
| `/telemetry` | Four traces, device switch, report detail and hardware status | Key and paired simulated AC databases |
| `/` | Select a ranking and inspect a profile and history | Local operational files |
| `/accounting` | Select transformer and recalculate | Demonstration topology, optional sample |
| `/ceew` | District, split, forecast and gap case | Saved field examples |
| `/streaming` | Change scenario and compare traces | Daily simulation |
| `/fp-audit` | Threshold trade-off and driver table | Legacy audit results |
| `/benchmark` | ROC and precision-recall plots | Legacy evaluation and rankings |
| `/research` | Compare models, stress and acceptance | Key and frozen results |
| `/data-health` | Distinct missing and zero rates, quarantine | Local quality reports |
| `/exports` | Report index and safe text preview | Local reports and allowlisted artifacts |

Repeat with both themes at desktop, tablet and phone width. Look for clipped captions, empty plots, page overflow and unreadable tables. Use [shutdown steps](setup.md#troubleshoot-and-shut-down). Never present a DC software exercise as a live board measurement.

# Local installation and operation

[Overview](../README.md) · [Demonstration](demo.md) · [Architecture](architecture.md) · [Verification record](../reports/phase_12_completion.md)

Use a single trusted Windows workstation. The web services are intended for a local operator. Keep ports 3000, 8000 and 18883 on loopback. Do not expose them through a tunnel, reverse proxy, public host or shared lab machine. **The operator key protects only the private route families.** Several older routes can read records, export files or write reviews without it.

## Choose a demonstration

| Goal | Required | Open |
|---|---|---|
| Run a synthetic daily stream or compare simulated transformer balances | Application Python and frontend | `/streaming`, `/accounting` |
| See a live virtual AC meter and wait for a window report | Above plus Mosquitto and a local API key | `/telemetry`, `/command-center` |
| Read a real CEEW example or investigate a saved consumer ranking | Matching local files and a writable review database directory | `/ceew`, `/` |
| Inspect the final research panels or electrical cases | Matching authorized archives plus the local key | `/research` and the private API |

A clone contains source, reports, tests and selected screenshots. The private datasets, credentials, broker runtime, SQLite history and models are absent by design. You can run the first two demonstrations without any of them except the local broker and key for the second. Do not start a historical training or study runner to populate a missing view.

## Install from the repository root

The tested family is 64-bit Windows, PowerShell, Python 3.12 for the application, Node.js 24 and npm 11. The research environment is separate. Use a path you control and a trusted package index. If the Python launcher is unavailable, substitute the full path of a 3.12 interpreter for `py -3.12`.

```powershell
py -3.12 -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install --upgrade pip
& $py -m pip install -r requirements.txt
& $py -m pip check
node --version
npm.cmd --version
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
```

The provisioned project machine uses `.\venv\python.exe` for the application. Substitute that path for `.\.venv\Scripts\python.exe` when reusing it. No activation is necessary. Do not replace either existing environment. The application requirements are minimums. A fresh resolution can differ from the tested workstation. The frontend uses [package-lock.json](../frontend/package-lock.json). Check the exit code at each step. Peer warnings from ESLint plugins are documented in the [audit](../reports/phase_12_completion.md).

The project defaults work without an environment file. [Settings](../config/settings.py) load a root `.env` when present. Keep any such file private. Before startup, check for existing listeners and reuse or stop only your own matching instances.

```powershell
Get-NetTCPConnection -State Listen -LocalPort 3000,8000,18883 -ErrorAction SilentlyContinue |
    Select-Object LocalAddress,LocalPort,OwningProcess
```

## Start the API and web client

**Terminal 1** starts FastAPI. For the daily simulator, the following command is enough.

```powershell
.\.venv\Scripts\python.exe -B -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

For private routes use the following block **instead of** the preceding command. Generate a random key in a private password manager and enter it at the hidden prompt. Keep it out of shell history, URLs, frontend settings, screenshots and logs. Close this terminal after use.

```powershell
$key = Read-Host 'Local operator key' -AsSecureString
try {
    $env:GRIDGUARD_RESEARCH_TOKEN = [System.Net.NetworkCredential]::new('', $key).Password
    .\.venv\Scripts\python.exe -B -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
} finally {
    Remove-Item Env:GRIDGUARD_RESEARCH_TOKEN -ErrorAction SilentlyContinue
    $key.Dispose()
}
```

**Terminal 2** runs the production build locally. Start in the repository root. Keep this shell separate from the API key.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
Set-Location frontend
npm.cmd run start -- --hostname 127.0.0.1 --port 3000
```

Expect `status` to be `ok`. Open [the daily monitor](http://127.0.0.1:3000/streaming) or [the command center](http://127.0.0.1:3000/command-center). Enter the same key under **Local Operator Access** for the protected views. Navigate with the sidebar to retain the session. Reload, Clear, lab lock or key rejection removes the in-memory key. Stop the frontend before rebuilding.

## Run the simulated AC fleet

Install [Eclipse Mosquitto](https://mosquitto.org/download/) including `mosquitto`, `mosquitto_passwd` and companion libraries. The tested version was 2.1.4. The launcher creates its own temporary password file, topic ACLs and loopback child broker. No system broker service or permanent account is required.

**Terminal 3** starts the fleet. It can start before the API. Set the directory only when needed. The lookup order is `GRIDGUARD_MOSQUITTO_DIR`, the private portable Windows folder `scratch/mqtt-tools/mosquitto/` and then PATH.

```powershell
# Example only, change this to your installed binary directory or omit it for PATH
$env:GRIDGUARD_MOSQUITTO_DIR = 'C:\Program Files\mosquitto'
.\.venv\Scripts\python.exe -B -m src.telemetry.live
```

Expect four virtual devices at `127.0.0.1:18883`, one reading per second and a heartbeat every two seconds. Allow at least 180 seconds plus processing time for the first full report. A bounded demonstration can use `--duration 205` in place of continuous operation. After exit the last committed history stays readable and device freshness ages.

| Setting | Actual scope |
|---|---|
| `--devices` and `--interval-ms` | Default 4 and 1000. Allowed 1–32 and 100–60,000 ms. Keep size and cadence fixed for an existing journal |
| `--port` and `--duration` | Local virtual broker port and run time in seconds. Zero duration runs until interrupted |
| `GRIDGUARD_RESEARCH_TOKEN` | API process only. Unset disables private routes. No relationship to MQTT credentials |
| `NEXT_PUBLIC_API_BASE_URL` | Build-time legacy API base. Leave unset for this workflow. The private clients target direct loopback independently |
| `GRIDGUARD_DB_PATH` | Legacy application database, normally `database/gridguard.db`. Does not redirect review, telemetry or diagnostic databases |
| `APP_HOST`, `APP_PORT`, `MQTT_*`, `SIMULATOR_*` | Legacy settings in [.env.example](../.env.example). They do not configure the explicit Uvicorn, Next.js and virtual fleet commands above |

Use one writer per fleet. Keep the journal `database/virtual-telemetry.sqlite3` and projection `database/virtual-telemetry-diagnostics.sqlite3` together. Preserve any WAL and shared-memory sidecars. Use a separate checkout for a different fleet or experiment. Do not delete a journal to clear a warning.

## Optional local inputs

Restore only trusted, matching copies with permission to use them. Keep identifiers private even when they look like hashes. An archive from another run can be structurally valid yet refer to different consumers or thresholds.

| Feature | Local input relative to repository root |
|---|---|
| Rankings, profiles and series | `data/processed/consumer_anomaly_rankings.csv`, `features_dataset_a.csv` and `features_dataset_b.csv` in that directory. Time series use the local SQLite sample, `standardized_consumption_sample.csv` or authorized raw CSV adapters |
| Legacy benchmark and audit | `data/processed/model_evaluation_results.json`, `false_positive_analysis.json` and the rankings |
| Data health and reports | `data/processed/{dataset_inspection,dataset_compatibility,data_quality_report}.json`, `quarantined_records.csv` and local `reports/`. Missing inputs can yield partial views |
| Earlier evidence cards | `artifacts/ml-research/phase-6-5a-evidence/{sgcc_cases,ceew_cases,ceew_telemetry_gaps}.json` and the four matching `*_validation_predictions.csv` files in `phase-6-4c-baselines/` |
| Reviews | Writable `database/`. A local SQLite file named `investigation_reviews.db` stores demonstration and inspection histories separately |
| Frozen lab | Follow the [archive inventory](../reports/phase_7_9_research_api.md#reproducing-the-view). Restore the exact accepted archive, including development tables and sealed final predictions |
| Electrical readers | `artifacts/electrical-diagnostics/phase-8-2/` through `phase-8-4/` and `phase-9-1/` through `phase-9-2/`. The separate validation study uses `phase-9-3/` |

The optional older Streamlit UI can run with `.\.venv\Scripts\python.exe -B -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501`. Its administration controls can rebuild artifacts. Leave them untouched during verification.

## Troubleshoot and shut down

| Symptom | Check |
|---|---|
| Health is green but the chart is empty | Health tests the API only. Check the journal, meter freshness, device selection and pending diagnostic count. A new report needs a closed window |
| HTTP 401 or 403 on a private route | Re-enter the key after 401. For 403 check that the API had a key at startup, the address is local and there are no forwarded headers or foreign origins |
| HTTP 404, 422 or 503 | Check panel, source, device, ID, filter and cursor. A fresh checkout can return 404 for legacy files and 503 for absent or inconsistent private evidence. Restore the matching archive without changing its hashes |
| Chart remains visible offline | Look for the stale warning. Retry after restoring connectivity. The health badge polls about every ten seconds |
| Broker will not start | Check both binaries, DLLs, Windows temporary-directory permissions and port ownership. Keep the listener on loopback |

1. Clear the operator session, close any private previews and stop Next.js with Ctrl+C.
2. Stop the fleet with Ctrl+C or let the timed run finish. Allow the worker, MQTT clients and child broker to exit. Outstanding writes and skipped time can affect the next run.
3. Stop Uvicorn and any legacy Streamlit process with Ctrl+C. Verify the token cleanup in the API shell with `Test-Path Env:GRIDGUARD_RESEARCH_TOKEN`. Expect `False`.
4. Recheck listeners, including 8501 if used. Back up stopped databases as a consistent set. Keep credentials, logs, archives, browser profiles and case exports outside Git.

## Regression checks

From `frontend/` with Node 24, use the installed TypeScript compiler. Run these before starting Next.js.

```powershell
node --test --test-isolation=none tests/*.test.cjs
npm.cmd run lint -- --max-warnings=0
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run build
npm.cmd audit --prefer-online
```

From the root, use the **provisioned** application and isolated research environments. The application supplies Paho. The research environment uses Python 3.13.9 and the [CPU requirements chain](../requirements-research-7-3b.txt). Keep this historical environment isolated and offline. Review the [security findings](../reports/phase_12_completion.md#security-and-dependencies) before use. It is unnecessary for the API or daily demo. Do not install the historical pins into the application.

```powershell
$app = '.\venv\python.exe'
$research = '.\scratch\phase72-env\Scripts\python.exe'
$modules = Get-ChildItem tests -File -Filter 'test_*.py'
$pattern = '^test_research_phase_7_[234578]'
$normal = @($modules | Where-Object BaseName -NotMatch $pattern | ForEach-Object { "tests.$($_.BaseName)" })
$advanced = @($modules | Where-Object BaseName -Match $pattern | ForEach-Object { "tests.$($_.BaseName)" })
& $app -B -m unittest -v @normal
if ($LASTEXITCODE) { throw 'Application regressions failed' }
$env:NUMBA_CACHE_DIR = Join-Path (Get-Location) 'scratch\phase12-numba'
& $research -B -m unittest -v @advanced
if ($LASTEXITCODE) { throw 'Research regressions failed' }
& $app -B -m tools.verify_archives
if ($LASTEXITCODE) { throw 'Archive verification failed' }
& $research -B -c "from src.detection.research_phase_7_7_frozen import verify; print(len(verify()['files']))"
```

The last two checks require the original private files, including the archived validation manifests. The [verifier](../tools/verify_archives.py) hashes accepted files and checks structural consistency. It never regenerates missing evidence. The version check expects 67 entries. Use an ordinary Git checkout with the committed [.gitattributes](../.gitattributes). Plain source downloads and editors that normalize line endings can break exact byte checks.

The broker integration tests need Mosquitto. For DC host tests supply `g++` with C++11 support and OpenSSL with `req -addext`. Some tests can skip without those tools or local inputs. Check the actual count and skip summary. The full audit used no skips. Avoid the study commands that write directly into an accepted archive.

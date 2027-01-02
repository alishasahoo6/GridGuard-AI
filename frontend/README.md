# GridGuard operator interface

Next.js App Router, React, TypeScript, Tailwind CSS, Recharts and Lucide. The [11 routes](../docs/demo.md#dashboard-checklist) share a navigation shell and dark and light themes. The older Python UI runs separately.

## Run on loopback

Start [FastAPI](../docs/setup.md#start-the-api-and-web-client) on `127.0.0.1:8000`. With Node.js 24 and npm 11, run the following from this directory in another terminal.

```powershell
npm.cmd ci
node --test --test-isolation=none tests/*.test.cjs
npm.cmd run lint -- --max-warnings=0
.\node_modules\.bin\tsc.cmd --noEmit
npm.cmd run build
npm.cmd run start -- --hostname 127.0.0.1 --port 3000
```

Use [the daily simulator](http://127.0.0.1:3000/streaming) with a fresh clone. For local development use `npm.cmd run dev -- --hostname 127.0.0.1 --port 3000` with the production server stopped. Stop either command with Ctrl+C. Check [provisioning](../docs/setup.md#optional-local-inputs) before diagnosing empty panels.

## Data and session handling

- [Navigation](src/lib/navigation.ts) and the [application shell](src/components/layout/AppShell.tsx) define the routes. [ThemeProvider](src/components/layout/ThemeProvider.tsx) controls appearance.
- [Operational requests](src/lib/api.ts) default to loopback. Leave `NEXT_PUBLIC_API_BASE_URL` unset. Several older routes can show private records without a bearer key.
- [Research](src/lib/research.ts) and [virtual telemetry](src/lib/telemetryApi.ts) use direct local reads. The [operator context](src/components/layout/OperatorAuthContext.tsx) keeps access in memory. Never supply an API key through the frontend environment, source, URLs, browser storage or screenshots.
- [Telemetry snapshots](src/lib/useTelemetrySnapshot.ts) distinguish initial unavailability, stale responses and recovery. Preserve observed zero, nulls, device identity and exclusive pagination cursors. See the [API contract](../reports/phase_11_telemetry_contract.md).

Use [the final verification record](../reports/phase_12_completion.md) for current checks and security limitations. Keep profiles, network traces, case views and unreviewed captures local.

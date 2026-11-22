# CS-NIAM Research Terminal

A local analyst workbench for reviewing source-linked nonprofit claims, tracing withheld comparisons and demonstrating scoped partial orders on a fictional portfolio.

## Run

Requirements are Python 3.11 or later, an up-to-date browser, and Node.js for the cross-runtime verification tests. The generated HTML already works offline. Open `frontend/dist/index.html` in a browser and follow **Scenario lab** to the standalone simulation.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe frontend/build.py
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m uvicorn backend.api:app --host 127.0.0.1 --port 8000
```

Open [the local terminal](http://127.0.0.1:8000) or [API documentation](http://127.0.0.1:8000/docs). On macOS or Linux replace the Windows executable path with `.venv/bin/python`. An offline file automatically tries the matching loopback service on port 8000, compares server and local results when connected, and keeps the pinned snapshot usable when it is unavailable. The API serves both built pages at the same origin.

## Decision workflow

1. Find a programme and inspect its five profile views. The public registry covers published claims. All synthetic rows are explicitly labelled.
2. Compare two records and open the gate trace. Public claims remain withheld from ordering. In the scenario lab, the Fieldstone hold remains active unless the analyst explicitly simulates clearance.
3. Run the published arithmetic replay or scenario, then export JSON. Print the Board memo from the evidence desk.
4. Verify the export with `POST /replay/verify` or run the local verifier.

```powershell
.\.venv\Scripts\python.exe -c "import json; from pathlib import Path; from backend.replay import verify_replay; p=Path('demo-package/sample-exports/clean_room_replay_sample.json'); print(verify_replay(json.loads(p.read_text(encoding='utf-8'))))"
```

## API and deployment boundaries

| Route | Use |
| --- | --- |
| `GET /health` | Probe API and replay format version |
| `GET /records?offset=0&limit=50` | Read the public and synthetic catalogue |
| `POST /compare` | Compare registry IDs with named stakeholder weight sets |
| `POST /scenario/evaluate` | Evaluate synthetic IDs with assumed retention and optional simulated clearance |
| `POST /replay/verify` | Verify a versioned replay envelope against recomputation and the shipped snapshot |
| `GET /replay/validation` | Replay two published arithmetic results and one contextual discrepancy |

The API accepts no personal evidence, uploads, writes, customer credentials, or public-data clearance overrides. Use the private demo within its public/synthetic data boundary. Private evidence, SaaS and human-reviewed ratings require the controls in the executive brief. The exact engine supports simultaneous interval bounds under an explicit trusted attestation. The demo API has no authoritative attestation registry and withholds uncertainty-qualified comparisons. Disable file-origin access for a hosted deployment by setting `CS_NIAM_ORIGINS` to explicit trusted origins without `null`. Put hosted instances behind an authenticated, TLS-terminating gateway with request and rate limits. Operational readiness depends on that environment.

Read the three files in [specs](specs/) for the semantic contract and [demo-package](demo-package/) for the pilot offer, benchmark and onboarding process. Public study arithmetic and software parity are separate from model accuracy, inter-reviewer agreement and product demand.

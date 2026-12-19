# AI Server Log Analyzer

A small REST API that finds ERROR/CRITICAL lines in server logs, groups and categorizes them with rules,
and asks an LLM to explain each incident. IPs, emails and tokens are masked before the LLM sees them.

## Endpoints
| Method | Path | Purpose |
|---|---|---|
| POST | `/analyze` | JSON list of log lines (max 1000 lines, 2000 characters each, 1 MB) |
| GET | `/health` | Health check |
| GET | `/metrics` | Prometheus metrics |

## API example
```bash
curl -X POST localhost:8000/analyze -H "Content-Type: application/json" \
  -d '["2026-12-19T10:00:01Z ERROR database connection timeout to 10.0.0.5"]'
```
Response in mock mode:
```json
[{"category": "database", "count": 1, "message": "ERROR database connection timeout to <ip>",
  "explanation": "Mock explanation.", "suggestion": "Mock suggestion."}]
```

## Setup and local run
Needs Python 3.13.
```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest -q
uvicorn app.main:app --no-access-log
```

## Configuration
| Variable | Default | Meaning |
|---|---|---|
| `MOCK_LLM` | `true` | Fixed answers, no network |
| `LLM_BASE_URL` | none | OpenAI-compatible API, e.g. `https://api.groq.com/openai/v1` |
| `LLM_MODEL` | none | e.g. `openai/gpt-oss-20b` |
| `LLM_API_KEY` | none | Secret, never committed |
| `LLM_TIMEOUT` | `10` | Seconds per LLM call |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | none | Where to send traces |

If the LLM fails or times out, incidents are still returned with `explanation` and `suggestion` set to `null`.
Only the 10 most frequent incidents are sent to the LLM.

## Docker
```bash
docker compose up -d --build --wait
bash scripts/smoke_test.sh
```
| Service | URL |
|---|---|
| API | http://localhost:8000 |
| Prometheus | http://localhost:9090 |
| Grafana (dashboard "Log Analyzer") | http://localhost:3000/d/log-analyzer |
| Jaeger | http://localhost:16686 |

Published image: `ghcr.io/idrissoo03/ai-log-analyzer:latest` (pushed on every merge to `main`).

## Kubernetes (kind)
```bash
kind create cluster
docker build -t ghcr.io/idrissoo03/ai-log-analyzer:latest .
kind load docker-image ghcr.io/idrissoo03/ai-log-analyzer:latest
kubectl create secret generic log-analyzer-secret --from-literal=LLM_API_KEY="$LLM_API_KEY"
kubectl apply -f k8s/
kubectl rollout status deployment/log-analyzer
kubectl port-forward service/log-analyzer 8000:8000
```
For a real LLM, set `MOCK_LLM: "false"` in `k8s/configmap.yaml`.

## CI/CD
- **Pull requests** (`ci.yml`): lint, tests, line limit, Semgrep, image build, smoke test, ZAP scan,
  observability evidence.
- **Merge to main** (`deploy.yml`): the same checks, publish the image, deploy to a temporary kind cluster,
  smoke test and ZAP scan against the deployment.

Reports and evidence are saved as workflow artifacts (`sast-report`, `ci-evidence`, `deployed-evidence`).

See [the report](docs/report.md) and [security findings](docs/security-findings.md).

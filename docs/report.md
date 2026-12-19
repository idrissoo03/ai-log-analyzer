# Project report: AI Server Log Analyzer

## Architecture
A client sends log lines to a FastAPI service. Rules (regular expressions) detect ERROR/CRITICAL lines,
group identical ones (ignoring timestamps) and assign a category: database, network, auth, memory or other.
Sensitive values are masked, then each incident goes to an LLM for an explanation and a suggestion. There is
no database: the service is stateless, so it can run as several replicas.

```
client -> /analyze -> validate -> parse -> categorize + mask -> LLM (or mock) -> JSON
                         |
            metrics -> Prometheus -> Grafana      traces -> Jaeger      JSON logs -> stdout
```

Design choices: rules decide what is an incident because they are free, predictable and testable. The LLM
only explains, so its failure never removes results. The LLM is any OpenAI-compatible service (Groq was
chosen), with a mock mode for tests, CI and the demo.

## Tools
Python 3.13, FastAPI, pytest, ruff, Docker, Docker Compose, GitHub Actions, GitHub Container Registry
(used instead of Docker Hub because it needs no extra account or token), Prometheus, Grafana, structlog,
OpenTelemetry, Jaeger, Semgrep, OWASP ZAP, Kubernetes with kind.

## Observability
- **Metrics:** request count, response time, incidents by category, LLM latency and LLM failures.
- **Logs:** one JSON line per request with request ID and trace ID; errors log only the exception type.
  Submitted log content is never written to our logs.
- **Tracing:** a span per request with child spans `parse`, `categorize` and `llm_call`.
- **Dashboard:** provisioned from `monitoring/grafana/dashboards/log-analyzer.json`.

## Security
- Size and type limits on input; rejected input is not echoed back.
- Log content is treated as untrusted: it is sent to the LLM as data, the model has no tools, and the
  category is decided by rules. A hostile line could still produce a misleading explanation.
- Masking is pattern-based and cannot catch every secret format. With a real LLM, masked lines leave the
  machine.
- Non-root container, read-only root filesystem, no Linux capabilities; the API key is a Kubernetes Secret
  created by command.
- SAST with Semgrep and DAST with ZAP: see `security-findings.md`.

## Kubernetes setup
A Deployment with 2 replicas, a ClusterIP Service, a ConfigMap for settings and a Secret for the API key,
with readiness and liveness probes on `/health` and CPU and memory requests and limits. The pipeline
deploys it to a temporary kind cluster; access is through `kubectl port-forward`.

## Results
- Problems found by testing and fixed: shortened IPv6 addresses were not masked, and invalid Unicode caused
  a 500 error that wrote the submitted line into the server log.

- On pull requests, CI built the image, ran the Compose stack, smoke-tested it and confirmed a non-root
  user. 50 tests passed and the application code is 149 lines.
- Semgrep reported no findings. ZAP reported no High or Medium risks; the one Low finding was fixed.
- The first CI run failed because Jaeger 2 no longer serves the old trace search address; fixed.

![Grafana dashboard](evidence/grafana.png)

![Jaeger trace](evidence/jaeger.png)

## Lessons learned
- Lesson 1: merging a PR only changes its target branch.
- Lesson 2: the fix returns only the position and reason of an error, never the input.
- Lesson 3: the trace check now looks for llm_call, but screenshots still need to be looked at.

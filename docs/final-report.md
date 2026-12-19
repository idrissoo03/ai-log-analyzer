# AI Server Log Analyzer: Project Report

**Author:** Idriss Haddad. **Date:** December 2026. **Repository:** github.com/idrissoo03/ai-log-analyzer

## 1. Introduction

Server logs are long and repetitive. During an incident, the useful information is which errors happen, how
often, and what to do about them. This project is a small REST API that takes log lines, finds the errors,
groups identical ones into incidents, gives each a category, and asks a Large Language Model (LLM) for a likely
cause and a fix.

The goal of the course project is to practise DevOps from end to end: version control, automated testing and
delivery, containers, observability, security scanning and Kubernetes. The application is deliberately small,
under 150 lines, so that most of the work is in how it is built, checked and run.

### Scope

In scope: a stateless API, rule-based error detection, LLM explanations with a mock mode, metrics, logs,
traces, security scans, a container image, a CI/CD pipeline and Kubernetes manifests.

Out of scope: a database, user authentication, a web frontend and live log streaming. These were excluded to
keep the service small and easy to explain.

## 2. Architecture

```
            POST /analyze (JSON list of log lines)
                          |
              size limit and validation
                          |
          parse: keep ERROR and CRITICAL lines
                          |
     categorize: group identical errors, mask secrets
                          |
        LLM call per incident (or fixed mock answer)
                          |
   JSON: category, count, message, explanation, suggestion
```

Around the request path, the service produces three kinds of signal: metrics that Prometheus collects and
Grafana draws, one JSON log line per request on standard output, and traces sent to Jaeger.

### Code layout

| File | Responsibility | Lines |
|---|---|---|
| `app/analyzer.py` | Detect, categorize, group and mask | 34 |
| `app/llm.py` | Mock or real LLM call, timeout, fallback | 31 |
| `app/main.py` | Endpoints and input validation | 38 |
| `app/telemetry.py` | Metrics, logs, tracing, body size limit | 46 |

The total is 149 lines. Tests, YAML and configuration are not counted.

### Main design decisions

- **Rules detect, the LLM only explains.** Regular expressions are free, fast, predictable and testable. If the
  LLM is unavailable, the user still gets every incident and its count.
- **No state.** Each request is independent, so several copies of the service can run side by side and any
  one of them can be replaced.
- **Configuration through environment variables.** The same image runs in tests, Compose and Kubernetes.
- **Mock mode by default.** Tests, the pipeline and the demo need no API key and no access to an LLM.

## 3. The API

| Method | Path | Purpose |
|---|---|---|
| POST | `/analyze` | Analyze a list of log lines |
| GET | `/health` | Used by Docker and Kubernetes health checks |
| GET | `/metrics` | Prometheus metrics |

Example request:

```
["2026-12-19T10:00:01Z ERROR database connection timeout to 10.0.0.5",
 "2026-12-19T10:00:07Z ERROR database connection timeout to 10.0.0.5"]
```

Response in mock mode:

```
[{"category": "database", "count": 2,
  "message": "ERROR database connection timeout to <ip>",
  "explanation": "Mock explanation.",
  "suggestion": "Mock suggestion."}]
```

### Input limits

A request may hold at most 1000 lines of 2000 characters and 1 MB in total. A POST without a declared length
is refused. Invalid input returns status 422 with the position and reason, and never the submitted text.

## 4. Analysis

### Detection and grouping

A line is an error if it contains the word `ERROR` or `CRITICAL` in capitals. The leading ISO timestamp is
removed before comparing lines, otherwise two occurrences of the same error would never match.

### Categories

The categories are tested in a fixed order and the first match wins.

| Category | Examples of matched words |
|---|---|
| database | database, db, sql, postgres, redis, deadlock |
| network | connection refused, timeout, dns, socket, unreachable |
| auth | unauthorized, forbidden, login, password, token |
| memory | memory, oom, heap |
| other | anything else |

### Masking

Before a message leaves the service, patterns replace passwords in addresses, bearer tokens, JSON Web Tokens,
common API key formats, `key=value` secrets, email addresses and IPv4 and IPv6 addresses. The patterns limit
how far they can repeat, so a hostile line cannot make the regular expression engine stall. A test checks
this with worst-case input.

### The LLM

Any service with an OpenAI-compatible interface can be used; Groq with the model `openai/gpt-oss-20b` was
chosen. Changing provider means changing three variables: address, model and key. Calls run in parallel, each
with a 10 second timeout. Only the 10 most frequent incidents are explained, to respect rate limits and cost.
Any failure gives `null` for explanation and suggestion, and the request still succeeds.

The real LLM path has been tested against a simulated server, not against the Groq service itself.

### Prompt injection

Log lines are written by whoever can make the system log something, so they are untrusted. The line is sent as
the user message, separate from the instructions, which tell the model never to follow text inside it. The
model has no tools and cannot act. The category and count come from the rules, not from the model. The
remaining risk is a misleading explanation, so the output should be read as a suggestion.

## 5. Tools

| Area | Tool | Why |
|---|---|---|
| API | Python 3.13, FastAPI | Short code with built-in validation |
| Tests and lint | pytest, ruff | Fast and widely used |
| Containers | Docker, Docker Compose | One command starts the whole stack |
| CI/CD | GitHub Actions | Lives next to the code |
| Registry | GitHub Container Registry | No extra account or token needed |
| Metrics | Prometheus, Grafana | Standard pair for metrics and dashboards |
| Logs | structlog | JSON output |
| Tracing | OpenTelemetry, Jaeger | Vendor-neutral instrumentation |
| Security | Semgrep, OWASP ZAP | Static and dynamic analysis |
| Orchestration | Kubernetes with kind | A real cluster that runs in the pipeline |

The course brief accepts "Docker Hub or similar" for the published image.

## 6. GitHub workflow

The work was split into nine issues, one per task, each with its own branch and pull request: API, container,
CI, metrics, logs and tracing, security scans, Kubernetes, deployment and documentation. A classmate reviewed
the first pull request.

Two mistakes happened and were corrected:

- The first task was committed directly to `main`, which left nothing to review. The files were removed from
  `main` in a new commit and added again on a branch, without rewriting history.
- The later pull requests were stacked, each based on the previous branch. They were merged before being
  pointed at `main`, so the work collected in the branches and not in `main`. A further pull request (#19)
  brings it all into `main`.

The lesson for stacked pull requests is to check the target branch before pressing merge.

## 7. CI/CD pipeline

### On every pull request

1. **test:** lint, unit tests and a check that the application stays under 150 lines.
2. **sast:** Semgrep, which fails the job on any finding.
3. **build:** builds the image, starts the Compose stack, runs a smoke test, checks that the container does not
   run as root, scans the running API with ZAP, and saves metrics, logs, screenshots and reports.

### After a merge to main

4. **publish:** pushes the image to the GitHub Container Registry, tagged with the commit and `latest`.
5. **deploy:** creates a temporary kind cluster, creates the Secret by command, applies the manifests, waits
   for the rollout, then runs the smoke test and ZAP against the deployed service.

Third-party actions are pinned to an exact commit, and each job has only the permissions it needs.

**Status at the time of writing:** the pull request stages have run and passed. The publish and deploy stages
are written but have not run yet.

## 8. Containerization

The image is based on `python:3.13-slim`, installs only the runtime packages, copies only the application, and
runs as user 10001. A health check calls `/health`. The `.dockerignore` file lets through only the
requirements file and the application, so secrets and tests cannot end up in the image.

Docker Compose starts four services: the API, Prometheus, Grafana and Jaeger. Ports are bound to the local
machine only. Grafana loads its data source and dashboard from files in the repository.

No Docker installation was available on the development machine, so the image was built and run by the
pipeline.

## 9. Observability

### Metrics

| Metric | Meaning |
|---|---|
| `http_requests_total` | Requests by path and status |
| `http_request_seconds` | Response time |
| `incidents_total` | Incidents by category |
| `llm_seconds` | Time spent on LLM calls |
| `llm_failures_total` | Failed LLM calls |

Unknown paths are counted together as `other`, so a scanner cannot create an unlimited number of series.

![Grafana dashboard with data from a pipeline run](evidence/grafana.png)

The LLM latency in this picture is a few microseconds because the pipeline uses the mock.

### Logs

Each request produces one JSON line with method, path, status, duration, request ID and trace ID. The request
ID is also returned in the `X-Request-ID` response header. Errors record only the type of the exception,
because an exception message can quote the input. Submitted log content is never written.

### Tracing

Each request has one span, with child spans `parse`, `categorize` and one `llm_call` per explained incident.

![One request in Jaeger](evidence/jaeger.png)

## 10. Security

### Measures

- Limits on input size and type, and no echo of rejected input.
- Masking before the LLM call and in the response.
- Non-root container; in Kubernetes a read-only file system, no Linux capabilities, the default seccomp
  profile and no service account token.
- The API key is an environment variable, filled from a Secret created by command. No real key is in Git.
- With a real LLM, masked log lines are sent to an outside service. Masking by pattern cannot catch every
  secret, so sensitive logs should stay in mock mode.

### Static analysis

Semgrep was run with the Python, Dockerfile, Kubernetes and GitHub Actions rule sets and reported no findings.

### Dynamic analysis

OWASP ZAP scanned the running container. There were no High or Medium risks.

| Finding | Risk | Decision |
|---|---|---|
| Cross-Origin-Resource-Policy header missing | Low | Fixed |
| Storable and cacheable content | Informational | Fixed with `no-store` |
| Non-storable content (after the fix) | Informational | Expected |
| Client error response code | Informational | Accepted: ZAP asks for paths that do not exist |

## 11. Kubernetes setup

| Object | Content |
|---|---|
| Deployment | 2 replicas, readiness and liveness probes on `/health` |
| Service | Internal address on port 8000 |
| ConfigMap | Mock switch, LLM address, model and timeout |
| Secret | API key, created with `kubectl create secret` |

Each container requests 50 millicores and 96 MiB and is limited to 500 millicores and 256 MiB. The readiness
probe stops traffic to a pod that cannot answer; the liveness probe restarts a pod that is stuck.

Local access uses `kubectl port-forward service/log-analyzer 8000:8000`. Because the development machine has no
Docker, the service has not yet been deployed or reached locally.

## 12. Testing and problems solved

There are 50 unit and API tests. They cover detection, each category, grouping, masking, input limits, LLM
errors, invalid answers and timeouts, metrics, log format and security headers. The smoke test checks a
running instance from outside.

| Problem | How it was found | Fix |
|---|---|---|
| Shortened IPv6 addresses were not masked | Unit test | Pattern corrected |
| Invalid Unicode caused a 500 and logged the input | Manual request | Errors no longer include input |
| The code grew to 188 lines | Line count | One middleware and shorter code |
| Jaeger 2 returned 404 on the old trace address | Pipeline | Use the new API |
| Jaeger screenshot showed an error page | Reading the evidence | Open one real trace |
| A response header was missing | ZAP | Header added, test added |

## 13. Limitations and future work

- Only `ERROR` and `CRITICAL` in capitals are detected, and only ISO timestamps are removed.
- Errors that differ only by an address stay separate, and can look identical after masking.
- There is no authentication or rate limiting, so the service should not be exposed to the internet.
- The LLM answers are not evaluated for quality.
- Possible next steps: more log formats, a cache for repeated errors, alerts on the metrics and a cloud
  deployment.

## 14. Lessons learned

- Lesson 1: merging a PR only changes its target branch.
- Lesson 2: the fix returns only the position and reason of an error, never the input.
- Lesson 3: the trace check now looks for llm_call, but screenshots still need to be looked at.

## 15. Conclusion

The service does one small job, and around it is a complete delivery chain: issues and pull requests,
automated tests and scans, a container, three kinds of observability and Kubernetes manifests. Running
everything in the pipeline found problems that reading the code had not, which is the main argument for
automating these checks. What remains is to run the publish and deploy stages and to access the service on a
local cluster.

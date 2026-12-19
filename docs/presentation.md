# Presentation outline (10 minutes)

1. **Problem (1 min):** server logs are long; group the errors and explain them.
2. **Architecture (2 min):** rules detect, mask, LLM explains. Why the LLM is not used for detection.
3. **Demo (2 min):** send `samples/logs.json`; show grouping, masking and mock answers.
4. **GitHub and CI/CD (2 min):** issues, pull requests, review, pipeline run, kind deployment.
5. **Observability (1 min):** Grafana dashboard, a JSON log line, a Jaeger trace.
6. **Security (1 min):** Semgrep, ZAP, masking, prompt injection.
7. **Lessons learned (1 min):** yours.

## Likely questions
- **LLM down?** Incidents are still returned, with `null` explanation and suggestion.
- **Why 2 replicas?** The service is stateless, so one pod can fail or be replaced without downtime.
- **Liveness vs readiness?** Liveness restarts a stuck container; readiness stops traffic until it can serve.
- **SAST vs DAST?** SAST reads the code; DAST attacks the running application.
- **Where is the API key?** In an environment variable, from a Kubernetes Secret; never in Git.

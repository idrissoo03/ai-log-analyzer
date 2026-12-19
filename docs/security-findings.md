# Security findings

## SAST: Semgrep
Local run on 2026-12-19 with the `p/python`, `p/dockerfile`, `p/kubernetes` and `p/github-actions` rule sets:
**0 findings** (180 rules, 15 files). CI repeats it on every pull request and fails on any finding.

## DAST: OWASP ZAP
Not run yet. ZAP runs in CI against the container and the kind deployment; the reports are in the
`ci-evidence` and `deployed-evidence` artifacts. Record each finding here with "fixed" or the justification.

## Issues found by our own testing
| Issue | Fix |
|---|---|
| Shortened IPv6 addresses were not masked | Pattern corrected, test added |
| Invalid Unicode caused a 500 and logged the submitted line | Validation errors no longer include input, test added |

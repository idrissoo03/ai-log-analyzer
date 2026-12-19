# Security findings

## SAST: Semgrep
Local run on 2026-12-19 with the `p/python`, `p/dockerfile`, `p/kubernetes` and `p/github-actions` rule sets:
**0 findings** (180 rules, 15 files). CI repeats it on every pull request and fails on any finding.

## DAST: OWASP ZAP
API scan of the running container in CI, 2026-12-19. No High or Medium risk alerts.

| Finding | Risk | Decision |
|---|---|---|
| Cross-Origin-Resource-Policy header missing (90004) | Low | Fixed: `same-origin` on every response |
| Storable and cacheable content (10049) | Informational | Fixed: `Cache-Control: no-store` |
| Non-storable content (rescan after the fix) | Informational | Expected: caused by `no-store` |
| Client error response code (100000) | Informational | Accepted: ZAP requests paths that do not exist, so 404 is correct |

The reports are in the `ci-evidence` artifact. The same scan also runs against the kind deployment
(`deployed-evidence` artifact) after a merge to main.

## Issues found by our own testing
| Issue | Fix |
|---|---|
| Shortened IPv6 addresses were not masked | Pattern corrected, test added |
| Invalid Unicode caused a 500 and logged the submitted line | Validation errors no longer include input, test added |

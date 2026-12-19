#!/usr/bin/env bash
# Usage: scripts/smoke_test.sh [base-url]
set -euo pipefail
url="${1:-http://localhost:8000}"
curl -fsS --retry 30 --retry-delay 2 --retry-all-errors "$url/health"; echo
result=$(curl -fsS -X POST "$url/analyze" -H 'Content-Type: application/json' --data-binary @samples/logs.json)
echo "$result"
grep -q '"category":"database","count":2' <<<"$result"
if grep -qE 'hunter2|alice@example\.com|10\.0\.0\.5' <<<"$result"; then echo "Unmasked data"; exit 1; fi
echo "Smoke test passed"

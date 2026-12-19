#!/usr/bin/env bash
# DAST: OWASP ZAP API scan of a running instance on localhost:8000. Reports go to ./zap
mkdir -p zap && chmod 777 zap
docker run --rm --network host -v "$PWD/zap:/zap/wrk:rw" ghcr.io/zaproxy/zaproxy:stable \
  zap-api-scan.py -t http://localhost:8000/openapi.json -f openapi -J zap.json -r zap.html -I

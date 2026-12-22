# VERIFY.md — worker verification gate

- tests: exit=0 Ran 21 tests in 0.126s  OK
- server start: /usr/bin/python3 -m uvicorn main:app --host 127.0.0.1 --port 36605
- health /api/health: 200 OK
- homepage /: status=200 bytes=15189 title='ContractDiff — OpenAPI 契约变更审查台' (snapshot: verify-homepage.html)
- screenshot: skipped (no headless browser on this machine)
- endpoint POST /api/diff: in OpenAPI ok
- endpoint GET /api/examples: in OpenAPI ok
- endpoint GET /api/health: in OpenAPI ok
- COVERAGE.md: present, 0 incomplete item(s)
- README.md: stale-state markers none

Result: PASS (2026-12-22T02:04:26.479930+00:00)

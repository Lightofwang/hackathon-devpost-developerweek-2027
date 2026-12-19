# VERIFY.md — worker verification gate

- tests: exit=0 Ran 17 tests in 0.117s  OK
- server start: /usr/bin/python3 -m uvicorn main:app --host 127.0.0.1 --port 41689
- health /api/health: 200 OK
- homepage /: status=200 bytes=14785 title='ContractDiff — OpenAPI 契约变更审查台' (snapshot: verify-homepage.html)
- screenshot: skipped (no headless browser on this machine)
- endpoint POST /api/diff: in OpenAPI ok
- endpoint GET /api/examples: in OpenAPI ok
- endpoint GET /api/health: in OpenAPI ok
- COVERAGE.md: present, 0 incomplete item(s)

Result: PASS (2026-12-19T02:04:18.924604+00:00)

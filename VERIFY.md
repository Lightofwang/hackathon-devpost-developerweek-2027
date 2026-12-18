# VERIFY.md — worker verification gate

- tests: exit=0 Ran 14 tests in 0.118s  OK
- server start: /usr/bin/python3 -m uvicorn main:app --host 127.0.0.1 --port 41995
- health /api/health: 200 OK
- homepage /: status=200 bytes=14275 title='ContractDiff — OpenAPI 契约变更审查台' (snapshot: verify-homepage.html)
- screenshot: skipped (no headless browser on this machine)
- endpoint POST /api/diff: 422 ok
- endpoint GET /api/examples: 200 ok
- endpoint GET /api/health: 200 ok
- COVERAGE.md: present, 0 incomplete item(s)

Result: PASS (2026-12-18T07:05:23.071680+00:00)

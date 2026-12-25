# VERIFY.md — worker verification gate

- tests: exit=0 Ran 24 tests in 0.154s  OK
- server start: /usr/bin/python3 -m uvicorn main:app --host 127.0.0.1 --port 60297
- health /api/health: 200 OK
- homepage /: status=200 bytes=31073 title='ContractDiff — OpenAPI 契约变更审查台' (snapshot: verify-homepage.html)
- screenshot: verify-homepage.png (ok)
- screenshot published to docs/screenshot-home.png (hub card)
- endpoint POST /api/diff: in OpenAPI ok
- endpoint GET /api/examples: in OpenAPI ok
- endpoint GET /api/health: in OpenAPI ok
- COVERAGE.md: present, 0 incomplete item(s)
- README.md: stale-state markers none
- README.md: approved-style violations none

Result: PASS (2026-12-25T02:05:08.223840+00:00)

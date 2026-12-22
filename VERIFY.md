# VERIFY.md — worker verification gate

- tests: exit=0 Ran 21 tests in 0.135s  OK
- server start: /usr/bin/python3 -m uvicorn main:app --host 127.0.0.1 --port 32795
- health /api/health: 200 OK
- homepage /: status=200 bytes=15189 title='ContractDiff — OpenAPI 契约变更审查台' (snapshot: verify-homepage.html)
- screenshot: verify-homepage.png (ok)
- screenshot published to docs/screenshot-home.png (hub card)
- COVERAGE.md: present, 0 incomplete item(s)
- README.md: stale-state markers none

Result: PASS (2026-12-22T07:14:29.994280+00:00)

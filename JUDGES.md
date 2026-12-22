# Judges Guide — ContractDiff

## 1. Zero-Install / Quickest Inspection Path

ContractDiff runs **100% locally with zero paid APIs, zero external services, and zero registration**. If you only want to inspect the core logic and verified benchmark results without starting a browser session:

1. Run the controlled experiment benchmark directly:
   ```bash
   python3 experiment.py
   ```
   This compares ContractDiff's semantic engine against two baselines (`Naive Dict + Text Diff` and a stronger `Canonical AST Structural Diff`) on 26 labeled OpenAPI 3.x / JSON Schema v1→v2 pairs and prints exact breaking P/R/F1, kind-match F1, warning F1, false-alarm rate, direction-aware accuracy, SemVer accuracy, exact-case match rate, avg/P95 latency, and known limitations.
2. Run the unit & API integration suite (21 tests):
   ```bash
   python3 -m unittest discover -s tests -p "test_*.py" -v
   ```

## 2. One-Command Local Run (Web UI + REST API)

```bash
pip install -r requirements.txt && python3 -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000` in your browser:
- Click any of the 3 built-in example pills (`订单支付 API`, `用户档案服务`, `Webhook 事件中心`) at the top toolbar — it loads v1/v2 immediately and computes the diff.
- Or paste/upload your own OpenAPI 3.x YAML/JSON or standalone JSON Schema and press `Ctrl+Enter` (`Cmd+Enter` on macOS).
- Inspect the 0–100 risk score badge, filter changes (`Breaking` / `Warning` / `Safe` with live counts or search by path/field/kind), check off or toggle all migration actions, switch endpoints in the Mock JSON panel, and export Markdown/JSON reports.

Health check probe (`run.json` compatible):
```bash
curl -s http://127.0.0.1:8000/api/health
```

## 3. Deep-Dive Path (Key Files & Experiment Verification)

- **[main.py](main.py)**: FastAPI entrypoint serving the SPA (`/`), health check (`GET /api/health`), built-in examples (`GET /api/examples`), and semantic diff + mock endpoint (`POST /api/diff`).
- **[app/diff_engine.py](app/diff_engine.py)**:
  - `parse_spec_text` & `_validate_and_normalize_doc`: YAML/JSON auto-detection, OpenAPI 3.x & standalone JSON Schema normalization, line/column/field error reporting (`SpecParseError`).
  - `resolve_ref` & `_merge_all_of`: cycle-safe local JSON Pointer `$ref` resolution and `allOf` flattening.
  - `_compare_operations` & `_compare_schemas`: direction-aware request vs. response diffing (types, OpenAPI 3.1 nullability, `readOnly`/`writeOnly` shared schemas, `deprecated`, formats, `oneOf`/`anyOf` variants + matched inner diffs, enums, `const`, regex `pattern`, `multipleOf`, `uniqueItems`, `additionalProperties`, numeric/string/array constraints, status codes).
  - `_compute_risk` & `_build_migration`: 0–100 risk scoring, SemVer bump recommendation, and per-change client/compatibility migration guidance.
- **[app/mock_gen.py](app/mock_gen.py)**: Deterministic v2 mock response generator (`generate_mock_responses`, `generate_schema_sample`) resolving `$ref`, `allOf`, `oneOf`/`anyOf`, `enum`, `const`, `format`, `example`, `examples`, `default`, `maxLength`/`multipleOf` bounds, and omitting `writeOnly` fields.
- **[frontend/index.html](frontend/index.html)**, **[frontend/app.js](frontend/app.js)**, **[frontend/style.css](frontend/style.css)**: Dark developer workbench UI with dual editors, error line highlighting, 3-column results console with search filter & checklist toggle-all, and Markdown/JSON export.
- **[experiment.py](experiment.py)**: Controlled benchmark script comparing `baseline_naive_diff` and `baseline_canonical_structural_diff` vs `compute_diff` across 18 labeled cases. Re-run `python3 experiment.py` to reproduce every number in the README.
- **[COVERAGE.md](COVERAGE.md)**: Line-by-line audit against the hackathon spec (`0` partial, `0` missing items).

# Judges Guide — ContractDiff

## 1. Zero-Install / Quickest Inspection Path

ContractDiff runs **100% locally with zero paid APIs, zero external services, and zero registration**. If you only want to inspect the core logic and verified benchmark results without starting a browser session:

1. Run the controlled experiment benchmark directly:
   ```bash
   python3 experiment.py
   ```
   This compares ContractDiff's semantic engine against two baselines (`Naive Dict + Text Diff` and a stronger `Canonical AST Structural Diff`) on 36 labeled OpenAPI 3.x / JSON Schema v1→v2 pairs and prints exact breaking P/R/F1, kind-match F1, warning F1, false-alarm rate, direction-aware accuracy, SemVer accuracy, exact-case match rate, macro-category pass rate, rename-hint detection, avg/P95 latency, and known limitations.
2. Run the unit & API integration suite (24 tests):
   ```bash
   python3 -m unittest discover -s tests -p "test_*.py" -v
   ```

## 2. One-Command Local Run (Web UI + REST API)

```bash
pip install -r requirements.txt && python3 -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000` in your browser:
- Click any of the 3 built-in example scenarios (`订单支付 API`, `用户档案服务`, `Webhook 事件中心`) on the Overview (`#overview`) to preview its risk verdict immediately, or open the Workspace (`#workspace`) to load/edit YAML & JSON specs.
- Or paste/upload your own OpenAPI 3.x YAML/JSON or standalone JSON Schema in `#workspace` and press `Ctrl+Enter` (`Cmd+Enter` on macOS).
- Navigate to Results (`#results`) to inspect the 0–100 risk score badge and endpoint impact strip, filter changes (`Breaking` / `Warning` / `Safe` with live counts, clickable endpoint chips, or search by path/field/kind), view rename hints, check off or toggle all migration actions, switch response/request endpoints in the Mock JSON panel, and export Markdown/JSON reports.

Health check probe (`run.json` compatible):
```bash
curl -s http://127.0.0.1:8000/api/health
```

## 3. Deep-Dive Path (Key Files & Experiment Verification)

- **[main.py](main.py)**: FastAPI entrypoint serving the SPA (`/`), health check (`GET /api/health`), built-in examples (`GET /api/examples`), and semantic diff + mock endpoint (`POST /api/diff`).
- **[app/diff_engine.py](app/diff_engine.py)**:
  - `parse_spec_text` & `_validate_and_normalize_doc`: YAML/JSON auto-detection, OpenAPI 3.x & standalone JSON Schema normalization, line/column/field error reporting (`SpecParseError`).
  - `resolve_ref` & `_merge_all_of`: cycle-safe local JSON Pointer `$ref` resolution and deep recursive `allOf` property/required/conditional merging.
  - `_compare_operations` & `_compare_schemas`: direction-aware request vs. response diffing (types, OpenAPI 3.1 nullability, `readOnly`/`writeOnly` shared schemas, `deprecated`, formats, `oneOf`/`anyOf` variants + matched inner diffs, `discriminator.mapping`, `if`/`then`/`else` and `dependentRequired` conditional rules, typed `additionalProperties` schemas, parameter `style`/`explode` serialization, enums, `const`, regex `pattern`, `multipleOf`, `uniqueItems`, `minProperties`/`maxProperties`, status codes).
  - `_annotate_field_renames` & `_compute_impact_summary`: per-endpoint impact aggregation, camelCase/snake_case rename hints, and contract inventory counts surfaced in `impact`.
  - `_compute_risk` & `_build_migration`: 0–100 risk scoring, SemVer bump recommendation, and per-change client/compatibility migration guidance.
- **[app/mock_gen.py](app/mock_gen.py)**: Deterministic v2 mock response and request generator (`generate_mock_responses`, `generate_schema_sample`) resolving `$ref`, `allOf`, `oneOf`/`anyOf`, `enum`, `const`, `format`, `example`, `examples` (media-level and OAS 3.1 schema-level), `default`, `prefixItems` tuples, `additionalProperties` typed maps, `uniqueItems`, `maxLength`/`multipleOf` bounds, and `writeOnly`/`readOnly` filtering.
- **[frontend/index.html](frontend/index.html)**, **[frontend/app.js](frontend/app.js)**, **[frontend/style.css](frontend/style.css)**: Light editorial three-view UI (`#overview`, `#workspace`, `#results` with `changes` / `migration` / `mock` sub-tabs) featuring inline SVG icons, dark-slate code wells, endpoint impact filter strip, rename hints, error line highlighting, checklist toggle-all, and Markdown/JSON export.
- **[experiment.py](experiment.py)**: Controlled benchmark script comparing `baseline_naive_diff` and `baseline_canonical_structural_diff` vs `compute_diff` across 36 labeled cases. Re-run `python3 experiment.py` to reproduce every number in the README.
- **[COVERAGE.md](COVERAGE.md)**: Line-by-line audit against the hackathon spec (`0` partial, `0` missing items).

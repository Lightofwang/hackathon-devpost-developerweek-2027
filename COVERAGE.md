# Spec Coverage Audit (`COVERAGE.md`)

Audited against `/home/ubuntu/HackathonHub/site/data/specs/devpost-developerweek-2027/spec.md` (and local `SPEC.md`).
All partial gaps uncovered during the initial audit and subsequent improvement rounds have been verified and covered by unit tests in `tests/test_app.py` (24/24 passing). **Final incomplete items: 0 partial, 0 missing.**

## 1. Feature, API & UI Coverage Matrix

| Category | Spec Requirement | Final Status | Implementation Evidence (File / Symbol) |
| :--- | :--- | :---: | :--- |
| **Core Feature 1** | 双版本输入：左右双栏粘贴 YAML / JSON | ✅ | `frontend/index.html` (`#editor-old`, `#editor-new`), `frontend/app.js` (`els.editorOld`, `els.editorNew`), `app/diff_engine.py` (`parse_spec_text`) |
| **Core Feature 1** | 上传文件（YAML / JSON / Schema） | ✅ | `frontend/index.html` (`#file-old`, `#file-new`), `frontend/app.js` (`bindFileUpload`) |
| **Core Feature 1** | 内置三组示例（一键载入 v1/v2） | ✅ | `app/examples.py` (`EXAMPLES`), `main.py` (`get_examples`), `frontend/app.js` (`initExamples`, `loadExample`) |
| **Core Feature 2** | 语义 Diff 引擎：路径 / 方法 / 参数 / 请求体 / 响应 / 字段类型对比（含 `$ref` / `allOf` / `oneOf` / `anyOf`） | ✅ | `app/diff_engine.py` (`compute_diff`, `_compare_operations`, `_compare_response_content`, `_compare_schemas`, `_merge_all_of`, `resolve_ref`, `_variant_signature`) |
| **Core Feature 2** | 分类规则：`breaking`（删路径、删必填字段、类型收窄、必填新增、变体移除、约束收紧） | ✅ | `app/diff_engine.py` (`compute_diff`, `_compare_schemas`, `_compare_operations`, `BREAKING_WEIGHTS`) |
| **Core Feature 2** | 分类规则：`warning`（枚举删值、状态码变化、响应放宽/格式移除） | ✅ | `app/diff_engine.py` (`_compare_schemas`, `_compare_operations`) |
| **Core Feature 2** | 分类规则：`safe`（新增可选字段、新路径、请求放宽） | ✅ | `app/diff_engine.py` (`compute_diff`, `_compare_schemas`, `_compare_operations`) |
| **Core Feature 3** | 风险评分：0–100 风险分与红/黄/绿徽章 | ✅ | `app/diff_engine.py` (`_compute_risk`), `frontend/app.js` (`updateHeaderTelemetry`), `frontend/style.css` (`.risk-high`, `.risk-medium`, `.risk-low`) |
| **Core Feature 4** | 迁移清单：可勾选迁移动作（客户端改法、兼容策略、SemVer bump） | ✅ | `app/diff_engine.py` (`_build_migration`), `frontend/app.js` (`renderMigrationChecklist`, `updateChecklistCounter`) |
| **Core Feature 5** | Mock 响应：按新版 schema / example / examples 生成示例 JSON 并一键复制 | ✅ | `app/mock_gen.py` (`generate_mock_responses`, `generate_schema_sample`), `frontend/app.js` (`renderMockPreview`, `drawSelectedMock`, `copyWithFeedback`, `#btn-copy-mock`) |
| **Core Feature 6** | 报告导出：Markdown / JSON 导出与 PR 报告复制 | ✅ | `frontend/app.js` (`buildMarkdownReport`, `downloadFile`, `#btn-export-md`, `#btn-copy-md`, `#btn-export-json`) |
| **REST API** | `POST /api/diff` (`{old, new, format}` -> `{risk_score, summary, changes, mock}`) | ✅ | `main.py` (`DiffRequest`, `run_diff`) |
| **REST API** | `GET /api/examples`（返回内置示例对列表） | ✅ | `main.py` (`get_examples`), `app/examples.py` (`EXAMPLES`) |
| **REST API** | `GET /api/health`（健康检查） | ✅ | `main.py` (`health_check`), `run.json` (`health_url: "/api/health"`) |
| **Frontend UI** | 顶部标题 + 风险徽章 | ✅ | `frontend/index.html` (`.topbar`, `#risk-badge`, `#risk-score`) |
| **Frontend UI** | 中部左右双编辑器 + 中央「开始对比」+ `Ctrl+Enter` 快捷键 | ✅ | `frontend/index.html` (`.editors-workspace`, `#btn-run-diff`), `frontend/app.js` (`keydown` listener) |
| **Frontend UI** | 下方三栏结果：变更列表（等级过滤）、迁移清单、Mock 预览；深色主题 | ✅ | `frontend/index.html` (`.results-grid`, `.filter-tabs`, `#changes-container`, `#migration-container`, `#mock-container`), `frontend/style.css` (`--bg-canvas: #0c0f14`) |
| **Non-Functional** | 本地零付费运行 (`pip install -r requirements.txt && uvicorn main:app --port 8000`) | ✅ | `requirements.txt`, `main.py`, `run.json` |
| **Non-Functional** | 解析失败定位到行/字段的友好错误，不白屏 | ✅ | `app/diff_engine.py` (`SpecParseError`, `_validate_and_normalize_doc`, `_find_field_line`), `frontend/app.js` (`showError`, `focusEditorLine`, `resetResultsUI`) |
| **Non-Functional** | 单元测试覆盖 diff 分类规则与 mock 生成 | ✅ | `tests/test_app.py` (`TestDiffEngineRules`, `TestMockGenerator`, `TestInvalidInputAndAPI`, `TestExtendedSemanticRules`) |
| **Non-Functional** | 根目录含 MIT `LICENSE`、`run.json`、`README.md` | ✅ | `LICENSE`, `run.json`, `README.md` |

## 2. Initial Audit Gaps Found & Fixed

During the strict audit, five partial gaps were identified and fixed before finalizing this checklist:

1. **Non-mapping path/operation crash (`app/diff_engine.py`)**: `_validate_and_normalize_doc` only checked that top-level `paths` was a dict; non-dict path items (`paths: { /users: 123 }`) or operations (`get: 456`) caused a `TypeError` (HTTP 500) in `compute_diff`. Fixed by validating `components`, each `paths[path_key]`, and each `HTTP_METHODS` entry with `SpecParseError` and `_find_field_line` (`test_non_mapping_path_or_operation_returns_400_with_location`).
2. **Unimplemented `oneOf` / `anyOf` comparison (`app/diff_engine.py`)**: `variant_removed` existed in `BREAKING_WEIGHTS` and `_build_migration`, yet `_compare_schemas` did not compare `oneOf`/`anyOf` variant lists. Fixed via `_variant_signature` and polymorphic variant diffing (`test_oneof_variant_removed_is_breaking`).
3. **Newly added request constraints missed (`app/diff_engine.py`)**: `_compare_schemas` only compared `minLength`/`maxLength`/`minimum`/`maximum`/`minItems`/`maxItems` when present in both specs, missing constraints newly added in v2 requests. Fixed (`test_newly_added_request_constraint_is_breaking`).
4. **Mixed 2xx + non-2xx status code changes & response `format` removal (`app/diff_engine.py`)**: When a 2xx code changed (`200 -> 201`) in the same operation as a non-2xx removal (`404`), the non-2xx change was skipped; also response `format` removal produced no warning. Fixed (`test_mixed_2xx_and_non_2xx_status_changes_and_examples_mock`).
5. **OpenAPI `examples` map & UI error-state stale buttons (`app/mock_gen.py`, `frontend/app.js`)**: Added `media["examples"]` fallback in `generate_mock_responses`; added `resetResultsUI()` in `frontend/app.js` so stale risk badges and export/mock buttons are cleared/disabled on parse errors, plus a `document.execCommand("copy")` fallback in `copyWithFeedback()`.

## 3. Improvement Round Deepening & Coverage Additions

1. **Richer OpenAPI 3.x / JSON Schema constraints (`app/diff_engine.py`, `tests/test_app.py`)**: Added detection for regex `pattern`, `additionalProperties: false`, `uniqueItems: true`, `multipleOf`, `exclusiveMinimum`/`exclusiveMaximum` (boolean & numeric), `const`, and `deprecated: true` on operations/parameters/properties (`test_pattern_additional_properties_unique_items_and_multiple_of`, `test_oneof_matched_variant_inner_change_and_deprecated_warning`).
2. **Directionality & Polymorphic Variant Deepening (`app/diff_engine.py`, `app/mock_gen.py`)**: Added `readOnly`/`writeOnly` direction shielding on shared schemas, recursive inner-schema diffing across matched `oneOf`/`anyOf` variants, deep property merging in `_merge_all_of`, and `writeOnly` filtering + `const`/`maxLength`/`multipleOf` awareness in `generate_schema_sample` (`test_readonly_writeonly_and_mock_respects_writeonly_const_maxlen`).
3. **Workbench UX & Error Handling Polish (`frontend/index.html`, `frontend/app.js`, `frontend/style.css`)**: Added live counts on risk filter tabs, path/field/kind search filter (`#change-search`), checklist select-all/reset (`#btn-toggle-all-migrations`), `media_type` display in mock header, active example pill reset on user edits, and skeleton clearing on network errors.

## 4. Improvement Round Record — 2026-12-22

### Features Added / Expanded
1. **Path Template Matching & Parameter Rename Pairing (`app/diff_engine.py`)**: Normalized unique 1-to-1 `{param}` path templates (`/orders/{orderId}` → `/orders/{order_id}`) emit `path_param_renamed` (`breaking`) and pair positional path parameters so inner operation/response changes are still analyzed instead of being dropped behind `path_removed` + `path_added`.
2. **OpenAPI Security & Response Header Diffing (`app/diff_engine.py`)**: Added `_compare_security` (operation-level overrides + top-level `security` inheritance, OR-of-AND auth branches, OAuth scope narrowing, and safe alternative auth additions) and `_compare_response_headers` (case-insensitive header removal/addition/requiredness/schema diffs).
3. **Structural `oneOf`/`anyOf` `$ref` Rename Equivalence & Schema Bounds (`app/diff_engine.py`)**: Added `_structural_variant_signature` to pair renamed `$ref` union variants without false breaking alarms; added `minProperties`/`maxProperties` request tightening and response upper-bound widening (`constraint_widened` warning).
4. **Mock Request/Header Synthesis & Workbench UI (`app/mock_gen.py`, `frontend/index.html`, `frontend/app.js`, `frontend/style.css`)**: `generate_mock_responses` now synthesizes `headers`, `request_sample` (omitting `readOnly`), `additionalProperties` typed entries, and distinct `uniqueItems` elements; UI adds a Response/Request mock tab switcher, response headers strip, and endpoint-summary table in PR Markdown exports. Covered by 4 new unit tests in `tests/test_app.py` (17 → 21 tests, 21/21 passing).

### Controlled Experiment Changes (`experiment.py`)
- **Dataset & Metric Expansion**: Expanded benchmark from **18 → 26** labeled OpenAPI 3.x / JSON Schema v1→v2 pairs (+8 cases covering security/scope changes, path template renaming, `oneOf` `$ref` rename equivalence, response headers, response constraint widening, `minProperties`/`maxProperties`, and a second limitation probe), and added **Exact-Case Match**, **Breaking Kind-Match F1** (for ContractDiff), and **P95 Latency (ms)**.
- **Before (2026-12-19, 18 pairs) → After (2026-12-22, 26 pairs)**:
  - **Baseline-1 (Naive+Text)**: Breaking P/R/F1 `56.5%/65.0%/60.5%` → `56.2%/64.3%/60.0%`; Warning F1 `0.0%` → `0.0%`; False-Alarm `100.0% (7/7)` → `90.0% (9/10)`; Dir-Aware `16.7% (1/6)` → `11.1% (1/9)`; SemVer `44.4% (8/18)` → `50.0% (13/26)`; Exact-Case `26.9% (7/26)`; Avg/P95 Latency `3.461 / 8.648 ms`.
  - **Baseline-2 (Canonical AST)**: Breaking P/R/F1 `66.7%/100.0%/80.0%` → `63.2%/85.7%/72.7%`; Warning F1 `80.0%` → `72.7%`; False-Alarm `85.7% (6/7)` → `80.0% (8/10)`; Dir-Aware `33.3% (2/6)` → `22.2% (2/9)`; SemVer `66.7% (12/18)` → `57.7% (15/26)`; Exact-Case `46.2% (12/26)`; Avg/P95 Latency `3.254 / 7.280 ms`.
  - **ContractDiff (Semantic)**: Breaking P/R/F1 `100.0%/95.0%/97.4%` → `100.0%/92.9%/96.3%` (**Kind-Match F1: `96.3%`**); Warning F1 `100.0%` → `100.0%`; False-Alarm `0.0% (0/7)` → `0.0% (0/10)`; Dir-Aware `100.0% (6/6)` → `100.0% (9/9)`; SemVer `94.4% (17/18)` → `92.3% (24/26)`; Exact-Case `92.3% (24/26)`; Avg/P95 Latency `1.022 ms` → `0.763 / 7.256 ms`.

### Failures & Costs Disclosed
- **Known Failures (2/28 breaking changes missed)**: (1) `external_file_ref_limitation` (`$ref: ./common/address_v2.yaml#/Address`) because external filesystem/HTTP `$ref` resolution is intentionally disabled for offline safety; (2) `conditional_if_then_else_limitation` (`if`/`then`/`else` JSON Schema subschemas) because conditional schema evaluation is not yet implemented.
- **API & Compute Cost**: **$0.00** external API cost (100% local CPU execution).

## 5. Design Rewrite Record — 2026-12-22

Following owner review of the previous dense single-page dark screenshot (`docs/screenshot-home.png`), the frontend was rewritten using the `design-taste-frontend` guidelines without modifying backend APIs, diff logic, mock generation, or test assertions.

### Architecture & View Split
- **Commit 1 (`f4b181e`) — Multi-View Restructure**: Split the single crammed page into a persistent minimal top navigation shell (`#overview`, `#workspace`, `#results`, `#results/changes`, `#results/migration`, `#results/mock`) with three single-job views:
  1. **Overview (`#view-overview`)**: Leads with a concrete engineer + release-moment narrative (`林致远`, Thursday 17:40 before merging `Checkout Orders API v2.0.0`), an elevated focal **Risk Verdict Sheet** (`88/100`, SemVer `MAJOR`, risk meter, clickable severity counts, and top 3 critical changes), a hairline scenario switcher for all 3 built-in examples, and a quiet benchmark proof strip below the fold (`96.3%` Breaking F1, `0.0%` false-alarm rate, `$0.00` API cost).
  2. **Workspace (`#view-workspace`)**: Dedicated dual-editor canvas with horizontal `开始对比` + `Ctrl+Enter` action, example pills, format selector, v1/v2 swap, file uploads, inline parse-error line highlighting, and dirty/status footer.
  3. **Results (`#view-results`)**: Verdict summary bar with Markdown/PR/JSON exports, plus three full-width single-focus sub-tabs (`语义变更清单`, `迁移检查表`, `Mock 示例`).
- **Icons & Anti-Emoji Audit**: Verified zero emojis in `frontend/index.html`, `frontend/app.js`, and `frontend/style.css`; all UI icons use inline SVGs with one consistent stroke style (`viewBox="0 0 24 24"`, `fill="none"`, `stroke="currentColor"`, `stroke-width="1.75"`, round caps/joins).
- **Bug Fixed During Rewrite**: Fixed a selector collision where `.mock-mode-tab` previously shared `.filter-tab`, causing `updateFilterTabLabels()` to overwrite the Mock response/request toggle labels with `全部 (8)`. Scoped change filters to `.change-filter-tab` and mock toggles to `.mock-mode-tab`.

### Visual Polish & Headless Screenshot Verification
- **Light Editorial Design System (`frontend/style.css`)**: Cool slate neutral palette (`#f6f7f9` canvas, `#ffffff` elevated sheet, `#121721` off-black ink), single calibrated steel-blue accent (`#1b5f8c`, zero purple/neon), semantic severities (`#b42318` / `#94550f` / `#146a44`), and dark-slate code wells (`#141923`) reserved exclusively for contract editors and Mock JSON output. Typography scaled to `16px` body, `14px` code/controls, and `12px` minimum label size with `Outfit` + `JetBrains Mono` and system CJK fallbacks.
- **Headless Chromium Verification (`1280x900` & `390x844`)**: Captured and visually inspected `#overview`, `#workspace`, `#results/changes`, `#results/migration`, `#results/mock`, and mobile `#overview`. Fixes applied after inspecting the screenshots:
  - Eliminated a stray vertical scrollbar stub next to the Results sub-nav tabs (replaced `overflow-x: auto` + negative margin with `inset` bottom shadow indicator on desktop).
  - Kept `#overview` Risk Verdict Sheet completely unclipped above the `900px` fold, aligned the risk pill on the header row, placed `Checkout Orders API · v1.4.0 → v2.0.0` cleanly on one line, pushed `.proof-strip` below the fold (`margin-top: 96px`), and stripped redundant `YAML · ` / `JSON · ` prefixes from scenario subtitles.
  - Prevented initial `0%`/partial paint on the risk meter by enabling CSS transitions only after first hydration (`meter-animated`).
  - Added dark custom scrollbars inside code editors and Mock JSON viewer, removed uppercase transform on `#results-spec-title`, tuned `.workspace-shell` height so both full editors and footer fit inside `1280x900`, and balanced the mobile headline to eliminate orphan characters.
  - Updated `docs/screenshot-home.png` with the final `1280x900` `#overview` capture.

### Verification
- Full test suite passed (`python3 -m unittest discover -s tests -p "test_*.py" -v`: 21/21 OK).
- Backend files (`main.py`, `app/`, `tests/`, `experiment.py`) remain untouched.

## 6. Improvement Round Record — 2026-12-25

### Features Added / Expanded
1. **Conditional Schemas & OpenAPI Wire Contracts (`app/diff_engine.py`)**: Implemented `if`/`then`/`else` conditional requirement & branch diffing (collecting multiple conditional rules inside `allOf`), `dependentRequired` / Draft-07 `dependencies` symmetric request/response checks, `discriminator.propertyName`/`mapping` removal detection, typed `additionalProperties` dict schema recursion, `propertyNames` request narrowing, and query/header/path parameter `style`/`explode` serialization change detection (`param_serialization_changed`).
2. **Deep `allOf` Merge, Endpoint Impact Aggregation & Rename Hints (`app/diff_engine.py`)**: Fixed shallow nested property overwriting in `_merge_all_of` so duplicate nested `properties` and `required` merge recursively; added `_annotate_field_renames` (`exact_style` camelCase/snake_case matching + conservative `>= 0.78` similarity hints wired into `migration.client_action`) and `_compute_impact_summary` returning top-level `impact` (`endpoints_affected`, `breaking_endpoints`, per-endpoint severity breakdown, `detected_renames`, `contract_stats`).
3. **OAS 3.1 Mock Edge Cases (`app/mock_gen.py`)**: Added schema-level `examples` list support and `prefixItems` tuple array sample generation.
4. **Unit Test Coverage (`tests/test_app.py`)**: Added 3 new tests covering `if`/`then`/`else` + `dependentRequired`, `style`/`explode` + `additionalProperties` + `discriminator` + `impact`, and deep `allOf` merge + rename hints + OAS 3.1 `prefixItems`/`examples` mock generation (**21 → 24 tests, 24/24 passing**).

### Controlled Experiment Changes (`experiment.py`)
- **Dataset & Metric Expansion**: Expanded benchmark from **26 → 36** labeled OpenAPI 3.x / JSON Schema v1→v2 pairs (+10 cases covering `if`/`then`, `if`/`else`, `dependentRequired` req/resp & safe response guarantees, `style`/`explode` serialization, typed `additionalProperties` narrowing, `discriminator.mapping` removal, nested `allOf` property-merge equivalence, camelCase→snake_case field rename detection, and 2 honest limitation probes: `not` negation and regex semantic equivalence). Added **Macro-Category Exact Rate** and **Rename-Hint Detection**.
- **Before (2026-12-22, 26 pairs) → After (2026-12-25, 36 pairs)**:
  - **Baseline-1 (Naive+Text)**: Breaking P/R/F1 `56.2%/64.3%/60.0%` → `61.0%/67.6%/64.1%`; Warning F1 `0.0%` → `0.0%`; False-Alarm `90.0% (9/10)` → `84.6% (11/13)`; Dir-Aware `11.1% (1/9)` → `23.1% (3/13)`; SemVer `50.0% (13/26)` → `55.6% (20/36)`; Exact-Case `26.9% (7/26)` → `36.1% (13/36)`; Macro-Category `47.8%`; Avg/P95 Latency `3.461 / 8.648 ms` → `3.273 / 7.043 ms`.
  - **Baseline-2 (Canonical AST)**: Breaking P/R/F1 `63.2%/85.7%/72.7%` → `65.2%/81.1%/72.3%`; Warning F1 `72.7%` → `72.7%`; False-Alarm `80.0% (8/10)` → `76.9% (10/13)`; Dir-Aware `22.2% (2/9)` → `23.1% (3/13)`; SemVer `57.7% (15/26)` → `58.3% (21/36)`; Exact-Case `46.2% (12/26)` → `47.2% (17/36)`; Macro-Category `51.7%`; Avg/P95 Latency `3.254 / 7.280 ms` → `3.133 / 7.062 ms`.
  - **ContractDiff (Semantic)**: Breaking P/R/F1 `100.0%/92.9%/96.3%` → `97.2%/94.6%/95.9%` (**Kind-Match F1: `95.9%`**); Warning F1 `100.0%` → `100.0%`; False-Alarm `0.0% (0/10)` → `7.7% (1/13)`; Dir-Aware `100.0% (9/9)` → `100.0% (13/13)`; SemVer `92.3% (24/26)` → `91.7% (33/36)`; Exact-Case `92.3% (24/26)` → `91.7% (33/36)`; Macro-Category `93.3%`; Rename-Hint Detection `1/1`; Avg/P95 Latency `0.763 / 7.256 ms` → `0.606 / 7.165 ms`.

### Failures & Costs Disclosed
- **Missed Breaking Changes (2/37)**: (1) `external_file_ref_limitation` (`$ref: ./common/address_v2.yaml#/Address`), because external filesystem/HTTP `$ref` fetches remain disabled for offline safety; (2) `json_schema_not_negation_limitation` (`not: {enum: ["admin", "root"]}`), because JSON Schema negation constraints are not yet evaluated. (`conditional_if_then_else_limitation` from 2026-12-22 is now resolved.)
- **False Positive Disclosed (1/13 non-breaking)**: `regex_semantic_equiv_limitation` (`^[a-z]+$` → `^[a-z]{1,}$`), because literal pattern string comparison does not prove regex AST equivalence.
- **API & Compute Cost**: **$0.00** external API cost (100% local CPU execution).

### Design & Screenshot Verification Fixes (2026-12-25)
- Preserved the owner-approved light editorial three-view design (`#overview`, `#workspace`, `#results`, `#results/changes`, `#results/migration`, `#results/mock`) and zero-emoji inline-SVG icon system.
- **Defect 1 Fixed — Skeleton `docs/screenshot-home.png`**: The previous published screenshot had been captured before async `/api/examples` and `/api/diff` hydrated (`等待对比` / `-- / 100` / grey bars). Re-captured all 6 viewports (`1280x900` across all views + `390x844` mobile) with `--virtual-time-budget=8000` and published the hydrated `88 / 100` verdict sheet to `docs/screenshot-home.png`.
- **Defect 2 Fixed — Cramped Migration Spacing & Orphan Wrap**: Fixed missing trailing spaces after `(body.amount)` / `(body.idempotency_key)` / `(response.201.amount)` in `_build_migration` (`app/diff_engine.py`) and added `text-wrap: pretty` to `.migration-text`, eliminating the `求。` orphan wrap visible in `results-migration.png`.
- **Defect 3 Fixed — Monospace Chinese Header Title**: Removed `mono` from `#results-spec-title` so Chinese titles render cleanly in `Outfit` while keeping only spec metadata/version numbers in `JetBrains Mono`; added clean mobile reset for `.results-impact-meta`.
- **Targeted Feature Surface Additions**: Added a quiet hairline clickable **受影响端点** strip in `#panel-changes`, subtle inline **疑似字段重命名** hint rows (zero emoji, inline SVG arrow), PR Markdown rename section, and updated `#overview` proof-strip metrics (`95.9%` Breaking F1, `7.7%` 误报率 `1/13`, `$0.00` API cost) to match `experiment.py`.

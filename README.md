# ContractDiff — OpenAPI 契约变更审查台

> DeveloperWeek 2027 Hackathon 参赛项目（独立仓库：`https://github.com/Lightofwang/hackathon-devpost-developerweek-2027`）。

ContractDiff 面向 API 开发者与平台团队：粘贴或上传两版 OpenAPI 3.x / JSON Schema，在本地解析并对比，自动生成 Breaking Change 报告、非破坏性变更清单、可勾选迁移检查表、SemVer 升级建议与新版 Mock 响应示例。**零付费 API、零注册、打开即用。**

## Controlled Experiment Results (`experiment.py`)

| System | Breaking P / R / F1 | Warning F1 | Safe/Cosmetic False-Alarm | Direction-Aware | SemVer Accuracy | Exact-Case Match | Avg / P95 Latency | API Cost |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline-1** (Naive Dict + Text Diff) | 56.2% / 64.3% / 60.0% | 0.0% | 90.0% (9/10) | 11.1% (1/9) | 50.0% (13/26) | 26.9% (7/26) | 3.461 / 8.648 ms | $0.00 |
| **Baseline-2** (Canonical AST Structural Diff) | 63.2% / 85.7% / 72.7% | 72.7% | 80.0% (8/10) | 22.2% (2/9) | 57.7% (15/26) | 46.2% (12/26) | 3.254 / 7.280 ms | $0.00 |
| **ContractDiff** (Semantic Engine) | **100.0% / 92.9% / 96.3%** | **100.0%** | **0.0% (0/10)** | **100.0% (9/9)** | **92.3% (24/26)** | **92.3% (24/26)** | **0.763 / 7.256 ms** | **$0.00** |

**Method Note & Honest Disclosure:** `python3 experiment.py` evaluates all three approaches on the exact same 26 labeled OpenAPI 3.x / JSON Schema v1→v2 pairs (covering the 3 built-in examples, YAML↔JSON reformatting, `$ref` target renames, `allOf` flattening equivalence, `oneOf` variant removal, inner-variant changes & `$ref` rename equivalence, path template `{param}` renaming, OpenAPI `security` & OAuth scope diffs, response header diffs, response upper-bound widening, `readOnly`/`writeOnly` shared schemas, OpenAPI 3.1 `type: ["string","null"]` and `const`, `pattern`/`multipleOf`/`uniqueItems`/`additionalProperties`/`minProperties`/`maxProperties` constraints, `deprecated` warnings, and directionality flips). ContractDiff also achieves **96.3%** Breaking Kind-Match F1 (exact breaking `kind` multiset match). All runs execute locally on CPU (`$0.00` external API cost). **Known failures disclosed:** ContractDiff missed 2/28 breaking changes (`external_file_ref_limitation`, where `$ref` points to `./common/address_v2.yaml#/Address`, and `conditional_if_then_else_limitation`, where JSON Schema uses `if`/`then`/`else` conditional requirements) because local parsing intentionally does not perform filesystem/HTTP `$ref` fetches or conditional branch evaluation.

## 核心能力

- **双版本输入**：左右双栏编辑器支持 YAML / JSON 粘贴或文件上传，内置 3 组真实 API 演进示例一键载入。
- **语义 Diff 引擎**：逐项解析路径模板（含 `{param}` 重命名配对）、HTTP 方法、鉴权策略（OpenAPI `security` 与 OAuth Scope）、参数、RequestBody、Response（含响应头与上限放宽告警）及字段类型（含 `$ref` / `allOf` / `oneOf` / `anyOf` 结构等价配对与内部递归对比、`readOnly`/`writeOnly` 方向隔离、`pattern`/`multipleOf`/`uniqueItems`/`additionalProperties`/`minProperties`/`maxProperties`/`const`/`deprecated`、OpenAPI 3.1 可空类型数组），精准分类为 `breaking`、`warning`、`safe`。
- **0–100 风险评分与徽章**：结合破坏性变更数量与影响面计算风险分，呈现高/中/低风险徽章与 SemVer 建议。
- **可勾选迁移检查表**：为每条 `breaking` / `warning` 变更生成客户端改法与兼容策略，支持按路径/字段搜索过滤与一键全选/重置。
- **Mock 响应与请求示例生成**：依据新版 Schema 自动合成响应 JSON（含响应头示例）与请求体 Payload 示例（自动在响应过滤 `writeOnly`、在请求过滤 `readOnly`，支持 `example` / `examples` / `const` / `default` / `enum` / `format` / `additionalProperties` / `uniqueItems` / `maxLength` / `multipleOf`），支持端点/视图切换与一键复制。
- **PR 报告导出**：支持一键下载或复制带端点影响汇总表的 Markdown / JSON 审查报告。

## 本地快速启动

```bash
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```

启动后访问 `http://127.0.0.1:8000` 即可使用，快捷键 `Ctrl+Enter` / `Cmd+Enter` 触发对比。更多评委验证指引见 [JUDGES.md](JUDGES.md)，规范覆盖审计见 [COVERAGE.md](COVERAGE.md)。

## REST API

- `GET /api/health` — 健康检查
- `GET /api/examples` — 获取内置 3 组示例对
- `POST /api/diff` — 提交 `{old, new, format}` 返回 `{risk_score, risk_level, recommended_semver, summary, changes, mock}`

## 运行测试与实验

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
python3 experiment.py
```

## License

MIT License — 详见 [LICENSE](LICENSE)。

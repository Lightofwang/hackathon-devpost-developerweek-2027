# ContractDiff — OpenAPI 契约变更审查台

> DeveloperWeek 2027 Hackathon 参赛项目（独立仓库：`https://github.com/Lightofwang/hackathon-devpost-developerweek-2027`）。

ContractDiff 面向 API 开发者与平台团队：粘贴或上传两版 OpenAPI 3.x / JSON Schema，在本地解析并对比，自动生成 Breaking Change 报告、非破坏性变更清单、可勾选迁移检查表、SemVer 升级建议与新版 Mock 响应示例。**零付费 API、零注册、打开即用。**

## Controlled Experiment Results (`experiment.py`)

| System | Breaking P / R / F1 | Warning F1 | Safe/Cosmetic False-Alarm | Direction-Aware | SemVer Accuracy | Avg Latency | API Cost |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline-1** (Naive Dict + Text Diff) | 56.5% / 65.0% / 60.5% | 0.0% | 100.0% (7/7) | 16.7% (1/6) | 44.4% (8/18) | 5.581 ms | $0.00 |
| **Baseline-2** (Canonical AST Structural Diff) | 66.7% / 100.0% / 80.0% | 80.0% | 85.7% (6/7) | 33.3% (2/6) | 66.7% (12/18) | 3.801 ms | $0.00 |
| **ContractDiff** (Semantic Engine) | **100.0% / 95.0% / 97.4%** | **100.0%** | **0.0% (0/7)** | **100.0% (6/6)** | **94.4% (17/18)** | **1.012 ms** | **$0.00** |

**Method Note & Honest Disclosure:** `python3 experiment.py` evaluates all three approaches on the exact same 18 labeled OpenAPI 3.x / JSON Schema v1→v2 pairs (covering the 3 built-in examples, YAML↔JSON reformatting, `$ref` target renames, `allOf` flattening equivalence, `oneOf` variant removal and inner-variant changes, `readOnly`/`writeOnly` shared schemas, OpenAPI 3.1 `type: ["string","null"]` and `const`, `pattern`/`multipleOf`/`uniqueItems`/`additionalProperties` constraints, `deprecated` warnings, and directionality flips). All runs execute locally on CPU (`$0.00` external API cost). **Known failure disclosed:** ContractDiff missed 1/20 breaking changes (`external_file_ref_limitation`, where a schema `$ref` points to an external file `./common/address_v2.yaml#/Address`) because local parsing intentionally does not perform filesystem or HTTP `$ref` fetches.

## 核心能力

- **双版本输入**：左右双栏编辑器支持 YAML / JSON 粘贴或文件上传，内置 3 组真实 API 演进示例一键载入。
- **语义 Diff 引擎**：逐项解析路径、HTTP 方法、参数、RequestBody、Response 与字段类型（含 `$ref` / `allOf` / `oneOf` / `anyOf` 变体内部递归对比、`readOnly`/`writeOnly` 方向隔离、`pattern`/`multipleOf`/`uniqueItems`/`additionalProperties`/`const`/`deprecated`、OpenAPI 3.1 可空类型数组），精准分类为 `breaking`、`warning`、`safe`。
- **0–100 风险评分与徽章**：结合破坏性变更数量与影响面计算风险分，呈现高/中/低风险徽章与 SemVer 建议。
- **可勾选迁移检查表**：为每条 `breaking` / `warning` 变更生成客户端改法与兼容策略，支持按路径/字段搜索过滤与一键全选/重置。
- **Mock 响应生成**：依据新版 Schema 自动合成示例 JSON（支持 `example` / `examples` / `const` / `default` / `enum` / `format`、`maxLength`/`multipleOf` 约束与自动过滤 `writeOnly` 字段），支持端点切换与一键复制。
- **PR 报告导出**：支持一键下载或复制 Markdown / JSON 审查报告。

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

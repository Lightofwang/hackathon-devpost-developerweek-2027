# ContractDiff — OpenAPI 契约变更审查台

> DeveloperWeek 2027 Hackathon 参赛项目（独立仓库：`https://github.com/Lightofwang/hackathon-devpost-developerweek-2027`）。

ContractDiff 面向 API 开发者与平台团队：粘贴或上传两版 OpenAPI 3.x / JSON Schema，在本地解析并对比，自动生成 Breaking Change 报告、非破坏性变更清单、可勾选迁移检查表、SemVer 升级建议与新版 Mock 响应示例。**零付费 API、零注册、打开即用。**

## 核心能力

- **双版本输入**：左右双栏编辑器支持 YAML / JSON 粘贴或文件上传，内置 3 组真实 API 演进示例一键载入。
- **语义 Diff 引擎**：逐项解析路径、HTTP 方法、参数、RequestBody、Response 与字段类型（含 `$ref` / `allOf` / 嵌套对象 / 数组），精准分类为 `breaking`、`warning`、`safe`。
- **0–100 风险评分与徽章**：结合破坏性变更数量与影响面计算风险分，呈现高/中/低风险徽章与 SemVer 建议。
- **可勾选迁移检查表**：为每条 `breaking` / `warning` 变更生成客户端改法与兼容策略。
- **Mock 响应生成**：依据新版 Schema 自动合成示例 JSON，支持端点切换与一键复制。
- **PR 报告导出**：支持一键下载或复制 Markdown / JSON 审查报告。

## 本地快速启动

```bash
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```

或通过 HackathonHub 启动器一键拉起：

```bash
python scripts/run_project.py start devpost-developerweek-2027
```

启动后访问 `http://127.0.0.1:8000` 即可使用，快捷键 `Ctrl+Enter` / `Cmd+Enter` 触发对比。

## REST API

- `GET /api/health` — 健康检查
- `GET /api/examples` — 获取内置 3 组示例对
- `POST /api/diff` — 提交 `{old, new, format}` 返回 `{risk_score, risk_level, recommended_semver, summary, changes, mock}`

## 运行自动化测试

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

## License

MIT License — 详见 [LICENSE](LICENSE)。

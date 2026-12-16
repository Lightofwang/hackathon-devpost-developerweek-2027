# ContractDiff — OpenAPI 契约变更审查台

## 项目概述
ContractDiff 面向 API 开发者与平台团队：粘贴或上传两版 OpenAPI 3.x / JSON Schema，系统在本地解析并对比，自动生成 breaking change 报告、非破坏性变更清单、迁移检查表和 mock 响应示例。零付费 API、零注册、打开即用，代码位于独立仓库根目录 `https://github.com/Lightofwang/hackathon-devpost-developerweek-2027`。

## 核心功能
1. **双版本输入**：左右双栏粘贴 YAML/JSON，或上传文件；内置三组示例（一键载入 v1/v2）。
2. **语义 Diff 引擎**：按路径/方法/参数/请求体/响应/字段类型逐项对比，分类为 breaking（删路径、删必填字段、类型收窄、必填新增）、warning（枚举删值、状态码变化）、safe（新增可选字段、新路径）。
3. **风险评分**：按 breaking 数量与影响面给出 0–100 风险分与红黄绿徽章。
4. **迁移清单**：为每条 breaking change 生成可勾选的迁移动作（客户端改法、兼容策略、版本建议 semver bump）。
5. **Mock 响应**：按新版 schema 生成示例 JSON 响应，一键复制。
6. **报告导出**：Markdown / JSON 导出，可贴进 PR 描述。

## REST API
- `POST /api/diff`：body `{old: string, new: string, format: "auto"|"yaml"|"json"}` → `{risk_score, summary:{breaking,warning,safe}, changes:[{level,path,method,kind,detail,migration}], mock:{...}}`
- `GET /api/examples`：返回内置示例对列表
- `GET /api/health`：健康检查

## 前端布局
顶部标题 + 风险徽章；中部左右双编辑器 + 中央「开始对比」；下方三栏结果：变更列表（按等级过滤）、迁移清单、Mock 预览。深色开发者主题，键盘快捷键 Ctrl+Enter 运行。

## 非功能约束
- 本地零付费运行：`pip install -r requirements.txt && uvicorn main:app --port 8000`
- 解析失败给出定位到行/字段的友好错误，不白屏
- 单元测试覆盖 diff 分类规则与 mock 生成，全部通过才发布
- 根目录含 MIT LICENSE、run.json、README

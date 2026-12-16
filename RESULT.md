# ContractDiff — 交付报告 (RESULT)

## 1. 构建内容 (What Was Built)

在 `projects/devpost-developerweek-2027/` 目录下完成了 **ContractDiff — OpenAPI 契约变更审查台** 全栈应用，完全本地零付费 API 运行：

### 后端 (`FastAPI` + `PyYAML`)
- [main.py](main.py)：FastAPI 应用入口，托管前端单页并提供 REST API：
  - `GET /api/health`：返回服务健康状态（供 `run.json` 探针检测）。
  - `GET /api/examples`：返回 3 组内置 OpenAPI 3.x 示例对。
  - `POST /api/diff`：接收 `{old, new, format}`，执行语义解析与差异对比，返回 `{risk_score, risk_level, recommended_semver, detected_formats, summary, changes, mock}`；语法/契约校验失败时返回 HTTP 400 及定位信息 `{error, side, line, column, field}`。
- [app/diff_engine.py](app/diff_engine.py)：OpenAPI 3.x（YAML/JSON）及独立 JSON Schema 解析器与语义对比引擎，支持 `$ref` 循环安全解析、`allOf` 合并、路径/方法/参数/请求体/响应/字段类型/枚举/状态码逐项对比，分类为 `breaking`、`warning`、`safe`，并计算 0–100 风险评分与每条变更的客户端迁移建议及兼容策略。
- [app/mock_gen.py](app/mock_gen.py)：根据新版 OpenAPI 2xx 响应 Schema（支持 `$ref`、`enum`、`format`、`example`、`default`、嵌套对象与数组）确定性合成 JSON Mock 响应。
- [app/examples.py](app/examples.py)：内置 3 组真实 API 演进示例（订单支付 API YAML 高风险、用户档案 API JSON 混合变更、Webhook 事件 API YAML 零破坏性演进）。

### 前端 (`frontend/`)
- [frontend/index.html](frontend/index.html)、[frontend/style.css](frontend/style.css)、[frontend/app.js](frontend/app.js)：
  - 顶部遥测栏：标题、红/黄/绿风险徽章与 0–100 分数、Breaking/Warning/Safe 计数、SemVer 建议、Markdown / PR 报告复制 / JSON 导出。
  - 中部编辑区：3 组示例一键载入、`auto`/`yaml`/`json` 格式切换、v1/v2 对调、双栏编辑器（支持文件上传与行定位错误高亮）、中央「开始对比」按钮与 `Ctrl+Enter` / `Cmd+Enter` 快捷键。
  - 下方三栏工作台：变更列表（All / Breaking / Warning / Safe 过滤）、可勾选迁移检查表（实时完成进度）、新版 Mock 响应预览（支持端点切换与一键复制 JSON）。

### 项目工程文件
- [requirements.txt](requirements.txt)：`fastapi`, `uvicorn`, `pyyaml`, `httpx`
- [run.json](run.json)：标准启动契约（`uvicorn main:app --host {host} --port {port}`，健康检查 `/api/health`）
- [LICENSE](LICENSE)：MIT 开源协议
- [README.md](README.md)：项目说明与运行文档

## 2. `design-taste-frontend` Skill 应用说明

在开发前端界面前已完整阅读 `design-taste-frontend` skill（`SKILL.md`），并在界面设计中落实以下规范：
- **色彩克制与去模板化**：采用 Zinc/Charcoal 深色基调（`#0c0f14` / `#12161f` / `#171c27`，禁用纯 `#000000`），避免紫色渐变与外发光阴影；仅使用单一低饱和度交互主色 `#3898d4`，语义红/黄/绿仅用于风险徽章与变更等级标识。
- **排版与数据密度**：禁用 `Inter` 与衬线字体，采用 `Outfit` + `JetBrains Mono` 搭配，并对风险分、计数与行号启用 `tabular-nums`。
- **结构与反卡片滥用**：底部工作台采用非对称分数网格（`1.35fr 1.15fr 0.95fr`），通过 `1px` 细线分隔数据区而非堆砌圆角浮雕卡片；窄屏（`<= 1100px` / `<= 820px`）自动折叠为单列布局。
- **禁止 Emoji 与完整交互态**：界面全部采用内联矢量 SVG 图标（零 Emoji）；提供骨架屏 Shimmer 加载态、引导性空状态、精准定位到编辑侧与行号的错误提示条、按钮按压缩放反馈（`scale(0.98)`）以及 `prefers-reduced-motion` 无障碍支持。

## 3. 运行方式 (How to Run)

方式一：直接本地运行
```bash
cd projects/devpost-developerweek-2027
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```

方式二：使用 HackathonHub 启动器
```bash
python3 scripts/run_project.py start devpost-developerweek-2027
```

启动后访问 `http://127.0.0.1:8000`。

## 4. 测试与验证结果 (Test Results)

1. **项目单元测试 (`python3 -m unittest discover tests -v`)**：
   - 10/10 用例全部通过（耗时 0.110s），覆盖：删路径=breaking、新增可选字段=safe、类型收窄/变更=breaking、枚举删值/状态码变更=warning、独立 JSON Schema 对比、`$ref`/数组/枚举/format Mock 生成、非法 JSON/YAML 行号定位报错、空输入与非 OpenAPI 报错、3 组内置示例全流程 API 调用。
2. **隔离环境验证 (`python3 scripts/run_project.py test devpost-developerweek-2027`)**：
   - 自动创建 `.venv` 并安装 `requirements.txt`，10/10 用例全部通过（耗时 0.100s）。
3. **`run.json` 一键启动与健康检查验证 (`python3 scripts/run_project.py start devpost-developerweek-2027 --port 8015`)**：
   - `GET /api/health` 返回 HTTP 200 `{"status":"ok","service":"ContractDiff","version":"1.0.0"}`。
   - `GET /` 返回 HTTP 200，正常托管单页应用。

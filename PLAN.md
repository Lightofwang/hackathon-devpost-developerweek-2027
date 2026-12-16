# ContractDiff 实施计划

EC2 worker 将项目发布到独立仓库 `https://github.com/Lightofwang/hackathon-devpost-developerweek-2027`，根目录含 MIT LICENSE 与 run.json；HackathonHub 仅作队列，不提交项目源码。

## Phase 1 后端
- FastAPI 应用：`main.py`、`app/diff_engine.py`（OpenAPI 解析与语义对比）、`app/mock_gen.py`（schema → 示例 JSON）、`app/examples.py`（三组内置示例）
- 实现 `POST /api/diff`、`GET /api/examples`、`GET /api/health`
- 检查点：curl 用示例对调用 /api/diff，breaking/warning/safe 分类正确

## Phase 2 前端
- 原生 HTML/CSS/JS 单页：双编辑器、风险徽章、变更过滤、迁移清单勾选、Mock 复制、报告导出
- 先读 design-taste-frontend skill 再写前端，RESULT.md 记录应用情况
- 检查点：浏览器打开首页，载入示例一键出报告，全流程无报错

## Phase 3 测试与验证
- unittest 覆盖：删路径=breaking、新增可选字段=safe、类型变化、枚举删值=warning、mock 生成、非法输入错误处理
- 全部测试通过后写 RESULT.md（构建内容、运行方式、测试结果）
- 检查点：`python3 -m unittest discover tests` 全绿，run.json 一键启动可达 health_url

# CLAUDE.md

本仓库是「Word 稿件 → 结构化 XML」的一天竖切 demo，用于全栈 / Agent 岗位展示。

## 先读

- `SPEC.md`：范围、架构、节点契约、验收标准。**不要擅自扩大范围。**
- `README.md`：启动、API、评测、已知限制。

## 目录

- `agent/manuscript_agent/`：Python sidecar，6 个 step；`cli.py` 是统一入口
- `agent/tests/`：pytest，当前 17 个用例
- `backend/src/main/java/com/example/manuscriptagent/`：Spring Boot 编排
- `backend/src/main/resources/static/index.html`：单页前端，无构建步骤
- `fixtures/truth/`：标准答案 JSON，**不得 AI 生成或修改**
- `fixtures/make_fixtures.py`：truth → docx
- `eval/run_eval.py`：mock / llm 两种评测模式

## 常用命令

```bash
# Python 测试
PYTHONPATH=agent .venv/Scripts/python.exe -m pytest agent/tests -q

# mock 评测
.venv/Scripts/python.exe -X utf8 eval/run_eval.py --mode mock

# 真实 LLM 评测（需要 .env）
.venv/Scripts/python.exe -X utf8 eval/run_eval.py --mode llm

# 后端打包
cd backend
export JAVA_HOME=/d/project/5project/manuscript-agent/tools/jdk-21.0.13.1+2
sh mvnw -q -DskipTests package

# 启动（8080 被占用时换 18080）
java -jar target/manuscript-agent-0.0.1-SNAPSHOT.jar --server.port=18080

# 无 API key 的 mock 全链路
cd backend
AGENT_MOCK_FILE=fixtures/truth/fixture_01_simple.json \
  java -jar target/manuscript-agent-0.0.1-SNAPSHOT.jar --server.port=18080
```

## 硬约束

- **绝不提交 `.env` 或任何密钥**。仓库只保留 `.env.example`。不要在日志、测试快照、README 中写入真实 key。
- 不要修改 `fixtures/truth/` 来让测试通过；gold 与 docx 同源生成，改 truth 会破坏“按构造正确”的前提。
- 不要为了 demo 引入 LangChain、消息队列、React 构建链或额外数据库；一天竖切范围已经定好。
- 前端是原生 HTML/CSS/JS，保持无构建步骤；所有模型返回内容必须经 `escapeHtml` 后再插入 DOM。
- Python 侧不依赖 Spring Boot，可单独跑；新增 step 时必须同时更新 `cli.py`、`JobService.NODE_NAMES`、前端 `NODE_LABELS`。
- 节点间只通过文件契约通信；不要从 Java 直接 import Python，也不要在 Python 里访问 H2。

## 节点契约

```
python -X utf8 -m manuscript_agent --step <step> \
  --input <in.json> --output <out.json> [--parsed <parsed.json>] [--mock-file <truth.json>]
```

- 退出码：`0` 成功；`2` 业务校验失败；`1` 异常
- 必须写 `<step>.meta.json`，字段至少包含 `step, ok, duration_ms`；Spring Boot 会读取
- `validate` / `proofread` 必须传 `--parsed`，否则 argparse 直接报错

## 代码风格

- 标识符英文，注释解释“为什么”，尤其是 OMML、表格去重、参考文献编号归一化这类非显然逻辑
- Python 用 `from __future__ import annotations`、类型标注、Pydantic v2
- Java 用构造器注入；`JobService` 内保持节点顺序与文件命名一致
- 修改校验规则时补对应 pytest；修改 XML 映射时补 `test_to_xml.py`
- 不写大段无关注释；不重构与当前任务无关的代码

## 当前状态（2026-12-01）

- 6 节点 mock 全链路已通过 Spring Boot API 验证
- 17 个 pytest 通过；mock 评测 3/3
- 真实 DeepSeek 抽取已验证：`--mode llm` 3/3，Spring Boot 真实链路 6 节点成功，Job 可转 `REVIEWED`
- `.env` 已在本机配置并被 gitignore；`.env.example` 只保留占位符
- 3 份构造样本字段指标均为 1.00，但样本小且规整，不要当成通用准确率
- 本机 8080 被 Windows 服务占用，演示用 18080

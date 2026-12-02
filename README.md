# Manuscript Agent

![Java](https://img.shields.io/badge/Java-21-1f5a4a)
![Python](https://img.shields.io/badge/Python-3.13-1f5a4a)
[![License: MIT](https://img.shields.io/badge/License-MIT-b23a22.svg)](LICENSE)

Word 稿件 → 结构化题录 JSON → JATS 子集 XML 的可观测工作流。

**Spring Boot 负责任务编排、存储与 API，Python 负责 docx 解析、LLM 抽取、规则校验与 XML 生成，前端提供上传、工作流时间线、字段复核和 XML 下载。**

> 设计范围与取舍见 [SPEC.md](SPEC.md)。当前版本聚焦一条完整链路，而不是做完整排版系统。

## 核心能力

- 上传 `.docx`，异步跑 6 个节点：`parse → chunk → extract → validate → proofread → to_xml`
- 每个节点有独立状态、耗时、meta 和日志，前端轮询展示
- LLM 输出经过 Pydantic schema + 业务规则校验，失败自动带错误信息重试（最多 3 次）
- 规则校对参考文献重复、编号断档、缺年份、DOI 格式、OMML 公式
- 生成带 JATS 1.3 命名空间的 XML 子集，输出前做 well-formed 检查
- 人工复核：`SUCCEEDED → REVIEWED`

## 界面

启动后打开 <http://localhost:18080/?v=20261202-8>。页面标题为「Word 稿件转 XML」：左侧是上传与任务档案，可以直接把 `.docx` 拖进上传区，松开后自动开始处理；右侧用三个 tab 展示六节点时间线、抽取字段、校对问题与 XML 预览。任务完成后可下载 XML 或标记“确认无误”。

![抽取结果：标题、作者、单位、摘要、关键词和置信度](docs/screenshots/overview.png)

| 六节点工作流 | 规则校对与 JATS XML |
| --- | --- |
| ![六节点工作流](docs/screenshots/workflow.png) | ![规则校对与 JATS XML](docs/screenshots/proofread.png) |

## 架构

```mermaid
flowchart LR
  UI[静态前端<br/>index.html / app.css / app.js] -->|multipart / polling| API[Spring Boot 4.2<br/>JobController]
  API --> DB[(H2 file DB<br/>job / node_run)]
  API --> SVC[JobService<br/>线程池 + 顺序编排]
  SVC -->|ProcessBuilder| PY[Python sidecar<br/>python -m manuscript_agent]
  PY --> P1[parse] --> P2[chunk] --> P3[extract] --> P4[validate] --> P5[proofread] --> P6[to_xml]
  P3 -.->|OpenAI 兼容| LLM[DeepSeek API]
  SVC -->|meta / log / result| API
```

**为什么拆成 Spring Boot + Python**：Java 侧负责 API、文件处理、数据存储和前后端联调；文档解析、LLM 调用、XML 处理在 Python 更顺手。两侧用 CLI + 文件契约解耦，当前规模不需要引入队列或微服务，失败也能精确定位到节点。

## 快速开始

### 0. 环境

- JDK 21+
- Python 3.10+（开发环境 3.13）
- 网络能访问 Maven / PyPI（国内可用 TUNA、阿里云镜像）

### 1. Python 依赖与样本

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
# source .venv/bin/activate

pip install -r agent/requirements.txt
python fixtures/make_fixtures.py
```

生成 3 份 docx 到 `fixtures/generated/`：

- `fixture_01_simple.docx`：常规结构
- `fixture_02_edge.docx`：投稿信干扰、表格题名/作者、上标、OMML 公式、英文 References
- `fixture_03_refs.docx`：表格作者、`7 参考文献`、重复引用、编号断档

### 2. 配置 LLM（二选一）

**A. 真实抽取（推荐，用于真实指标）**

```bash
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY
```

`.env` 已被 `.gitignore` 忽略，不要提交。

**B. Mock 模式（没有 key 也能跑通全链路）**

启动后端时指定一个标准答案 JSON：

```bash
# Git Bash
AGENT_MOCK_FILE=fixtures/truth/fixture_01_simple.json sh mvnw spring-boot:run
```

Mock 模式会跳过真实 LLM，但仍跑 parse / chunk / validate / proofread / to_xml。上传时请使用对应的 `fixture_01_simple.docx`。

### 3. 启动

```bash
cd backend
export JAVA_HOME=/path/to/jdk-21   # Windows Git Bash 示例
sh mvnw spring-boot:run
```

打开 <http://localhost:8080>。如果 8080 被占用：

```bash
sh mvnw spring-boot:run -Dspring-boot.run.arguments=--server.port=18080
```

或先打包再运行：

```bash
sh mvnw -DskipTests package
java -jar target/manuscript-agent-0.0.1-SNAPSHOT.jar --server.port=18080
```

## 命令行单独跑

Python 侧不依赖 Spring Boot，可逐节点调试：

```bash
export PYTHONPATH=agent
PY=.venv/Scripts/python.exe   # macOS/Linux: .venv/bin/python

$PY -X utf8 -m manuscript_agent --step parse \
  --input fixtures/generated/fixture_01_simple.docx --output work/parsed.json

$PY -X utf8 -m manuscript_agent --step chunk \
  --input work/parsed.json --output work/chunks.json

$PY -X utf8 -m manuscript_agent --step extract \
  --input work/chunks.json --output work/extracted.json \
  --mock-file fixtures/truth/fixture_01_simple.json   # 或删掉此行走真实 API

$PY -X utf8 -m manuscript_agent --step validate \
  --input work/extracted.json --output work/validated.json --parsed work/parsed.json

$PY -X utf8 -m manuscript_agent --step proofread \
  --input work/validated.json --output work/issues.json --parsed work/parsed.json

$PY -X utf8 -m manuscript_agent --step to_xml \
  --input work/validated.json --output work/article.xml
```

每个节点额外写 `<step>.meta.json`；退出码 `0` 成功、`2` 业务校验失败、`1` 异常。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/jobs` | multipart `file`，仅 `.docx`，≤20 MB |
| GET | `/api/jobs` | 任务列表 |
| GET | `/api/jobs/{id}` | 任务 + 节点 + 抽取结果 + 校对问题 |
| GET | `/api/jobs/{id}/result` | validated JSON |
| GET | `/api/jobs/{id}/issues` | 校对问题 JSON |
| GET | `/api/jobs/{id}/xml` | XML |
| GET | `/api/jobs/{id}/logs/{node}` | 节点日志 |
| POST | `/api/jobs/{id}/confirm` | 标记人工复核完成 |

示例：

```bash
curl -F "file=@fixtures/generated/fixture_01_simple.docx" http://localhost:8080/api/jobs
curl http://localhost:8080/api/jobs
curl http://localhost:8080/api/jobs/<id>/xml
```

## 测试与评测

```bash
# 17 个 pytest 用例：解析、分块、校验、校对、XML、CLI 全链路
PYTHONPATH=agent .venv/Scripts/python.exe -m pytest agent/tests -q

# mock 评测：验证链路（指标恒为 1.0，不代表模型质量）
.venv/Scripts/python.exe -X utf8 eval/run_eval.py --mode mock

# 真实 LLM 评测：需要 .env 中的 DEEPSEEK_API_KEY
.venv/Scripts/python.exe -X utf8 eval/run_eval.py --mode llm
```

报告写到 `eval/out/eval_report.json` 和 `eval/out/eval_report.md`，包含逐样本字段指标、校验问题、校对问题、耗时和 token 用量。

### 当前实测（2026-12-01）

- `pytest`：17 passed
- mock 全链路：3/3 样本成功，6 节点全部 `SUCCEEDED`
- 真实 DeepSeek 评测：3/3 成功，`deepseek-chat`，每份 1 次调用，约 1.9k–2.1k tokens
- 真实字段指标：title / authors / affiliations / abstract / keywords / references 均为 1.00，XML 均 well-formed
- `fixture_01_simple`：parse 16 段；validate 0 error；proofread 0 issue；真实 XML 4088 bytes（mock 4272 bytes）
- `fixture_02_edge`：检出 `FORMULA_DETECTED`（info）
- `fixture_03_refs`：检出 `REF_DUPLICATE` 与 `REF_NUMBERING_GAP`（warning）
- Spring Boot 真实链路：6 节点全部 `SUCCEEDED`，Job 可转 `REVIEWED`；extract 节点约 6.2 秒
- mock 全链路约 8 秒（每个节点启动一个 Python 进程）；真实评测单份约 3–4 秒（不含 Spring Boot 进程启动）

> 注意：3 份样本都是构造数据，字段文本较规整；1.00 只说明这三份样本上抽取结果与 gold 一致，**不能外推成通用准确率**。

详细报告：[docs/EVAL.md](docs/EVAL.md)。人工验收步骤（含外部浏览器打不开的排查）：[docs/MANUAL_TEST.md](docs/MANUAL_TEST.md)。

## 设计取舍

- **文件契约而不是函数调用**：Java 和 Python 通过 JSON 文件 + 退出码通信，节点可单独运行、可替换、日志天然落盘。
- **schema + 业务规则双层校验**：Pydantic 保证结构，validator 保证期刊语义（作者-单位引用、source_map 不越界等）；错误会回填提示词重试。
- **source_map 可追溯**：模型必须给出字段对应的段落 index，校验时与 parsed.json 对齐，降低“看起来对但来源不明”的风险。
- **人工复核不可省**：LLM 抽取不是 100% 可靠，前端保留确认按钮，把工具定位为“人机协同”而不是“全自动”。
- **JATS 子集而非全量**：优先保证核心题录与参考文献映射正确、XML well-formed；不做 DTD 全量校验。
- **没有引入 LangChain**：直接调用 OpenAI 兼容接口，工作流和重试逻辑保持透明，便于逐节点调试和定位问题。

## 已知限制

- 单机内存线程池（2 线程），重启不恢复 RUNNING 任务
- 无鉴权、无速率限制、无审计；H2 仅适合本机演示
- 正文分节、图表、脚注、交叉引用未处理
- 公式仅检测 OMML 并提示，不转 MathML/LaTeX
- 评测样本为 3 份构造数据，gold 与 docx 同源；真实期刊排版差异更大
- 提示词 v1，未做系统化调优；LLM 输出仍有随机性
- 公开论文样本、JATS DTD 校验、任务重跑、队列化是后续方向

## 目录

```
agent/        Python 解析 / 抽取 / 校验 / 校对 / XML + pytest
backend/      Spring Boot 4.2 API、H2、静态前端
fixtures/     truth JSON、docx 生成脚本、生成样本
eval/         评测脚本与报告
docs/         真实评测、人工验收清单
SPEC.md       范围、架构、节点契约、验收标准
CLAUDE.md     仓库协作约定
```

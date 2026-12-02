# manuscript-agent 设计说明（一天竖切版）

> 目标：为「期刊排版系统 / Agent 方向」全栈实习岗位做一个可运行、可演示、可讲清楚的竖切 demo。
> 原则：**一条真实链路跑通，比堆十个半成品模块更重要。**

## 1. 要解决的问题

期刊编辑部收到作者投稿的 Word 稿件后，需要把题名、作者、单位、摘要、关键词、参考文献等题录信息录入排版系统，并转换成结构化 XML。人工录入慢、格式不统一、参考文献容易漏改。

本项目把这条流程拆成 6 个可观测的工作流节点，由 Spring Boot 统一编排，Python 负责文档解析与 LLM 抽取，前端提供上传、运行轨迹、字段复核、校对问题和 XML 下载。

## 2. 范围

### 做

- 上传 `.docx`，创建异步任务，持久化任务与节点状态
- 6 节点工作流：`parse → chunk → extract → validate → proofread → to_xml`
- 解析正文段落与表格内段落，保留样式、加粗、字号、OMML 公式标记
- 用 DeepSeek（OpenAI 兼容接口）抽取题录 JSON，带 schema 校验失败重试
- 业务规则校验：作者-单位引用、关键词数量、摘要长度、DOI/日期格式、source_map 越界
- 规则校对：参考文献重复、编号断档、缺年份、DOI 格式、公式提示
- 生成 JATS 1.3 命名空间的 XML 子集，输出前做 well-formed 检查
- Spring Boot REST API + H2 文件库 + 静态单页前端
- 人工复核按钮：`SUCCEEDED → REVIEWED`
- 3 份构造样本 + mock 评测 + pytest 测试

### 不做（明确砍掉，避免一天做不完）

- 正文分节、图表、脚注、交叉引用
- 公式转换（只检测 OMML 并提示，不转 MathML/LaTeX）
- PDF / LaTeX 输入
- 用户体系、权限、多租户
- 分布式任务队列、失败自动重跑、断点续跑
- 生产级 JATS 校验（只保证 well-formed + 核心字段映射）
- 大规模真实稿件评测（当前 3 份构造样本；公开论文样本可后续追加）

## 3. 架构

```
浏览器（static/index.html）
        │  multipart / JSON / polling
        ▼
Spring Boot 4.2（Java 21）
  ├─ JobController        上传、列表、详情、结果、日志、确认
  ├─ JobService           建任务、线程池、顺序调 Python、写节点状态
  ├─ H2 file DB           manuscript_job / node_run
  └─ ProcessBuilder       python -m manuscript_agent --step ...
        │  stdin/stdout 文件契约
        ▼
Python 3.13 sidecar
  ├─ parser.py      docx → paragraphs + stats
  ├─ chunker.py     front / references 分块
  ├─ extractor.py   DeepSeek → Extraction JSON（最多 3 次）
  ├─ validator.py   schema + 业务规则
  ├─ proofreader.py 规则校对
  └─ to_xml.py      JATS 子集 XML
```

### 为什么是 Spring Boot + Python sidecar

- 岗位 JD 明确要求 Java/Spring Boot API、文件处理、数据存储、前后端联调；Spring Boot 负责这些“平台”职责。
- 文档解析、LLM 调用、XML 处理在 Python 生态更顺手；用 CLI + 文件契约把两侧解耦，避免一天内引入消息队列或微服务。
- 每个节点是独立进程，失败可定位到具体节点和日志；后续替换成队列/容器也容易。

### 任务与节点状态

- Job：`QUEUED → RUNNING → SUCCEEDED / FAILED → REVIEWED`
- NodeRun：`PENDING → RUNNING → SUCCEEDED / FAILED`
- 任一节点非 0 退出，Job 立即 `FAILED`，后续节点保持 `PENDING`
- 每个节点有 `<node>.log` 与 `<node>.meta.json`，前端可查看

## 4. 目录

```
manuscript-agent/
├── SPEC.md
├── README.md
├── CLAUDE.md
├── .env.example
├── agent/
│   ├── requirements.txt
│   ├── manuscript_agent/
│   │   ├── __main__.py      # python -m manuscript_agent
│   │   ├── cli.py           # 6 个 step 的命令行入口 + meta 输出
│   │   ├── parser.py
│   │   ├── chunker.py
│   │   ├── extractor.py
│   │   ├── prompts.py
│   │   ├── schema.py
│   │   ├── validator.py
│   │   ├── proofreader.py
│   │   └── to_xml.py
│   └── tests/               # pytest：17 个用例
├── backend/                 # Spring Boot 4.2 / Java 21 / Maven Wrapper
│   └── src/main/
│       ├── java/com/example/manuscriptagent/
│       │   ├── entity/      # Job, NodeRun
│       │   ├── repository/
│       │   ├── service/     # JobService 编排
│       │   └── web/         # JobController, ApiExceptionHandler
│       └── resources/
│           ├── application.properties
│           └── static/index.html
├── fixtures/
│   ├── truth/               # 3 份标准答案 JSON（按构造生成，不 AI 修改）
│   ├── make_fixtures.py     # truth → docx
│   └── generated/           # 生成的 docx
└── eval/
    ├── run_eval.py          # mock / llm 两种模式
    └── out/                 # 报告（gitignore）
```

## 5. 节点契约

所有节点统一：

```
python -X utf8 -m manuscript_agent --step <step> \
  --input <in.json> --output <out.json> [--parsed <parsed.json>] [--mock-file <truth.json>]
```

退出码：`0` 成功；`2` 业务校验失败（如 validate 有 error、extract 失败）；`1` 异常。
每次运行额外写 `<step>.meta.json`，供 Spring Boot 读取耗时、统计和错误。

### parse

- 按 body 子节点顺序遍历段落和表格；表格单元格按底层 `tc` 去重（合并单元格会重复出现）
- 输出：`source, core, paragraphs[], stats`
- 段落字段：`index, text, style, is_bold, font_size, alignment, has_formula, container, table_index`
- OMML 公式通过 `m:oMath` 检测，因为 `paragraph.text` 会丢掉公式

### chunk

- 从文末向前找 `参考文献 / References / 文献` 标题，支持 `7 参考文献`
- 找不到标题时用连续 `[n]` / `n.` 引用行兜底
- 输出 `front.paragraphs`、`references.paragraphs`、`warnings`、`stats`
- front 默认最多 40 段；超过时记录 `front_truncated_to_40`

### extract

- 输入 front + references 段落；提示词要求只输出 JSON，禁止编造，字段缺失用 `null`
- `temperature=0`，`response_format=json_object`；API 不支持时自动去掉 json mode
- 最多 3 次；schema/JSON 错误把具体报错拼回提示词重试
- 必须 `authors`、`affiliations` 非空
- `--mock-file` 直接读标准答案，用于无 key 演示与 CI

### validate

- Pydantic 强制 schema
- 业务规则：
  - title / abstract 非空
  - authors / affiliations 非空，单位 id 唯一，作者引用的 aff_id 必须存在
  - 关键词 3–10 个；摘要 100–3000 字
  - DOI 形如 `10.xxxx/...`；日期 `YYYY-MM-DD`
  - 通讯作者必须在作者列表
  - 中英文标题/摘要配对提示
  - 参考文献 id 唯一、正文不短于 10 字
  - `source_map` 只能引用真实存在的段落 index，防止模型编造来源
- error 会让 `ok=false`；warning/info 不阻塞

### proofread

- 参考文献：`[n]` 编号连续性、重复条目（先去掉编号再归一化比较）、缺年份、DOI 格式
- 关键词/摘要长度提示
- 中文标题缺英文标题提示
- OMML 公式只提示 `FORMULA_DETECTED`，不做转换

### to_xml

- JATS 1.3 命名空间子集：`article/front/journal-meta/article-meta`、`contrib-group`、`abstract`、`trans-abstract`、`kwd-group`、`history`、`back/ref-list`
- 作者名拆分：西方名取最后一段为姓；中文支持复姓表
- 清除 XML 1.0 非法控制字符；序列化前 `etree.fromstring` 自检

## 6. Spring Boot API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/jobs` | multipart `file`，仅 `.docx`，≤20 MB |
| GET | `/api/jobs` | 任务摘要列表 |
| GET | `/api/jobs/{id}` | job + nodes + result + issues |
| GET | `/api/jobs/{id}/result` | validated JSON |
| GET | `/api/jobs/{id}/issues` | proofread JSON |
| GET | `/api/jobs/{id}/xml` | XML |
| GET | `/api/jobs/{id}/logs/{node}` | 节点日志 |
| POST | `/api/jobs/{id}/confirm` | 标记 REVIEWED |

配置：

- `server.port=8080`（本机 8080 被占用时可 `--server.port=18080`）
- H2：`jdbc:h2:file:./data/manuscript-agent`
- `app.home=..`、`app.data-dir=./data`
- `agent.timeout-seconds=180`
- `agent.mock-file=`（可选；或环境变量 `AGENT_MOCK_FILE`）

## 7. 评测

### 样本

3 份构造样本，gold 与 docx 同源生成（gold by construction）：

1. `fixture_01_simple`：常规结构，中英文题录，3 条参考文献
2. `fixture_02_edge`：投稿信干扰、表格题名/作者、上标、OMML 公式、英文 References
3. `fixture_03_refs`：表格作者、`7 参考文献` 标题、重复引用、编号断档、缺 DOI

### 指标

- title / title_en / abstract：规范化后 `SequenceMatcher` 相似度
- authors / keywords：集合 P/R/F1
- affiliations / references：一对一二分匹配相似度
- references：条数是否一致
- DOI：规范化后完全匹配
- XML：是否 well-formed
- 另记录 validate errors/warnings、proofread 问题数、耗时、token 用量

### 两种模式

- `--mode mock`：用 gold 作为抽取结果，验证链路、schema、校对、XML。**指标恒为 1.0，不代表模型质量。**
- `--mode llm`：真实调用 DeepSeek，产出可用于简历的抽取指标；需要 `.env` 中的 key。

## 8. 安全与数据

- `.env` 在 `.gitignore`，仓库只提交 `.env.example`
- 稿件可能未公开；运行日志只落在本机 `data/jobs/`，不对外发送
- 前端对模型返回内容做 HTML 转义，避免 XSS
- 演示用 H2 无鉴权，仅限本机；不要直接暴露公网

## 9. 验收标准

- [x] 上传 fixture_01，6 个节点全部 `SUCCEEDED`，Job 变 `SUCCEEDED`
- [x] 详情接口返回抽取字段、source_map、confidence、校对问题
- [x] XML 可下载且 well-formed
- [x] 节点日志可查看
- [x] 点击确认后 Job 变 `REVIEWED`
- [x] `pytest` 17 个用例通过
- [x] `eval/run_eval.py --mode mock` 3/3 成功
- [x] `eval/run_eval.py --mode llm` 3/3 成功；3 份构造样本字段指标 1.00，每份约 2k tokens
- [x] Spring Boot 真实链路 6 节点成功，Job 可转 `REVIEWED`
- [ ] 公开论文样本（后续）

## 10. 已知限制与后续

- 单机、内存线程池（2 线程），重启不恢复 RUNNING 任务
- 无鉴权、无速率限制、无审计
- 公式/图表/正文结构未处理；JATS 只是子集
- 评测样本小且为构造数据，真实期刊排版差异更大
- 提示词 v1，未做系统化调优；LLM 输出仍有随机性
- 后续：公开论文样本、JATS DTD 校验、公式转 MathML、任务重跑、队列化、Docker Compose

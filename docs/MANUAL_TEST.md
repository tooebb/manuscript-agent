# 人工验收清单

> 目标：用 5–10 分钟确认页面、真实抽取、校对、XML 和人工复核都正常。
> 当前服务地址：<http://localhost:18080/?v=20261202-8>（不是 8080；带版本参数可绕过旧缓存）。

## 0. 为什么外部浏览器打不开

先确认后端是否在运行：

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:18080/
# 200 = 正常；000 = 没有服务
```

- 之前打不开的直接原因：后台 Java 进程到了运行时限被停掉，端口没有监听。
- 本机 **8080 被 Windows 的 `ApplicationWebServer.exe` 占用**，不是本项目；本项目演示用 **18080**。
- 启动命令（在项目根目录）：

```bash
cd backend
export JAVA_HOME=/d/project/5project/manuscript-agent/tools/jdk-21.0.13.1+2
export PATH="$JAVA_HOME/bin:$PATH"
java -jar target/manuscript-agent-0.0.1-SNAPSHOT.jar --server.port=18080
```

- 外部浏览器和 IDE 内置浏览器访问的是同一个地址；只要服务在跑，两边都能开。
- 如果 200 但仍打不开：试 `http://127.0.0.1:18080`，检查代理是否拦截 localhost，检查 Windows 防火墙是否弹窗拦截 Java。
- 如果换机器/远程环境：`localhost` 指那台机器本身，需要端口转发或改用对应 IP。

## 1. 打开首页

- 访问 <http://localhost:18080/?v=20261202-8>
- 预期：
  - 顶部标题 `Word 稿件转 XML`
  - 左侧“投递稿件”“任务档案”
  - 右侧“等待一份稿件”
  - 页脚有 `UI V8`
  - 任务列表里能看到之前跑过的任务（H2 持久化）

## 2. 上传常规样本 fixture_01

文件：`fixtures/generated/fixture_01_simple.docx`

步骤：选择文件 → 点“开始处理”；或直接把文件从资源管理器拖进上传区，松开后自动上传。

预期：

1. 任务列表新增一行，状态 `排队中 → 运行中 → 已完成`
2. 右侧时间线依次出现 6 个节点：解析 docx / 分块 / LLM 抽取 / Schema 校验 / 规则校对 / 生成 XML
3. `parse`、`chunk` 很快；`extract` 约 5–8 秒（真实 API）；全部变绿
4. 抽取结果：
   - 标题：`面向期刊排版系统的稿件结构化抽取方法`
   - 作者：张三（上标 1，带 `*`）、李四（上标 2）
   - 单位：中国科学院软件研究所… / 北京大学…
   - 摘要、英文摘要、4 个关键词、DOI、收稿/录用日期
   - 头部 `source_map` 文本（字段 → 段落 index）
   - 若有 confidence，显示百分比条
5. 校对问题：`没有发现校对问题。`
6. XML 预览：以 `<article ...>` 开头，含 `article-title`、`contrib`、`ref`
7. “下载 XML”可下载 `article.xml`，浏览器能打开且无报错

## 2.1 拖拽上传

- 从资源管理器把 `fixtures/generated/fixture_01_simple.docx` 拖到左侧上传区
- 预期：
  - 拖入时上传区边框变实线、高亮，文案变为 `松开即可上传`
  - 松开后显示文件名和大小，并自动创建任务
  - 不需要再点“开始处理”
- 再拖一个 `.txt` 进去：
  - 预期：toast 提示 `只支持 .docx 文件`，不会创建任务

## 3. 看节点日志

- 在“LLM 抽取”节点点“查看日志”
- 预期：弹窗里是一行 JSON，能看到 `"model": "deepseek-chat"`、`"attempts": 1`、`total_tokens` 约 2000
- 这能证明不是 mock，走的是真实 API

## 4. 人工复核

- 点右上角“确认无误”
- 预期：
  - 状态从“已完成”变为“已复核”
  - “确认无误”按钮消失
  - “下载 XML”仍可用
  - 左侧任务列表同步更新

## 5. 校对问题样本 fixture_03

文件：`fixtures/generated/fixture_03_refs.docx`

预期：

- 抽取成功，校验 0 error
- 校对问题至少出现：
  - `REF_DUPLICATE`：第 2 条与第 1 条参考文献重复
  - `REF_NUMBERING_GAP`：参考文献编号不连续，如 `[1, 2, 4]`
- XML 仍可生成（warning 不阻塞流程）

## 6. 表格/公式样本 fixture_02

文件：`fixtures/generated/fixture_02_edge.docx`

预期：

- 解析阶段 `table_count=1`，表格里的题名/作者能被抽到
- 校对出现 `FORMULA_DETECTED`（info）：检测到 OMML 公式，当前只提示不转换
- XML 仍 well-formed

## 7. 失败路径

- 上传一个 `.txt` 或改后缀的假 docx：
  - 预期：页面右下角 toast 报错，任务不创建
  - 后端返回 400：`只支持 .docx 文件`
- 若抽取失败（key 失效/超时）：
  - Job 变“失败”，详情顶部显示 `节点 extract 失败：...`
  - extract 节点变红，可点“查看日志”看具体 401/超时/JSON 错误
  - 后续节点保持“等待”

## 8. 可选：H2 控制台

<http://localhost:18080/h2-console>

- JDBC URL：`jdbc:h2:file:./data/manuscript-agent`
- 用户：`sa`，密码空
- 表：`MANUSCRIPT_JOB`、`NODE_RUN`
- 只在本机演示使用，不要暴露公网

## 9. 验收通过标准

- [ ] 首页能打开
- [ ] fixture_01 六节点全绿，字段正确，XML 可下载
- [ ] 日志里能看到 `deepseek-chat` 和 token
- [ ] 点击确认后状态变“已复核”
- [ ] fixture_03 能看到两条参考文献 warning
- [ ] fixture_02 能看到公式提示
- [ ] 非 docx 上传被拒绝

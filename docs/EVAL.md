# 评测报告（2026-12-01，真实 DeepSeek）

## 命令

```bash
.venv/Scripts/python.exe -X utf8 eval/run_eval.py --mode llm
```

- 模型：`deepseek-chat`
- 样本：3 份构造 fixture
- 每份调用 1 次，无重试
- 原始报告：`eval/out/eval_report.json`、`eval/out/eval_report.md`（运行后生成，已 gitignore）

## 字段指标

| fixture | title | authors F1 | affs | abstract | keywords F1 | refs | ref sim | XML | 耗时 | tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| fixture_01_simple | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 3/3 | 1.00 | yes | 4232 ms | 1971 |
| fixture_02_edge | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 3/3 | 1.00 | yes | 3985 ms | 2136 |
| fixture_03_refs | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 3/3 | 1.00 | yes | 3245 ms | 1960 |

Macro average：所有字段 1.00，XML well-formed = true。

## 校验与校对

| fixture | validate | proofread |
|---|---|---|
| fixture_01_simple | ok，0 error | 无问题 |
| fixture_02_edge | ok，0 error | `FORMULA_DETECTED`（info） |
| fixture_03_refs | ok，0 error | `REF_DUPLICATE`、`REF_NUMBERING_GAP`（warning） |

Spring Boot 真实链路（单独上传 `fixture_01_simple.docx`）：

- 6 节点全部 `SUCCEEDED`，Job `SUCCEEDED → REVIEWED`
- extract 节点耗时约 6.2 秒，`deepseek-chat`，1 次调用，1971 tokens
- XML 4088 bytes，well-formed，3 条 `ref`

## 结论与边界

- 3 份样本均为构造数据，题录文本规整、与提示词字段高度对应；1.00 说明**流程与提示词能覆盖这些结构**，不能外推成真实期刊稿件的通用准确率。
- 真实价值在于：同一套链路同时覆盖常规结构、表格/公式/投稿信干扰、参考文献异常，且人工复核、日志和 XML 均可验证。
- 若要写简历，建议表述为“3 份构造样本上字段匹配 1.00”，并同时写清样本规模与构造属性。

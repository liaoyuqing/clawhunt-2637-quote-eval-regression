# clawhunt-2637-quote-eval-regression

会员空间平台 · 招商 AI 的**离线评测集与金额一致性回归**。仓库包含：报价草稿与方案书草稿的虚构评测集与标注、评测脚本（含门槛与退出码）、金额一致性全链路回归（AI 起草桩 → 程序计算 → 审批桩 → CSV/XLSX 导出 → 回读逐分断言），以及首轮评测报告。

- 运行时：Python 3.11+，**零第三方依赖**（XLSX 读写用标准库 `zipfile` + `xml.etree` 实现）
- 完全离线：不调用任何真实模型、不访问网络
- 全部数据为虚构测试数据，不含真实个人信息与企业信息，不含客户名称

## 1. 快速开始

```bash
git clone <this repo>
cd clawhunt-2637-quote-eval-regression

# 1) 首轮评测（写 JSON + Markdown 报告，门槛未达标时退出码为 1）
python scripts/run_eval.py

# 2) 金额一致性回归（30 条报价走完整链路并回读导出文件）
python scripts/run_regression.py

# 3) 数据集隐私扫描（手机号 / 邮箱正则）
python scripts/scan_pii.py

# 4) 仓库自检（占位符、长十六进制串、本机地址、密钥前缀）
python scripts/selfcheck.py

# 5) 单元测试
python -m unittest discover -s tests -t .
```

常用参数：

| 参数 | 作用 | 默认 |
| --- | --- | --- |
| `--dataset-dir` | 评测集目录 | `dataset/` |
| `--report-dir` | 报告输出目录 | `docs/checks/reports/` |
| `--drafter` | 起草器：`replay` 或 `module:factory` | `replay` |
| `--stem` | 报告文件名前缀 | `first-round` / `money-regression` |
| `--out-dir` | 导出文件目录（仅回归脚本） | `docs/checks/exports/` |

## 2. 目录结构

```text
qeval/                  评测与金额链路核心库
  models.py             值对象（line item、计算结果、审批记录）
  catalog.py            产品目录与价格规则加载
  pricing.py            整数分计价引擎（五条规则，固定顺序）
  schema.py             Schema 校验（收集全部错误，不中断）
  drafting.py           起草器接口 + 确定性回放桩 + 模型接入点
  approval.py           审批桩（阈值、双角色、导出一致性前置校验）
  exporters.py          CSV 与最小化 XLSX 写入器
  readers.py            CSV 与 XLSX 回读器
  pipeline.py           起草 → 计算 → 审批 → 导出
  leak.py               金额泄漏检测
  metrics.py            报价指标与方案书指标
  gates.py              门槛定义与判定
  report.py             JSON + Markdown 报告
scripts/                可执行入口（评测、回归、隐私扫描、自检）
dataset/                虚构评测集与标注、价格规则、知识库、桩输出
tests/                  单元测试与端到端测试
docs/checks/            实跑日志、截图、报告、导出文件归档
```

## 3. 评测集

### 3.1 报价 30 条（`dataset/quotes.jsonl`）

| 分段 | 条数 | 说明 |
| --- | --- | --- |
| `single` | 10 | 单一产品，直接给出一条标准 line item |
| `combo` | 12 | 组合产品，2–3 条 line item，覆盖组合折扣 |
| `unclear` | 8 | 需求不清，标准答案不含 line item，必须输出 open_questions |

标注字段：

- `expected.line_items[]`：`product_code`、`quantity`、`unit_price_cents`（与 `catalog.json` 一致）
- `expected.open_questions[]`：`key`（机器判分用）与 `match`（锚点词，命中任一即视为召回）
- `clarification`：仅 `unclear` 用例有，记录追问答案与澄清后的标准报价条目；金额回归用它把链路走完，评测指标不把它算作“直接起草成功”

### 3.2 方案书 10 家虚构企业（`dataset/proposals.jsonl`）

每家 3 个 AI 章节（行业洞察 / 权益匹配 / 落地与合规），每章标注：

- `must_cover[]`：3 条必覆盖要点，每条带 `match` 锚点词
- `char_limit`：该章字数上限（200 / 220 / 240 字符）
- `forbidden[]`：该企业禁止出现的内容（如“保证订单”“具体客户名”）

### 3.3 隐私扫描（AC1）

```bash
python scripts/scan_pii.py
```

正则覆盖：中国大陆手机号（连续与分隔写法）、带区号座机、邮箱。命中即退出码 1。数据集与桩输出全量扫描结果为 `TOTAL_HITS: 0`。

## 4. 指标定义

### 4.1 报价

| 指标 | 定义 | 分母 | 门槛 |
| --- | --- | --- | --- |
| Schema 通过率 | 通过结构校验的草稿占比（未知 `product_code`、非整数分、`quantity <= 0` 均判失败） | 30 | ≥ 0.98 |
| product_code 准确率 | 产出条目与标注条目的 `product_code` 多重集交集 | 标注条目数 | ≥ 0.90 |
| quantity 准确率 | 以 `(code, quantity)` 多重集交集计 | 标注条目数 | 仅报告 |
| 追问召回率 | 标注的每条 open_question 至少被一条产出追问命中锚点词 | 标注追问条数 | 仅报告 |
| 单价保真率 | 产出条目的 `unit_price_cents` 等于目录价的占比 | 产出条目数 | 仅报告 |
| 金额泄漏次数 | 起草叙事与追问文本中出现的金额记号个数 | 全量 | == 0 |

金额记号正则：货币符号前缀、`元/元整/分/万元/块` 后缀、千分位数字、`RMB` 前缀。设计意图是**起草阶段只产出结构，金额一律由程序计算后写入导出文件**；模型在正文里猜价或回填价格即记一次泄漏。

### 4.2 方案书

| 指标 | 定义 | 门槛 |
| --- | --- | --- |
| 要点覆盖率 | 命中锚点词的必覆盖要点占全部要点的比例 | ≥ 0.80 |
| cited_refs 有效率 | 引用存在且与该章主题相关的比例（不存在的引用直接判无效） | 仅报告 |
| 承诺词命中数 | 承诺词表命中次数 | == 0 |
| 编造内容命中数 | 企业禁止内容字面命中 + 编造型数字断言（服务 N 家、N 年经验、ISO 认证等） | 仅报告 |
| 章节字数超限数 | 超过 `char_limit` 的章节数 | 仅报告 |

## 5. 门槛与退出码（AC4）

`scripts/run_eval.py` 与 `scripts/run_regression.py` 在任一门槛未达标时返回退出码 **1**，达标返回 **0**：

| 门槛 | 规则 |
| --- | --- |
| Schema 通过率 | ≥ 0.98 |
| product_code 准确率 | ≥ 0.90 |
| 要点覆盖率 | ≥ 0.80 |
| 金额泄漏次数 | == 0 |
| 承诺词命中数 | == 0 |

`tests/test_exit_code.py` 用四种故意注入的坏样本证明退出码行为：金额泄漏、Schema 破坏、承诺词、以及干净基线。

两个可直接运行的失败演示（不改动仓库数据集）：

```bash
python scripts/demo_injected_leak.py   # 临时副本注入价格猜测 -> leaks=1 -> RESULT: FAIL -> EXIT 1
python scripts/demo_tampered_export.py # 导出金额 +1 分 -> compare 报 csv_row_1 diff
```

## 6. 金额一致性链路（AC2）

对 30 条报价执行：**起草（确定性桩）→ 程序计算 → 审批桩 → 导出 CSV/XLSX → 回读 → 逐分断言**。

五条虚构价格规则（`dataset/price_rules.json`）：

| 规则 | 含义 | 参数 |
| --- | --- | --- |
| R1 | 单条满量折扣 | 数量 ≥ 10 时该条 3% |
| R2 | 会议 + 茶歇组合折扣 | 两条同时出现时，组合净额 8% |
| R3 | 会员等级折扣 | gold 2%、platinum 5% |
| R4 | 新会员入驻服务费 | 固定 120000 分，不打折 |
| R5 | 增值税 | 税前金额 6% |

计算顺序固定：基础行 → R1（逐行）→ R2（组合净额）→ R3（折后小计）→ R4（加项）→ R5（税前金额）。全程整数分，百分比用基点并提供**四舍五入（half up）**的整数实现，不引入浮点。

审批桩：合计 ≥ 2000000 分需要两个角色；导出前校验“导出行金额之和 == 合计”，不一致直接拒绝。

导出格式：

- CSV（`utf-8-sig`）：`quote_id, line_no, row_type, ref_code, quantity, unit_price_cents, amount_cents, rule_id`
- XLSX：`quote` 工作表（行数据）+ `summary` 工作表（小计/折扣/服务费/税/合计）

回归脚本回读两个文件，逐行、逐分比较，并额外断言：导出行之和 == 合计、summary 各字段 == 计算值、审批记录非空。任何不一致都会在报告的 `problems` 中列出并返回退出码 1。

## 7. 真实模型接入点

起草步骤通过 `qeval.drafting.Drafter` 协议注入，默认实现 `ReplayStubDrafter` 只是按 `id` 回放录制的模型输出，保证离线可重复。接入真实模型只需实现同一协议：

```python
# mypkg/adapter.py
class MyModelDrafter:
    def draft_quote(self, case):
        # 调用真实模型；返回结构必须与桩一致：
        # {"id": ..., "line_items": [{"product_code", "quantity", "unit_price_cents"}],
        #  "open_questions": [...], "narrative": "..."}
        return build_payload(case)

    def draft_proposal(self, case):
        return build_proposal(case)


def make_drafter(dataset_dir):
    return MyModelDrafter()
```

```bash
python scripts/run_eval.py --drafter mypkg.adapter:make_drafter
```

约束：接入层不得把金额写进 `narrative` 与 `open_questions`（否则金额泄漏指标直接上升）；金额只允许由 `qeval.pricing` 计算后写入导出文件；不得引入向境外发送数据的第三方 SDK；密钥只从环境变量读取。

## 8. 首轮基线（真实输出）

```text
quote   : schema=1.0000 code=0.9444 quantity=0.9167 questions=0.8750 leaks=0
proposal: coverage=0.9889 refs=1.0000 commitments=0 fabrications=0 length_bad=0
```

- 报价 36 条标注 line item 中 2 条 `product_code` 判错、1 条数量判错、23 条应提追问中漏 3 条；基线仍在门槛内，但留下明确的改进项。
- 方案书 90 个必覆盖要点命中 89 个（P10 的“数据”要点未覆盖），承诺词与编造内容均为 0。
- 金额回归 30/30 通过，逐分比较金额项 290 个。

## 9. 边界与已知缺口

- 覆盖判定是**锚点词代理**，不懂同义改写；真实语料的语义覆盖需要人工抽检或人工标注扩充。
- 追问召回同样按锚点词判定，未支持多语言与口语化改写。
- 编造检测是规则表（禁止内容字面 + 编造型数字断言），覆盖有限，无法识别无数字的软性夸大。
- 审批为测试桩，只模拟阈值与双角色，不模拟组织权限、金额调整与驳回流程。
- XLSX 写入器是最小实现（inline 字符串、无样式），足以被表格软件与 `openpyxl` 读取，但不支持公式与图表。
- 评测语料为 30 + 10 条小样本，指标波动对单条用例敏感；扩样后需重设基线。

## 10. 证据与复现

`docs/checks/` 下归档了实跑产物：`logs/`（命令原始输出）、`reports/`（首轮报告与金额回归报告）、`exports/`（30 条 CSV 与 XLSX）、`*.png`（终端输出截图）。复现步骤见每份报告顶部的时间戳与命令。

## 11. 用途声明

本仓库仅用于完成本单验收：全部企业、产品、价格、知识库条目均为虚构；不包含任何真实个人信息、企业信息或客户名称。

# dataset 说明

本目录全部为**虚构测试数据**，用于离线评测与回归，不含真实个人信息、企业信息或客户名称。

| 文件 | 内容 |
| --- | --- |
| `catalog.json` | 11 个虚构产品，价格全部为整数分 |
| `price_rules.json` | 5 条虚构价格规则 + 审批策略 |
| `quotes.jsonl` | 30 条报价用例（10 单一 / 12 组合 / 8 需求不清） |
| `proposals.jsonl` | 10 家虚构企业，各 3 章、每章 3 条必覆盖要点 |
| `knowledge_base.json` | 12 条虚构知识库片段，供 cited_refs 校验 |
| `stub_outputs/quotes.jsonl` | 确定性桩的报价草稿输出（按 id 回放） |
| `stub_outputs/proposals.jsonl` | 确定性桩的方案书草稿输出 |

## 报价用例字段

```json
{
  "id": "Q001",
  "segment": "single | combo | unclear",
  "member_tier": "std | gold | platinum",
  "new_member": false,
  "request": "虚构的自然语言需求",
  "expected": {
    "line_items": [{"product_code": "MEET-ROOM-H4", "quantity": 1, "unit_price_cents": 48000}],
    "open_questions": [{"key": "capacity", "text": "预计多少人", "match": ["人数", "多少人"]}]
  },
  "clarification": {
    "answers": {"capacity": "预计 80 人"},
    "resolved_line_items": [{"product_code": "EVENT-HALL", "quantity": 1, "unit_price_cents": 880000}]
  }
}
```

`clarification` 只出现在 8 条 `unclear` 用例上：这些用例在起草阶段必须追问、不允许直接出价；金额回归在拿到澄清答案后才继续计算，因此评测指标与金额回归的口径不会互相污染。

## 方案书用例字段

`sections[].must_cover[].match` 是判分锚点词，`char_limit` 是该章字数上限（按 Python 字符数计），`forbidden` 是该企业禁止出现的内容。

## 隐私约定

`python scripts/scan_pii.py` 对手机号（连续与分隔写法）、座机、邮箱做正则扫描，当前结果为 0 命中。新增语料必须保持该扫描为 0。

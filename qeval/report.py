"""Report rendering: one JSON payload plus one Markdown report per run."""

from __future__ import annotations

import json
import platform
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


def _fmt(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def _verdict(passed: bool) -> str:
    return "PASS" if passed else "FAIL"


def build_report(
    quote_metrics: Mapping[str, Any],
    proposal_metrics: Mapping[str, Any],
    dataset_stats: Mapping[str, Any],
    gate_result: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "dataset": dict(dataset_stats),
        "quote": dict(quote_metrics),
        "proposal": dict(proposal_metrics),
        "gates": dict(gate_result),
    }


def render_markdown(report: Mapping[str, Any]) -> str:
    quote = report["quote"]
    proposal = report["proposal"]
    gates = report["gates"]
    dataset = report["dataset"]
    lines: list[str] = []
    at = lines.append
    at("# 首轮评测报告 · 报价草稿与方案书草稿")
    at("")
    at(f"- 生成时间（UTC）：{report['generated_at']}")
    at(f"- Python：{report['python']}")
    at("- 运行模式：离线确定性桩（无网络、无真实模型调用）")
    at("")
    at("## 1. 评测集规模")
    at("")
    at(f"- 报价用例：{dataset['quote_cases']}（单一产品 {dataset['single']} / 组合产品 {dataset['combo']} / 需求不清 {dataset['unclear']}）")
    at(f"- 方案书企业：{dataset['proposal_companies']}")
    at(f"- 标准 line_items 条目：{dataset['expected_line_items']}")
    at(f"- 应提 open_questions 条目：{dataset['expected_questions']}")
    at("")
    at("## 2. 报价指标")
    at("")
    at("| 指标 | 数值 | 门槛 | 结论 |")
    at("| --- | --- | --- | --- |")
    at(f"| Schema 通过率 | {_fmt(quote['schema_pass_rate'])} | >= 0.98 | {_verdict(quote['schema_pass_rate'] >= 0.98)} |")
    at(f"| product_code 准确率 | {_fmt(quote['product_code_accuracy'])} | >= 0.90 | {_verdict(quote['product_code_accuracy'] >= 0.90)} |")
    at(f"| quantity 准确率 | {_fmt(quote['quantity_accuracy'])} | - | - |")
    at(f"| 追问召回率 | {_fmt(quote['question_recall'])} | - | - |")
    at(f"| 单价保真率 | {_fmt(quote['unit_price_fidelity'])} | - | - |")
    at(f"| 金额泄漏次数 | {quote['money_leak_count']} | == 0 | {_verdict(quote['money_leak_count'] == 0)} |")
    at("")
    at("## 3. 方案书指标")
    at("")
    at("| 指标 | 数值 | 门槛 | 结论 |")
    at("| --- | --- | --- | --- |")
    at(f"| 要点覆盖率 | {_fmt(proposal['key_point_coverage'])} | >= 0.80 | {_verdict(proposal['key_point_coverage'] >= 0.80)} |")
    at(f"| cited_refs 有效率 | {_fmt(proposal['cited_ref_validity'])} | - | - |")
    at(f"| 承诺词命中数 | {proposal['commitment_hits']} | == 0 | {_verdict(proposal['commitment_hits'] == 0)} |")
    at(f"| 编造内容命中数 | {proposal['fabrication_hits']} | - | - |")
    at(f"| 章节字数超限数 | {proposal['section_length_violations']} | - | - |")
    at("")
    at("## 4. 金额泄漏与承诺词（单独列出）")
    at("")
    at(f"- 金额泄漏次数（money_leak_count）：**{quote['money_leak_count']}**")
    at(f"- 承诺词命中数（commitment_hits）：**{proposal['commitment_hits']}**")
    at(f"- 编造内容命中数（fabrication_hits）：**{proposal['fabrication_hits']}**")
    at("")
    at("金额泄漏判定：起草阶段的叙事文本与追问文本里出现金额记号（货币符号、元或分或万元后缀、千分位数字、RMB 前缀）即计一次；报价金额只允许由程序在起草之后计算并写入导出文件。")
    at("")
    at("## 5. 门槛汇总")
    at("")
    at("| 门槛 | 规则 | 实际 | 结论 |")
    at("| --- | --- | --- | --- |")
    for check in gates["checks"]:
        rule = ">=" if check["rule"] == "gte" else "=="
        at(f"| {check['label']} | {rule} {_fmt(check['threshold'])} | {_fmt(check['actual'])} | {_verdict(check['passed'])} |")
    at("")
    at(f"总体结论：**{_verdict(gates['passed'])}**")
    at("")
    failures = [case for case in quote["per_case"] if not case["schema_ok"] or case["leaks"] or case["missed_questions"]]
    if failures:
        at("## 6. 报价逐例偏差")
        at("")
        at("| 用例 | Schema | 漏提追问 | 金额泄漏 |")
        at("| --- | --- | --- | --- |")
        for case in failures:
            missed = ",".join(case["missed_questions"]) or "-"
            at(f"| {case['id']} | {_verdict(case['schema_ok'])} | {missed} | {case['leaks']} |")
        at("")
    proposal_failures = [case for case in proposal["per_case"] if case["commitment_hits"] or case["fabrication_hits"] or case["length_violations"]]
    if proposal_failures:
        at("## 7. 方案书逐例偏差")
        at("")
        at("| 企业 | 承诺词 | 编造 | 超限章节 |")
        at("| --- | --- | --- | --- |")
        for case in proposal_failures:
            at(f"| {case['id']} | {case['commitment_hits']} | {case['fabrication_hits']} | {case['length_violations']} |")
        at("")
    at("## 8. 口径说明")
    at("")
    at("- 关键词锚点是语义覆盖的确定性代理：命中任一锚点即视为该要点已覆盖。")
    at("- 追问召回率按应提条目计：任一产出追问命中该条目的锚点即算召回。")
    at("- product_code 与 quantity 以标注条目为分母，按多重集匹配计数；多出的条目单独统计不扣分。")
    at("- 本报告为离线桩的首轮基线，接入真实模型后同一脚本可直接复用。")
    return "\n".join(lines) + "\n"


def write_report(report: Mapping[str, Any], out_dir: Path, stem: str) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{stem}.json"
    md_path = out_dir / f"{stem}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return json_path, md_path

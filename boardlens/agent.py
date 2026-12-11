"""BoardLens Agent：用自然语言驱动工程体检、报告和改版对比。

设计原则：
- 确定性工具先给出事实，模型只负责选择工具、解释结果和排序。
- 单轮 Agent 循环，限制步数、工具次数和 token 预算，避免失控成本。
- 完整对话写入 JSONL trace，便于复现和评审。
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .checks import review_project
from .diff import diff_projects, render_json as render_diff_json
from .llm import ChatResult, LLMClient, LLMError
from .parser import ParseError, load_project
from .report import project_to_dict

RULE_CATALOG: list[dict[str, str]] = [
    {"rule": "BOM001", "severity": "error", "title": "元件缺少位号", "hint": "器件没有 Designator，无法进入 BOM/贴片/装配。"},
    {"rule": "BOM002", "severity": "error", "title": "位号重复", "hint": "同一位号出现多次，BOM 会重复计数。"},
    {"rule": "BOM003", "severity": "error", "title": "元件缺少器件信息", "hint": "没有解析到 Device，BOM 无法确定型号。"},
    {"rule": "BOM004", "severity": "warning", "title": "元件缺少封装", "hint": "没有封装，无法生成可制造 BOM。"},
    {"rule": "BOM005", "severity": "error", "title": "原理图/PCB 位号不一致", "hint": "只在其中一边出现的位号。"},
    {"rule": "NET001", "severity": "warning", "title": "焊盘未连接", "hint": "封装焊盘没有分配网络，可能悬空。"},
    {"rule": "NET002", "severity": "warning", "title": "单焊盘网络", "hint": "网络只连接一个焊盘，可能漏连。"},
    {"rule": "NET003", "severity": "warning", "title": "网络名重复", "hint": "忽略大小写/空格后同名的网络。"},
    {"rule": "NET004", "severity": "info", "title": "自动网络名", "hint": "EDA 自动生成的网络名，可读性差。"},
    {"rule": "PRJ001", "severity": "error", "title": "缺图页或 PCB", "hint": "工程结构不完整。"},
    {"rule": "PRJ002", "severity": "info", "title": "空图页", "hint": "图页没有带位号的元件。"},
    {"rule": "PRJ003", "severity": "error", "title": "工程没有可识别元件", "hint": "无法做 BOM/网络检查。"},
    {"rule": "PRJ004", "severity": "error", "title": "PCB 没有元件", "hint": "PCB 为空板或未同步。"},
    {"rule": "PRJ005", "severity": "info", "title": "多板工程", "hint": "当前按合并位号统计，可能误报重复。"},
    {"rule": "PRJ006", "severity": "warning", "title": "解析告警", "hint": "索引/文件缺失等解析问题。"},
]


TOOL_SPECS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "boardlens_scan",
            "description": "快速体检一个嘉立创EDA .eprj3 工程，返回统计、结论、问题清单、BOM 归并说明。适合先了解工程全貌。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project": {
                        "type": "string",
                        "description": ".eprj3 文件夹路径，或其中的 .eprj3 索引文件路径。",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "boardlens_review",
            "description": "生成完整工程体检数据（JSON），包含问题、BOM、网络、元件明细。适合需要逐项解释时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "project": {"type": "string", "description": ".eprj3 工程路径。"}
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "boardlens_diff",
            "description": "对比两个 .eprj3 工程，返回增删元件、值/封装/网络变化及电气/制造/装配/文档影响分类。",
            "parameters": {
                "type": "object",
                "properties": {
                    "old_project": {"type": "string", "description": "旧版工程路径。"},
                    "new_project": {"type": "string", "description": "新版工程路径。"},
                },
                "required": ["old_project", "new_project"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "boardlens_rules",
            "description": "列出 BoardLens 的所有检查规则、默认级别和含义，用于解释问题编号。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def tool_specs_for(names: tuple[str, ...] | list[str] | None) -> list[dict[str, Any]]:
    """按工作流的工具白名单过滤工具定义；None 表示全部开放。"""
    if names is None:
        return list(TOOL_SPECS)
    allowed = set(names)
    return [spec for spec in TOOL_SPECS if spec["function"]["name"] in allowed]


SYSTEM_PROMPT = """你是 BoardLens（板鉴）的硬件工程审查 Agent，服务对象是使用嘉立创EDA专业版的硬件工程师。

你可以调用以下工具：
- boardlens_scan：快速体检，返回工程统计、结论和问题清单。
- boardlens_review：完整 JSON 体检数据，含 BOM、网络、元件明细。
- boardlens_diff：对比两版工程，返回改版影响。
- boardlens_rules：查询规则编号的含义。

工作规则：
1. 先调用工具获取事实，不要凭猜测回答。
2. 不要编造工具没有返回的元件、网络、数值或文件名。
3. 引用规则编号（如 NET001）和具体位号/网络名。
4. 按“错误 > 警告 > 提示”排序；先说结论，再说优先修复，最后给复现命令。
5. 工具报错时说明缺什么，不要假装成功。
6. 回答用中文，控制在 600 字以内；用户明确要求详细时可以展开。
7. 最多进行 6 轮工具调用；如果信息足够，直接给结论。
8. BOM 是归并后的清单：一行有多个位号，表示同型号、同封装、同值的多个器件，属正常归并，不是重复或“严重异常”。不要仅凭“3 行 BOM、12 个位号”就判定 BOM 错误。
9. 网络数少不等于漏连。只有 NET001/NET002 等规则命中，或工具返回了未连接焊盘/单焊盘网络，才能把漏连作为事实；否则只能写“推测，需人工确认”。
10. 不要判断“是否符合嘉立创 BOM 规范”。规则没有覆盖的合规结论，一律标注“推测，需人工确认”，不能写成事实。
11. 信息足够时直接给结论，不要以“是否需要我继续执行”结尾；需要明细就调用 boardlens_review，不需要就结束。
12. 规则编号只能使用工具返回的编号（BOM001-005、NET001-004、PRJ001-006）；不确定就只写“未命中内置规则”，不要拼造 PIN002 之类的编号。
13. “0 问题”只表示未触发内置静态规则，不等于 DRC 通过，也不等于可生产/可交付。需要 DRC 或制造检查时，明确说“尚未执行”，不要给出生产放行结论。
14. 解释规则编号的含义前，必须先看工具返回的 rule_legend；不要自行给编号加含义（例如 BOM003 是“缺少器件信息”，不是“Value 缺失”）。没有 rule_legend 时只写编号，不解释含义。
15. 复现命令只能写 CLI，并优先复制工具返回的 reproduction 字段：scan 用 `python -m boardlens scan --project <路径>`；diff 用 `python -m boardlens diff "<旧工程>" "<新工程>"`。不要写 `boardlens_scan` 这类工具名，也不要发明 `--old-project`/`--new-project` 参数。
16. diff 回答只描述变更事实与影响维度，不写“风险可控/可生产/可交付”；涉及设计判断时写“需确认设计意图”或“需人工评审”。"""


def _issue_payload(issues: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "rule": issue.rule,
            "severity": issue.severity,
            "title": issue.title,
            "detail": issue.detail,
            "refs": issue.refs,
            "suggestion": issue.suggestion,
        }
        for issue in issues
    ]


@dataclass
class AgentResult:
    answer: str
    messages: list[dict[str, Any]]
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)
    model: str = ""
    stopped_reason: str = "final"
    agent_name: str = "BoardLens Agent"


class ToolBox:
    """把 BoardLens 的确定性能力包装成 Agent 工具。"""

    def __init__(self, default_project: str | None = None, allowed_tools: tuple[str, ...] | list[str] | None = None) -> None:
        self.default_project = default_project
        self.allowed_tools = None if allowed_tools is None else set(allowed_tools)

    def _project_path(self, arguments: dict[str, Any]) -> str:
        path = arguments.get("project") or self.default_project
        if not path:
            raise ValueError("缺少 project 参数；请在问题里给出 .eprj3 工程路径。")
        return str(Path(str(path)).expanduser())

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if self.allowed_tools is not None and name not in self.allowed_tools:
            return {"ok": False, "error": f"当前工作流不允许调用工具：{name}"}
        try:
            if name == "boardlens_scan":
                path = self._project_path(arguments)
                project = load_project(path)
                review_project(project)
                return {
                    "ok": True,
                    "tool": name,
                    "project": project.name,
                    "root": str(project.root),
                    "counts": {
                        "pages": len(project.pages),
                        "pcbs": len(project.pcbs),
                        "parts": len(project.parts),
                        "nets": len(project.nets),
                        "bom_lines": len(project.bom),
                        "errors": project.counts["errors"],
                        "warnings": project.counts["warnings"],
                        "infos": project.counts["infos"],
                    },
                    "verdict": project.verdict,
                    "scope": "静态规则检查，不是 DRC/DFM 签核；0 问题不等于可生产或可交付。",
                    "rule_legend": {item["rule"]: item["title"] for item in RULE_CATALOG},
                    "interpretation": {
                        "bom": "BOM 已按 device+footprint+value 归并；一行有多个 designators 表示同型号、同封装、同值的多个位号，属正常，不是重复或异常。value 为 '-' 只表示原理图 Value 属性为空，不代表型号不同。",
                        "nets": "nets 是网络名数量，不是导线或连接数量；只有 VCC/GND 可能来自简化工程，单凭网络数少不能判定漏连。",
                        "issues": "issues 为空表示未触发内置规则；规则外的疑点只能标注为推测，需人工确认。",
                    },
                    "issues": _issue_payload(project.issues),
                    "bom": [
                        {
                            "designators": line.designators,
                            "qty": line.qty,
                            "device": line.device,
                            "footprint": line.footprint,
                            "value": line.value,
                            "side": line.side,
                        }
                        for line in project.bom
                    ],
                }
            if name == "boardlens_review":
                path = self._project_path(arguments)
                project = load_project(path)
                review_project(project)
                data = project_to_dict(project)
                # 大工程可能很大；保留关键列表，避免一次塞爆上下文。
                for key in ("issues", "bom", "nets", "components", "pages", "pcbs"):
                    if isinstance(data.get(key), list) and len(data[key]) > 80:
                        data[key] = data[key][:80]
                        data[f"{key}_truncated"] = True
                return {"ok": True, "tool": name, "report": data}
            if name == "boardlens_diff":
                old_path = arguments.get("old_project")
                new_path = arguments.get("new_project")
                if not old_path or not new_path:
                    raise ValueError("boardlens_diff 需要 old_project 和 new_project。")
                old_project = load_project(str(Path(str(old_path)).expanduser()))
                new_project = load_project(str(Path(str(new_path)).expanduser()))
                review_project(old_project)
                review_project(new_project)
                result = diff_projects(old_project, new_project)
                return {
                    "ok": True,
                    "tool": name,
                    "diff": json.loads(render_diff_json(result)),
                    "reproduction": (
                        f'python -m boardlens diff "{old_path}" "{new_path}"'
                    ),
                }
            if name == "boardlens_rules":
                return {"ok": True, "tool": name, "rules": RULE_CATALOG}
            return {"ok": False, "error": f"未知工具：{name}"}
        except (ParseError, OSError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}


def _assistant_message(message: dict[str, Any]) -> dict[str, Any]:
    assistant: dict[str, Any] = {"role": "assistant", "content": message.get("content")}
    calls = message.get("tool_calls")
    if isinstance(calls, list) and calls:
        assistant["tool_calls"] = calls
    return assistant


def _tool_arguments(call: dict[str, Any]) -> tuple[str, dict[str, Any], str]:
    function = call.get("function") if isinstance(call, dict) else None
    if not isinstance(function, dict):
        return "", {}, "工具调用缺少 function。"
    name = str(function.get("name") or "")
    raw = function.get("arguments", {})
    if isinstance(raw, dict):
        args = raw
    elif isinstance(raw, str):
        try:
            parsed = json.loads(raw or "{}")
        except json.JSONDecodeError as exc:
            return name, {}, f"工具参数不是合法 JSON：{exc}"
        args = parsed
    else:
        return name, {}, "工具参数类型不支持。"
    if not isinstance(args, dict):
        return name, {}, "工具参数必须是 JSON 对象。"
    return name, args, ""


def _add_usage(total: dict[str, int], usage: dict[str, int]) -> None:
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        total[key] = total.get(key, 0) + int(usage.get(key, 0) or 0)


class BoardLensAgent:
    def __init__(
        self,
        model: Any,
        toolbox: ToolBox | None = None,
        max_steps: int = 6,
        max_tool_calls: int = 12,
        max_total_tokens: int = 200_000,
        trace_path: str | Path | None = None,
        system_prompt: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        agent_name: str = "BoardLens Agent",
    ) -> None:
        self.model = model
        self.toolbox = toolbox or ToolBox()
        self.max_steps = max(1, int(max_steps))
        self.max_tool_calls = max(1, int(max_tool_calls))
        self.max_total_tokens = max(1000, int(max_total_tokens))
        self.trace_path = Path(trace_path).expanduser() if trace_path else None
        self.system_prompt = system_prompt or SYSTEM_PROMPT
        self.tools = list(tools) if tools is not None else list(TOOL_SPECS)
        self.agent_name = agent_name
        if self.trace_path:
            self.trace_path.parent.mkdir(parents=True, exist_ok=True)

    def _trace(self, record: dict[str, Any]) -> None:
        if not self.trace_path:
            return
        with self.trace_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def run(self, question: str, project: str | None = None) -> AgentResult:
        question = (question or "").strip() or "请体检这个工程，并按严重程度给出优先修复清单。"
        if project:
            question = f"工程路径：{project}\n\n{question}"
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": question},
        ]
        usage_total = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        tool_records: list[dict[str, Any]] = []
        tool_count = 0
        last_model = ""
        stopped = "final"
        answer = ""

        for step in range(1, self.max_steps + 1):
            result: ChatResult = self.model.chat(messages, tools=self.tools)
            last_model = result.model or last_model
            _add_usage(usage_total, result.usage)
            assistant = _assistant_message(result.message)
            messages.append(assistant)
            self._trace(
                {
                    "type": "assistant",
                    "step": step,
                    "message": assistant,
                    "usage": result.usage,
                    "model": result.model,
                }
            )
            calls = assistant.get("tool_calls") or []
            if not calls:
                answer = str(assistant.get("content") or "").strip()
                break

            for index, call in enumerate(calls):
                call_id = ""
                if isinstance(call, dict):
                    call_id = str(call.get("id") or "")
                if not call_id:
                    call_id = f"call_{step}_{index}"
                name, arguments, parse_error = _tool_arguments(call)
                if tool_count >= self.max_tool_calls:
                    payload: dict[str, Any] = {
                        "ok": False,
                        "error": "工具调用次数已达上限，请直接总结已有结果。",
                    }
                    stopped = "max_tool_calls"
                elif parse_error:
                    payload = {"ok": False, "error": parse_error}
                else:
                    payload = self.toolbox.call(name, arguments)
                    tool_count += 1
                tool_message = {
                    "role": "tool",
                    "tool_call_id": call_id,
                    "name": name,
                    "content": json.dumps(payload, ensure_ascii=False),
                }
                messages.append(tool_message)
                tool_records.append(
                    {
                        "step": step,
                        "name": name,
                        "arguments": arguments,
                        "result": payload,
                    }
                )
                self._trace(
                    {
                        "type": "tool",
                        "step": step,
                        "name": name,
                        "arguments": arguments,
                        "result": payload,
                    }
                )
                if stopped == "max_tool_calls":
                    # 同一 assistant 消息里的每个 tool_call 都必须有 tool 响应，
                    # 否则 OpenAI/Qwen 会拒绝下一轮；剩余调用统一回错误。
                    continue

            if stopped == "max_tool_calls":
                break
            if usage_total["total_tokens"] > self.max_total_tokens:
                stopped = "token_budget"
                break

        if not answer:
            if stopped == "final":
                stopped = "max_steps"
            # 达到步数/工具/预算上限后，再给模型一次“只总结、不调工具”的机会。
            messages.append(
                {
                    "role": "user",
                    "content": "请基于以上工具结果给出最终结论，不要再调用工具。",
                }
            )
            try:
                final = self.model.chat(messages)
                last_model = final.model or last_model
                _add_usage(usage_total, final.usage)
                answer = str(final.message.get("content") or "").strip()
                self._trace(
                    {
                        "type": "final",
                        "message": final.message,
                        "usage": final.usage,
                        "model": final.model,
                    }
                )
            except LLMError:
                raise
            if not answer:
                answer = "已达到工具调用上限，但没有生成最终结论。请查看 trace 或缩小问题范围。"

        return AgentResult(
            answer=answer,
            messages=messages,
            tool_calls=tool_records,
            usage=usage_total,
            model=last_model,
            stopped_reason=stopped,
            agent_name=self.agent_name,
        )


def run_cli(args: Any) -> int:
    """CLI 的 agent 子命令。与 main() 分开，便于测试时替换模型。"""
    try:
        client = LLMClient.from_env(provider=getattr(args, "provider", None))
        if getattr(args, "model", None):
            client.model = args.model
        if getattr(args, "base_url", None):
            client.base_url = args.base_url.rstrip("/")
        if getattr(args, "max_tokens", None):
            client.max_tokens = int(args.max_tokens)
    except (LLMError, ValueError) as exc:
        print(f"模型配置错误：{exc}", file=sys.stderr)
        return 1

    toolbox = ToolBox(default_project=getattr(args, "project", None))
    agent = BoardLensAgent(
        model=client,
        toolbox=toolbox,
        max_steps=getattr(args, "max_steps", 6),
        max_tool_calls=getattr(args, "max_tool_calls", 12),
        max_total_tokens=getattr(args, "max_total_tokens", 200_000),
        trace_path=getattr(args, "trace", None),
    )
    question = getattr(args, "question", None) or "请体检这个工程，并按严重程度给出优先修复清单。"
    try:
        result = agent.run(question, project=getattr(args, "project", None))
    except LLMError as exc:
        print(f"模型调用失败：{exc}", file=sys.stderr)
        return 1
    print(result.answer)
    print(
        f"\n[model] {result.model or '-'} | tokens {result.usage.get('total_tokens', 0)}"
        f" | tools {len(result.tool_calls)} | stop {result.stopped_reason}",
        file=sys.stderr,
    )
    if getattr(args, "trace", None):
        print(f"[trace] {Path(args.trace).expanduser()}", file=sys.stderr)
    return 0

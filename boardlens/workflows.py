"""预置的专家工作流。

每个工作流对应一个“子智能体”：独立角色提示词 + 工具白名单 + 默认问题。
它们共享同一个确定性工具层，避免多个模型互相聊天带来的成本和不可控。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .agent import SYSTEM_PROMPT, TOOL_SPECS


TOOL_LABELS = {
    "boardlens_scan": "体检",
    "boardlens_review": "完整报告",
    "boardlens_diff": "改版对比",
    "boardlens_rules": "规则表",
}


@dataclass(frozen=True)
class Workflow:
    id: str
    name: str
    icon: str
    tagline: str
    description: str
    agent_name: str
    tools: tuple[str, ...]
    default_question: str
    needs_diff: bool = False
    role_prompt: str = ""

    @property
    def system_prompt(self) -> str:
        return f"{SYSTEM_PROMPT}\n\n【当前子智能体：{self.agent_name}】\n{self.role_prompt}"

    @property
    def tool_specs(self) -> list[dict[str, Any]]:
        allowed = set(self.tools)
        return [spec for spec in TOOL_SPECS if spec["function"]["name"] in allowed]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "icon": self.icon,
            "tagline": self.tagline,
            "description": self.description,
            "agent": self.agent_name,
            "tools": [
                {"name": name, "label": TOOL_LABELS.get(name, name)} for name in self.tools
            ],
            "needs_diff": self.needs_diff,
            "default_question": self.default_question,
        }


WORKFLOWS: dict[str, Workflow] = {
    "triage": Workflow(
        id="triage",
        name="工程体检",
        icon="🩺",
        tagline="先看全貌，再排修复优先级",
        description="适合第一次打开工程：统计图页/PCB/元件/网络/BOM，列出错误、警告和提示，给出先修什么。",
        agent_name="体检子智能体",
        tools=("boardlens_scan", "boardlens_review", "boardlens_rules"),
        default_question="请体检这个工程，按错误、警告、提示排序给出优先修复清单；如果未命中规则，明确说未发现阻断性问题，不要推测。",
        role_prompt=(
            "你只负责工程体检。先调用 boardlens_scan 看全貌；需要逐项解释时再调用 "
            "boardlens_review。不要做改版对比，不要给 DRC/DFM 或生产放行结论。"
            "重点说明：错误先修、警告需确认、提示可后处理；BOM 一行多位号是正常归并。"
        ),
    ),
    "diff": Workflow(
        id="diff",
        name="改版评审",
        icon="🔀",
        tagline="回答改了什么、影响哪里",
        description="对比旧版和新版：增删元件、值/封装/贴片面变化、每个焊盘的网络变化，按电气/制造/装配/文档分类。",
        agent_name="改版评审子智能体",
        tools=("boardlens_diff", "boardlens_scan", "boardlens_rules"),
        default_question="请对比旧版和新版，说明变更事实、影响维度和需要人工确认的设计点；不要写风险可控或可生产。",
        needs_diff=True,
        role_prompt=(
            "你只负责改版评审。必须调用 boardlens_diff，并把工具返回的 reproduction 原样写进复现命令。"
            "只描述变更事实和影响维度；设计判断只能写“需确认设计意图/需人工评审”。"
            "不要评价风险可控、可生产、可交付。"
        ),
    ),
    "bom": Workflow(
        id="bom",
        name="BOM 与制造",
        icon="📦",
        tagline="位号、封装、贴片面、BOM 归并",
        description="重点检查 BOM001-005：缺位号、位号重复、缺器件、缺封装、原理图/PCB 不一致；解释 BOM 归并是否正常。",
        agent_name="BOM 审核子智能体",
        tools=("boardlens_scan", "boardlens_review", "boardlens_rules"),
        default_question="请重点审查 BOM 和制造相关项：位号、重复位号、器件/封装缺失、原理图与 PCB 一致性、贴片面；说明哪些是正常归并，哪些需要人工确认。",
        role_prompt=(
            "你只负责 BOM 与制造可读性。优先调用 boardlens_scan；需要明细时调用 boardlens_review。"
            "重点看 BOM001-005。BOM 是归并清单，一行多个位号正常；value 为 '-' 只表示属性为空，不等于型号不同。"
            "不要判断是否符合嘉立创 BOM 规范，不要给 DFM/可生产结论。"
        ),
    ),
    "net": Workflow(
        id="net",
        name="网络与连接",
        icon="🔌",
        tagline="未连接焊盘、单焊盘网络、命名",
        description="重点检查 NET001-004：焊盘未连接、单焊盘网络、网络名重复、自动网络名；区分事实与推测。",
        agent_name="网络审核子智能体",
        tools=("boardlens_scan", "boardlens_review", "boardlens_rules"),
        default_question="请重点审查网络与连接：未连接焊盘、单焊盘网络、网络名重复/自动命名；明确哪些是规则命中，哪些只是推测。",
        role_prompt=(
            "你只负责网络与连接。优先调用 boardlens_scan；需要焊盘明细时调用 boardlens_review。"
            "重点看 NET001-004。网络数少本身不能证明漏连；只有规则命中或工具返回未连接焊盘/单焊盘网络时才写事实，否则标“推测，需人工确认”。"
            "不要做 DRC 或电气规则签核。"
        ),
    ),
    "rules": Workflow(
        id="rules",
        name="规则问答",
        icon="📖",
        tagline="解释规则编号和检查边界",
        description="解释 BOM001-005、NET001-004、PRJ001-006 的含义、默认级别和已知误报，适合写评审意见时对照。",
        agent_name="规则解释子智能体",
        tools=("boardlens_rules", "boardlens_scan"),
        default_question="请解释当前工程中最值得关注的规则编号，以及每条规则的检查边界和可能的误报。",
        role_prompt=(
            "你只负责解释规则，不评价具体设计好坏。先调用 boardlens_rules 获取规则表；"
            "需要例子时再调用 boardlens_scan。只使用规则表里存在的编号，不要编造。"
        ),
    ),
}


def get_workflow(workflow_id: str | None) -> Workflow | None:
    if not workflow_id:
        return None
    return WORKFLOWS.get(workflow_id.strip().lower())


def list_workflows() -> list[dict[str, Any]]:
    return [workflow.to_dict() for workflow in WORKFLOWS.values()]

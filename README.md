# BoardLens Agent（板鉴智能体）

> 先让工具把事实查清楚，再让模型把话说清楚。

**参赛项目**：嘉立创EDA「AI驱动硬件开发工具生态热身赛」· **AI Agent 赛道**
**话题**：#嘉立创EDA AI生态热身赛
**仓库**：<https://github.com/wangshengqingfen/boardlens-agent>

BoardLens Agent 是一个面向嘉立创EDA专业版 `.eprj3` 工程的**工程审查智能体**。它把“解析工程、跑规则、对比改版”做成确定性工具，再让模型通过 function calling 选择工具、解释结果、排出修复优先级。工具层零第三方依赖、可离线运行；模型层只负责“理解和表达”，不接触文件写入。

模型层兼容任何 OpenAI Chat Completions 接口：CLI 默认阿里云百炼 Qwen；Studio 在没有配置 Key 时默认选中 DeepSeek，也可以在界面里切回 Qwen、OpenAI、本地 Ollama/vLLM/LM Studio，或自填一个兼容地址。换模型不需要改代码，只改环境变量或 `--provider`。

---

## 1. 它解决什么问题

硬件改版评审通常靠人眼对照原理图和 PCB：

- 换了封装，BOM 和钢网要不要重出？
- 改了上拉电阻值，哪些网络受影响？
- 位号重复、焊盘没连、原理图和 PCB 对不上，能不能在出板前发现？
- AI 助手想帮忙看工程，却读不懂 EDA 的私有格式，或者只能“猜”。

BoardLens 的思路是：

1. **先把 `.eprj3` 解析成稳定模型**：图页、PCB、元件、封装、焊盘、网络、BOM。
2. **把体检和改版影响做成可重复的规则**：15 条稳定编号，输出 Markdown / HTML / JSON。
3. **把规则包装成 Agent 工具**：模型只负责决定“查什么、怎么解释、先修哪个”，所有数字都来自工具。
4. **把过程写进 trace**：每一轮模型消息、工具参数、工具结果都可回放，方便评审和复现。

---

## 2. Agent 是怎么工作的

```text
用户问题（中文）
   │
   ▼
模型层（OpenAI 兼容：Qwen / DeepSeek / OpenAI / Ollama）
   │  function calling
   ├── boardlens_scan    → 工程统计 + 问题清单
   ├── boardlens_review  → 完整 JSON 体检数据
   ├── boardlens_diff    → 两版工程影响分析
   └── boardlens_rules   → 15 条规则的含义
   │
   ▼
确定性工具层（parser / checks / diff / report）
   │
   ▼
中文结论 + 优先修复清单 + 复现命令
   │
   ▼
out/agent-trace.jsonl（完整对话与工具结果）
```

**边界**：模型不直接读写工程文件，不能编造元件/网络；工具返回什么，它才能说什么。工具层只读，不改工程。

---

## 3. 功能

| 能力 | 命令 | 说明 |
| --- | --- | --- |
| 本地 Web 界面 | `boardlens ui` | BoardLens Studio：体检、问题、BOM、改版、Agent、报告，浏览器里点选 |
| 专家工作流 | 界面「工作流」页 | 5 个子智能体：体检 / 改版评审 / BOM / 网络 / 规则问答，各自独立角色、工具白名单和默认问题 |
| 自然语言体检 | `boardlens agent "..."` | 模型选择工具并解释；需要任一兼容服务的 Key |
| 工程体检 | `boardlens scan` | 图页/PCB/元件/网络/BOM 统计 + 主要问题 |
| 完整体检报告 | `boardlens review` | Markdown / HTML / JSON，可写入文件 |
| 改版影响分析 | `boardlens diff` | 增删元件、器件/值/封装/贴片面、引脚网络、网络改名 |
| 嘉立创官方 DRC | `boardlens jlc --project ...` | 只读调用本机专业版，和静态规则并列对照；需安装嘉立创EDA专业版 |
| CI 阻断 | `review --fail-on warning`、`diff --fail-on-change` | 达到条件返回退出码 2 |
| 其他 AI 客户端接入 | `boardlens mcp` | MCP stdio server，暴露 scan/review/diff 三个工具 |

### 15 条检查规则

| 编号 | 级别 | 检查 |
| --- | --- | --- |
| BOM001 | 错误 | 元件缺少位号 |
| BOM002 | 错误 | 位号重复 |
| BOM003 | 错误 | 元件缺少器件信息 |
| BOM004 | 警告 | 元件缺少封装 |
| BOM005 | 错误 | 原理图/PCB 位号不一致 |
| NET001 | 警告 | 焊盘未连接 |
| NET002 | 警告 | 单焊盘网络 |
| NET003 | 警告 | 网络名忽略大小写/空格后重复 |
| NET004 | 提示 | 自动网络名（最多 10 条） |
| PRJ001 | 错误 | 没有图页或没有 PCB |
| PRJ002 | 提示 | 空图页 |
| PRJ003 | 错误 | 工程没有可识别元件 |
| PRJ004 | 错误 | PCB 没有元件 |
| PRJ005 | 提示 | 多板工程（当前按合并位号统计） |
| PRJ006 | 警告 | 解析告警（索引找不到文件等） |

---

## 4. 安装

要求：**Python 3.10+**。工具层不需要第三方包；Agent 只通过标准库 `urllib` 调用模型 HTTP 接口。

```bash
git clone https://github.com/wangshengqingfen/boardlens-agent
cd boardlens
python -m boardlens --version
```

也可以安装成命令行工具（可选）：

```bash
python -m pip install -e .
boardlens --version
```

> Windows 上如果 `python` 指向 Microsoft Store 的别名，请改用 `py -3`，或使用 Python 安装目录里的 `python.exe`。

---

## 5. 快速开始

### 一键配置与启动（推荐）

Windows 双击：

```text
run.cmd
```

或者在仓库根目录：

```powershell
python start.py
```

它会自动检查 Python 3.10+、项目文件、ffmpeg，然后**打开本地 Web 界面**：

```text
http://127.0.0.1:8765/
```

![BoardLens Studio 界面](docs/images/studio.png)

界面里可以：

1. 输入或选择 `.eprj3` 工程，点「开始体检」
2. 看概览、问题清单、BOM、图页/PCB
3. 输入旧版/新版路径，做改版影响对比
4. 在 Agent 页选服务商、填 Key（也可用环境变量），让它解释问题
5. 生成并下载 HTML / Markdown / JSON 报告

没有配置 Key 时默认选中 DeepSeek；也可以在 `run.cmd` 后面加 `--provider qwen`，或直接在界面里切换服务商。Key 可以现场填，也可以提前放到环境变量里。

### 5.1 五个专家工作流

界面左侧「工作流」页把审查拆成 5 个独立子智能体。每个工作流有自己的角色提示词、工具白名单和默认问题；它们共享同一套确定性工具，不靠多个模型互相聊天。

| 工作流 | 子智能体 | 工具白名单 | 适合 |
| --- | --- | --- | --- |
| 工程体检 | 体检子智能体 | scan / review / rules | 第一次打开工程，先看全貌和优先修复清单 |
| 改版评审 | 改版评审子智能体 | diff / scan / rules | 回答“改了什么、影响哪里”，需要旧版和新版路径 |
| BOM 与制造 | BOM 审核子智能体 | scan / review / rules | 位号、封装、贴片面、BOM 归并 |
| 网络与连接 | 网络审核子智能体 | scan / review / rules | 未连接焊盘、单焊盘网络、命名 |
| 规则问答 | 规则解释子智能体 | rules / scan | 解释 BOM001-005 / NET001-004 / PRJ001-006 的边界 |

![BoardLens Studio 工作流](docs/images/studio-workflows.png)

选一个工作流后，Agent 页会自动切换角色、默认问题和可用工具；改版评审还会展开旧版/新版输入框。工具白名单在服务端强制，模型即使想调外部工具也会被拒绝。

常用参数：

```powershell
python start.py --check      # 只检查环境与离线功能，不消耗 token
python start.py --demo       # 不开界面，跑命令行演示
python start.py --record     # 命令行演示并录屏，每步按 Enter
python start.py --no-agent   # 只跑离线功能
python start.py --project D:\path\to\your.eprj3
```

也可以只启动界面：

```powershell
python -m boardlens ui --project tests/fixtures/example --port 8765
```

`--host` 默认 `127.0.0.1`，只监听本机；`--port 0` 会自动选空闲端口；`--no-browser` 不自动打开浏览器。

### 只跑演示（不配置）

```powershell
python demo.py
```

它会自动生成 `out/demo-v2`，依次运行 `scan`、`review`、`diff`、`agent`，并留下：

- `out/report.html`
- `out/diff.md`
- `out/agent-trace.jsonl`

没有设置任何模型 Key 时，前 3 步照常运行，Agent 步骤自动跳过，不会报错。

录演示视频时用：

```powershell
python demo.py --record
```

它会自动开始/停止 ffmpeg，输出 `out/screen-raw.mp4`，不需要另开窗口。想按自己的语速讲，加 `--wait`：

```powershell
python demo.py --record --wait
```

每步结束后按 Enter 再继续；不按就一直停在这一步。

其他选项：

```powershell
python demo.py --no-agent      # 只跑离线步骤
python demo.py --pause 8       # 每步间隔 8 秒
```

### 5.2 接入嘉立创官方 DRC（可选）

BoardLens 的静态规则不替代嘉立创EDA 的 DRC。安装专业版后可只读调用官方引擎，把两边结果放在同一份报告里：

```powershell
python -m boardlens jlc --status
python -m boardlens jlc --project tests\fixtures\example
python -m boardlens jlc --project tests\fixtures\example --json
```

官方样例的对照很有说服力：

| 检查 | 结果 |
| --- | --- |
| BoardLens 静态规则 | 0 错误 / 0 警告 / 0 提示 |
| 嘉立创官方 DRC | 15 条：14 × No Connection，1 × Netlist Error |

Studio 的「报告导出」页也有「运行官方 DRC」按钮，会显示分类计数和前 8 条问题。这个功能只读：headless 打开工程、跑 DRC、自动关闭会话，不修改 `.eprj3`、不上传工程。

> 注意：嘉立创目前没有公开的“设计 AI 模型 API”。BoardLens 接入的是官方 EDA/DRC 引擎，不是假装调用嘉立创 AI；等官方开放设计 AI API，再加 provider 适配器。详见 [docs/jlc.md](docs/jlc.md)。

![BoardLens Studio 官方 DRC 入口](docs/images/studio-jlc.png)

### 手动分步

仓库自带官方 `.eprj3` 样例，位于 `tests/fixtures/example`。

```bash
# 1) 快速体检（不需要模型）
python -m boardlens scan tests/fixtures/example

# 2) 生成 HTML 报告
python -m boardlens review tests/fixtures/example --format html --out out/report.html

# 3) 生成 JSON（适合 CI / 二次开发）
python -m boardlens review tests/fixtures/example --format json --out out/report.json

# 4) 两版工程对比
python -m boardlens diff tests/fixtures/example tests/fixtures/example

# 5) 有警告就让 CI 失败
python -m boardlens review tests/fixtures/example --fail-on warning

# 6) 启动 MCP server
python -m boardlens mcp --project tests/fixtures/example
```

`scan` 在官方样例上的输出：

```text
BoardLens · 工程体检
工程: eprj3-example
路径: tests\fixtures\example
图页 3 | PCB 1 | 元件 12 | 网络 2 | BOM 3 行
问题: 0 错误 / 0 警告 / 0 提示
结论: 未发现阻断性问题
```

### 运行 Agent

先选服务商并设置 Key（只放环境变量，不要写进仓库）。默认 Qwen：

```powershell
$env:BOARDLENS_PROVIDER = "qwen"
$env:DASHSCOPE_API_KEY = "sk-..."
# $env:BOARDLENS_MODEL = "qwen-plus"   # 可选
```

换成 DeepSeek：

```powershell
$env:BOARDLENS_PROVIDER = "deepseek"
$env:DEEPSEEK_API_KEY = "sk-..."
# $env:BOARDLENS_MODEL = "deepseek-flash"   # 默认值
```

换成任意 OpenAI 兼容端点（vLLM、LM Studio、公司网关等）：

```powershell
$env:BOARDLENS_PROVIDER = "custom"
$env:BOARDLENS_BASE_URL = "https://your-endpoint/v1"
$env:BOARDLENS_API_KEY = "sk-..."
$env:BOARDLENS_MODEL = "your-model"
```

本地 Ollama 不需要 Key：

```powershell
$env:BOARDLENS_PROVIDER = "ollama"
# 默认 http://127.0.0.1:11434/v1，模型 qwen2.5:7b
```

也可以不设 `BOARDLENS_PROVIDER`，只设服务商专属 Key（`DASHSCOPE_API_KEY` / `DEEPSEEK_API_KEY` / `OPENAI_API_KEY`），客户端会自动识别。旧版 Qwen 配置继续有效。

然后：

```powershell
python -m boardlens agent "帮我体检这个工程，先修哪个问题？" --project tests/fixtures/example --trace out/agent-trace.jsonl
```

临时切换服务商也可以在命令行加 `--provider deepseek`；`--model` 和 `--base-url` 可继续覆盖默认值。

也可以问改版：

```powershell
python -m boardlens agent "对比这两版，哪些改动会影响制造？" --project tests/fixtures/example --trace out/diff-trace.jsonl
```

> Agent 的模式是“工具先查、模型后说”。如果模型接口不可用，`scan/review/diff/mcp` 仍可完全离线使用。

### 模型服务商对照

| `--provider` | 默认地址 | 默认模型 | Key 环境变量 |
| --- | --- | --- | --- |
| `qwen` | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` | `DASHSCOPE_API_KEY` |
| `deepseek` | `https://api.deepseek.com/v1` | `deepseek-flash` | `DEEPSEEK_API_KEY` |
| `openai` | `https://api.openai.com/v1` | `gpt-4o-mini` | `OPENAI_API_KEY` |
| `ollama` | `http://127.0.0.1:11434/v1` | `qwen2.5:7b` | 不需要 |
| `custom` | 由 `BOARDLENS_BASE_URL` 指定 | 由 `BOARDLENS_MODEL` 指定 | `BOARDLENS_API_KEY` |

所有服务商走同一套 `/chat/completions` 协议；`BOARDLENS_API_KEY` 可统一覆盖任意服务商的 Key。

### 退出码

| 退出码 | 含义 |
| --- | --- |
| 0 | 成功；`review` 未达到 `--fail-on` 条件 |
| 1 | 路径/格式/解析错误，或 Agent 的 Key/模型调用失败 |
| 2 | `review` 达到 `--fail-on` 条件，或 `diff --fail-on-change` 发现差异 |

---

## 6. 五个可运行案例

```bash
python examples/run_cases.py
```

脚本会从官方样例复制临时工程、做最小变异，再检查 BoardLens 是否给出预期规则；**不会修改仓库里的样例**。

| # | 场景 | 预期结果 | 实际验证方式 |
| --- | --- | --- | --- |
| 1 | 干净工程 | 0 错误 / 0 警告；12 个元件、3 行 BOM | 解析官方样例并体检 |
| 2 | 缺封装 | 报 `BOM004`，定位到 R1 | 清空 R1 的 `Footprint` |
| 3 | 焊盘未连接 | 报 `NET001`，R1 未连接焊盘为 `1` | 删除 R1.1 的 `PAD_NET` |
| 4 | 单焊盘网络 | 报 `NET002`，`SIG_SINGLE` 只有 1 个引脚 | 把一个 VCC 焊盘改名为 `SIG_SINGLE` |
| 5 | 改版影响 | `diff` 报 `R1` 值变更，影响分类为电气 | 把 R1 的值改为 `10k` |

当前输出：

```text
[1/5] 01-干净工程 ... 通过
[2/5] 02-缺封装 ... 通过
[3/5] 03-焊盘未连接 ... 通过
[4/5] 04-单焊盘网络 ... 通过
[5/5] 05-改版影响 ... 通过

结果：5/5 通过
```

更多文档：

- [Agent 使用与成本控制](docs/agent.md)：模型服务商切换、Qwen 开通、trace、预算、验证记录。
- [规则说明](docs/rules.md)：每条规则查什么、怎么判、为什么会误报。
- [嘉立创官方 DRC 接入](docs/jlc.md)：只读桥、CLI/Studio 用法、样例对照与边界。
- [与嘉立创生态对齐建议](docs/strategy.md)：公开信号、产品定位、三阶段路线图、边界。
- [演示视频脚本](docs/demo.md)：录屏分镜和旁白。
- [报名与提交资料](docs/submission.md)：报名页可复制的项目简介、目标验收表、推送步骤。

---

## 7. 测试

```bash
python -m unittest discover -s tests -t . -v
```

当前共 **87 个测试**，覆盖：

- 记录格式解析（`outer||inner|`、空 inner、多文档、索引文件）
- 官方样例的图页/PCB/元件/网络/BOM 数量与器件合并
- BOM001 / BOM002 / BOM004 / BOM005、NET001 / NET002 / NET003、PRJ001
- Markdown / HTML / JSON 报告
- 改版 diff：值变化、位号重命名、网络改名、无差异
- MCP：initialize、tools/list、scan/review 调用、未知工具、stdio 子进程
- 本地 Web UI：`/api/state`、静态文件、scan/review/diff、非法工程、无 Key 的 Agent 错误
- 嘉立创 DRC 桥：PCB 选择、结果归一化、CLI 调用参数、会话关闭（用 fake runner，不依赖 EDA）
- 工作流：5 个子智能体的唯一性、工具白名单、角色提示词、未知工作流、改版路径校验、子智能体工具注入
- CLI：scan JSON、review 写文件、`--fail-on`、`--fail-on-change`、错误路径
- Agent：工具选择、非法参数、max_steps、max_tool_calls、token 预算、trace、CLI 错误路径
- 模型客户端：Qwen/DeepSeek/OpenAI/Ollama 配置、请求体、响应解析、HTTP 错误、本地 HTTP mock 端到端

测试不依赖网络、不依赖 EDA 客户端、不需要真实 API Key。

---

## 8. Agent 的成本与安全

| 控制项 | 默认值 | 作用 |
| --- | --- | --- |
| 单次回复 `max_tokens` | 1200 | 防止模型长篇输出 |
| Agent 轮数 `max_steps` | 6 | 防止无限循环 |
| 工具调用次数 `max_tool_calls` | 12 | 防止反复扫工程 |
| 总 token 预算 `max_total_tokens` | 200000 | 最后一道闸 |
| 工具结果截断 | 每类最多 80 条 | 不把整工程塞进上下文 |

- Key 只从环境变量读取（`DASHSCOPE_API_KEY` / `DEEPSEEK_API_KEY` / `OPENAI_API_KEY` / `BOARDLENS_API_KEY`）；trace 不记录 Key。
- 工具层只读；模型没有写文件工具。
- 免费额度 + 50 元预算足够完成开发与演示；实际计费以百炼控制台为准。
- 真实 `qwen-plus` 体检已于 2026-12-05 跑通（3412 tokens，1 次工具调用）；改版对比也已跑通（2870 tokens，1 次工具调用，`R1` 空值→`10k`，electrical）；真实 `deepseek-flash` 体检已于 2026-12-12 在 STM32Ruler 真实工程跑通（5242 tokens，1 次工具调用）；trace 见 `docs/agent.md`。

---

## 9. MCP：让其他 AI 助手读工程

MCP（Model Context Protocol）server 通过 stdio 提供三个工具：

- `boardlens_scan`：工程统计 + 主要问题
- `boardlens_review`：完整报告（markdown/html/json）
- `boardlens_diff`：两版工程影响分析（markdown/json）

通用 MCP 客户端配置示例：

```json
{
  "mcpServers": {
    "boardlens": {
      "command": "python",
      "args": ["-m", "boardlens", "mcp", "--project", "D:/path/to/your.eprj3"]
    }
  }
}
```

如果启动时带了 `--project`，调用工具时可以省略 `project` 参数；否则在参数里传工程路径。

---

## 10. 目录结构

```text
boardlens/
├─ boardlens/
│  ├─ model.py       # 数据类：Component / Page / Pcb / Issue / Project
│  ├─ parser.py      # .eprj3 记录、文档、工程索引、原理图/PCB 解析
│  ├─ checks.py      # BOM / NET / PRJ 规则
│  ├─ diff.py        # 两版工程对比与影响分类
│  ├─ report.py      # Markdown / HTML / JSON 报告
│  ├─ llm.py         # OpenAI 兼容 HTTP 客户端（Qwen/DeepSeek/OpenAI/Ollama）
│  ├─ agent.py       # 工具定义、Agent 循环、trace、成本上限
│  ├─ workflows.py   # 5 个专家工作流 / 子智能体（角色 + 工具白名单）
│  ├─ mcp.py         # MCP stdio server（JSON-RPC 2.0）
│  ├─ studio.py      # 本地 Web 界面后端（http.server）
│  ├─ studio_assets/ # 单页 HTML / CSS / JS，无前端依赖
│  ├─ jlc.py         # 嘉立创EDA CLI 只读桥：官方 DRC
│  └─ cli.py         # scan / review / diff / agent / jlc / mcp / ui
├─ tests/
│  ├─ fixtures/example/   # 官方 .eprj3 样例
│  ├─ helpers.py
│  ├─ test_core.py
│  ├─ test_integration.py
│  ├─ test_llm.py
│  ├─ test_agent.py
│  ├─ test_workflows.py
│  ├─ test_http_client.py
│  ├─ test_jlc.py
│  └─ test_studio.py
├─ examples/
│  ├─ run_cases.py
│  └─ make_demo_variant.py
├─ docs/
│  ├─ agent.md
│  ├─ rules.md
│  ├─ jlc.md
│  ├─ demo.md
│  ├─ voiceover.md
│  ├─ submission.md
│  └─ images/
│     ├─ studio.png
│     ├─ studio-jlc.png
│     └─ studio-workflows.png
├─ demo.py            # 命令行演示 / 自动录屏
├─ start.py           # 一键配置：默认打开 Studio，--demo 跑命令行演示
├─ run.cmd            # Windows 双击入口（默认打开 Studio）
├─ pyproject.toml
├─ LICENSE
└─ README.md
```

---

## 11. 设计取舍

1. **确定性工具先行**：模型不直接算 BOM、不猜网络；所有事实来自 parser/checks/diff。
2. **零第三方依赖**：工具层只用 Python 标准库，评委和同学 clone 下来就能跑；模型调用也用 `urllib`，不需要 SDK。
3. **直接解析 `.eprj3`**：体检/对比不依赖 GUI 或 CLI；需要 DRC、截图时再调嘉立创EDA CLI 即可。
4. **原理图封装为空时不误报**：官方样例中原理图 `Footprint` 属性多为 `null`，封装要从 PCB 同位号合并；BoardLens 先合并再检查 BOM004。
5. **网络连接以 PCB `PAD_NET` 为准**：当前不做完整的原理图导线追踪，避免把“画了线但没生成网络”误判为已连接。
6. **JSON 不含时间戳**：方便 CI 做稳定 diff；Markdown/HTML 才带生成时间。
7. **只读工具 + 预算上限**：AI 不能改工程，也不能无限调用；适合让学生/个人开发者放心演示。

---

## 12. 已知限制

- 只支持 `.eprj3` 文件夹工程，不支持旧的 `.eprj` / `.eprj2`。
- 静态检查，不替代 DRC/ERC；不检查线宽、间距、阻抗、叠层等几何规则。
- 原理图导线没有做完整网络追踪；网络规则主要基于 PCB 的 `PAD_NET`。
- 多板工程当前按合并后的位号统计，可能误报重复位号（会给出 `PRJ005` 提示）。
- 设计变体（Variant）、层次图跨页网络、面板文件尚未覆盖。
- 器件/封装名依赖工程内的 `DEVICE` / `FOOTPRINT` 文档；外部库未解析。
- BOM 的“值”字段在样例中为空，当前按 `(device, footprint, value)` 分组。
- 真实模型调用需要网络与 API Key；离线时只能用工具层。

---

## 13. 目标验收表

| 目标 | 验收方式 | 状态 |
| --- | --- | --- |
| 解析官方 `.eprj3` 样例 | `python -m boardlens scan tests/fixtures/example` 输出 3 图页 / 1 PCB / 12 元件 / 2 网络 | 通过 |
| 工程体检规则可触发 | 5 个案例覆盖 BOM004、NET001、NET002、diff | 通过（5/5） |
| 单元/集成测试 | `python -m unittest discover -s tests -t . -v` | 通过（87 个） |
| CLI 可用 | `scan` / `review` / `diff` / `agent` / `jlc` / `mcp` / `ui` 七个子命令 | 通过（agent 用 mock 模型测试） |
| 报告格式 | Markdown / HTML / JSON 三种输出 | 通过 |
| CI 阻断 | `review --fail-on warning`、`diff --fail-on-change` 返回 2 | 通过 |
| MCP 接入 | initialize / tools/list / tools/call + stdio 子进程测试 | 通过 |
| 多服务商兼容 | Qwen 默认；DeepSeek/OpenAI/Ollama/custom 通过环境变量或 `--provider` 切换 | 通过（本地 mock + 真实 DeepSeek） |
| OpenAI HTTP 协议 | 本地 mock：请求体、鉴权、工具调用、HTTP 错误 | 通过 |
| 真实 `qwen-plus` 调用 | 体检与改版对比均已用真实 Key 跑通（2026-12-05，3412 / 2870 tokens，trace 见 `docs/agent.md`） | 通过 |
| 真实 `deepseek-flash` 调用 | Studio Agent 对真实 STM32Ruler 工程体检（2026-12-12，5242 tokens，1 次工具，0 错误/1 警告/1 提示） | 通过 |
| 一键配置与启动 | 双击 `run.cmd`，或 `python start.py --check` 通过 | 通过 |
| 本地 Web 界面 | `python -m boardlens ui` 打开 Studio，体检/改版/Agent/报告可用 | 通过（API 测试 + 无头浏览器渲染） |
| 嘉立创官方 DRC | `boardlens jlc --project ...` 只读调用本机专业版，样例 15 条 vs 静态 0 条 | 通过（真实 EDA 实测） |
| GitHub 公开仓库 + 持续提交 | 已推送 Public 仓库（30+ 个提交），后续按周末迭代 | 通过（已推送） |
| 演示视频 | 录屏：体检 → 改版对比 → Agent 工具调用 → 测试 | 待录制 |
| 报名立项 | 已提交并通过审核 | 通过 |

---

## 14. 比赛交付清单

- [x] 中文 README（安装、运行命令、案例预期结果、验收表）
- [x] 至少 3 个可运行测试案例（实际 5 个）
- [x] 自动化测试（87 个，unittest）
- [x] 演示用的真实 `.eprj3` 样例
- [x] Qwen function calling Agent + 可复现 trace
- [x] 一键配置与启动（`run.cmd` / `start.py`）
- [x] 本地 Web 界面 BoardLens Studio（体检/改版/Agent/报告）
- [x] 嘉立创EDA 官方 DRC 只读接入（`jlc`，静态规则与官方签核对照）
- [x] 成本上限与只读安全边界
- [x] GitHub 公开仓库（<https://github.com/wangshengqingfen/boardlens-agent>）
- [x] 真实 `qwen-plus` 体检（2026-12-05，3412 tokens，trace 见 `docs/agent.md`）
- [x] 真实 `qwen-plus` 改版对比（`old` / `new` 两版工程）
- [x] 真实 `deepseek-flash` 体检（2026-12-12，真实 STM32Ruler 工程，5242 tokens，1 次工具）
- [ ] 演示视频（平台不限）
- [x] README 带话题 `#嘉立创EDA AI生态热身赛`（视频待录制）
- [x] 从启动起持续 Commit/PR（已推送 30+ 个提交）

---

## 15. 后续计划

- 增加 `boardlens agent --project ...` 的多轮追问模式（保持同一 trace）。
- 增加规则抑制配置，让真实工程可以忽略已知误报。
- `diff` 增加 BOM/位号/封装的 CSV 导出，方便采购和贴片核对。
- 增加 GitHub Action 示例：PR 里自动跑 `review --fail-on error` 和 `diff`。
- 支持设计变体（Variant）与多板工程的按板检查。
- 用真实项目（如 555 呼吸灯板）做端到端演示，补更多 fixture。

---

## 16. 许可证

MIT License，见 [LICENSE](LICENSE)。

`tests/fixtures/example` 是嘉立创EDA 官方格式仓库的示例工程，仅作只读测试 fixture，来源与版权说明见 [NOTICE.md](NOTICE.md)。

---

如果这个项目对你有帮助，欢迎在赛事页面给 BoardLens Agent 投票，或提 Issue 告诉我你想让 Agent 检查的工程问题。

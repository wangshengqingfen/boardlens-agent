# 报名与提交资料（AI Agent 赛道）

> 用途：复制到赛事报名页 / 提交页。带 `<...>` 的内容请在提交前替换成真实信息。
> 赛事官网：https://oshwhub.com/activities/ai-hardware-tool-ecosystem

---

## 1. 基本信息（报名页）

| 字段 | 填写 |
| --- | --- |
| 项目名称 | **BoardLens Agent（板鉴智能体）** |
| 参赛赛道 | **AI Agent 赛道** |
| 项目类型 | 硬件工程审查 Agent / 嘉立创EDA `.eprj3` 解析 / 工具调用 |
| 使用模型 | 阿里云百炼 **Qwen**（`qwen-plus`）或 **DeepSeek**（`deepseek-flash`），均为 OpenAI 兼容接口，支持 function calling；演示默认 DeepSeek |
| GitHub 仓库 | `https://github.com/wangshengqingfen/boardlens-agent` |
| 演示视频 | `<视频链接>` |
| 作者 | `<你的名字或昵称>` |
| 身份 | 高中生 / 个人参赛 |

> 每人只能报名 1 次、提交 1 个项目、选择 1 个赛道。报名时请选 **AI Agent 赛道**，不要选工具生态。

---

## 2. 一句话介绍

> 让 Qwen 通过 function calling 调用 BoardLens 的确定性工程检查工具：先查清 `.eprj3` 的元件、BOM、网络和改版差异，再用中文告诉硬件工程师“先修哪个、为什么”。

---

## 3. 项目简介（约 300 字，可直接粘贴）

BoardLens Agent（板鉴智能体）是一个面向嘉立创EDA `.eprj3` 工程的 AI 工程审查助手。它不让模型“凭空看工程”，而是先把工程解析成稳定模型，再通过 15 条确定性规则做体检和改版影响分析，最后把这些能力包装成 4 个工具，交给阿里云百炼的 Qwen 通过 function calling 调用。

用户用中文提问，例如“帮我体检这个工程，先修哪个问题？”“对比这两版，哪些改动会影响制造？”。Qwen 会选择 `boardlens_scan`、`boardlens_review`、`boardlens_diff`、`boardlens_rules`，读取工具返回的统计、问题、BOM 和变更，再按“错误 > 警告 > 提示”给出结论、优先修复清单和复现命令。

项目用 Python 标准库实现，工具层零第三方依赖、可离线运行；模型只负责理解和表达，不直接改工程。Agent 有 6 轮、12 次工具调用、20 万 token 的硬上限，并输出 JSONL trace，方便复现和评审。

---

## 4. 项目说明（约 600 字，提交页/README 可复用）

### 4.1 背景

硬件改版评审通常靠人眼对照原理图和 PCB。换封装、改电阻值、网络改名、位号重复，这些变化在图上不显眼，却会影响 BOM、钢网、贴片和调试。嘉立创EDA 的 `.eprj3` 已经是结构化文件夹工程，但它的记录格式是给软件读的，人很难直接 review，通用 AI 助手也缺少稳定入口，容易“猜”。

### 4.2 做法

BoardLens 先做“解析”，再做“规则”，最后做“Agent”：

- **解析**：按 `outer||inner|` 拆分记录，按 `DOCHEAD` 分文档，读取工程索引 `profile` 定位图页/PCB；把原理图与 PCB 按位号合并，解决“原理图封装为 null、封装只在 PCB”这一常见情况。
- **规则**：15 条稳定编号的规则，覆盖 BOM（BOM001–005）、网络（NET001–004）、工程（PRJ001–006）。规则只做静态检查，不替代 DRC/ERC。
- **官方 DRC 对照**：`boardlens jlc` 通过本机嘉立创EDA 专业版 CLI，只读打开工程、跑官方 DRC、自动关闭会话；Studio 里把“静态规则 0 条 / 官方 DRC 15 条”并列展示，明确两层检查的边界。
- **工具**：`boardlens_scan` 快速体检；`boardlens_review` 完整 JSON；`boardlens_diff` 两版工程影响；`boardlens_rules` 查规则含义。
- **界面**：`boardlens ui` 启动本地 BoardLens Studio，浏览器里完成体检、问题/BOM 查看、改版对比、Agent 对话和报告下载；只监听 `127.0.0.1`。
- **专家工作流**：5 个子智能体（体检 / 改版评审 / BOM / 网络 / 规则问答），各自独立角色提示词、工具白名单和默认问题；选工作流后 Agent 自动切换角色，服务端拒绝白名单外的工具调用。
- **Agent**：模型通过 OpenAI 兼容接口做 function calling（默认 Qwen，可切换 DeepSeek/OpenAI/Ollama）；最多 6 轮、12 次工具调用、20 万 token；达到上限后只做一次“不调工具”的总结。
- **trace**：assistant / tool / final 三类 JSONL 记录，包含 model、usage、工具参数和结果，便于复现。

![BoardLens Studio 界面](images/studio.png)

![BoardLens Studio 工作流](images/studio-workflows.png)

![BoardLens Studio 官方 DRC 入口](images/studio-jlc.png)

### 4.3 技术亮点

- **确定性工具 + 模型解释**：BOM、网络、diff 都由代码算，模型不编造数字。
- **零第三方依赖**：解析、规则、报告、HTTP 客户端全部用 Python 标准库，评委 clone 下来就能跑。
- **改版影响分类**：不是文本 diff，而是按位号/焊盘网络比较，能识别“网络改名但引脚集合不变”。
- **成本可控**：`max_tokens`、轮数、工具次数、总 token 四道上限；只发摘要，不发整工程。
- **只读安全**：模型没有写文件工具，不能改工程。
- **可验证**：5 个案例 + 87 个测试，其中 Agent/HTTP 用脚本化 FakeModel 和本地 OpenAI 兼容 mock 覆盖；Web UI 用本地 HTTP 测试覆盖。

### 4.4 当前进度

- 已完成：解析器、15 条规则、diff、三种报告、CLI、MCP server、OpenAI 兼容模型客户端（Qwen/DeepSeek/OpenAI/Ollama）、Agent 工具循环、trace、本地 Web 界面 BoardLens Studio、嘉立创官方 DRC 只读桥（`jlc`）、5 个案例、87 个测试、中文 README、规则/Agent/演示/报名文档、GitHub Actions 配置、一键配置启动（`run.cmd` / `start.py`）；GitHub 公开仓库已推送（30+ 个提交）。
- 待完成：演示视频录制、作品提交；报名立项已提交并通过审核。真实 `qwen-plus` 体检与改版对比均已跑通（3412 / 2870 tokens，trace 见 `docs/agent.md`）；真实 `deepseek-flash` 体检已在 STM32Ruler 真实工程跑通（5242 tokens，1 次工具调用）。
- 后续：规则抑制配置、设计变体、多板按板检查、原理图导线网络追踪。

### 4.5 报名页「项目目标简述」（2000 字以内，按四段填写）

> 报名页要求按「场景与痛点 / 核心功能 / EDA 接入方案 / 预期交付与验证」四段写，不能直接提交模板。以下整段可直接替换模板。

```text
1. 场景与痛点：
面向嘉立创EDA .eprj3 工程的改版评审与交付前自检。硬件工程师改一个电阻值、换封装或改网络名后，要人眼对照原理图/PCB、BOM 和贴片文件；.eprj3 是软件可读的结构化记录，但人很难直接 review，通用 AI 又缺少稳定入口，容易编造位号、规则和结论。

2. 核心功能：
BoardLens Agent 用模型的 function calling（默认 Qwen，可切换 DeepSeek/OpenAI/Ollama 等 OpenAI 兼容服务）调用 4 个确定性工具：boardlens_scan（体检）、boardlens_review（完整 JSON）、boardlens_diff（两版影响）、boardlens_rules（规则解释）。覆盖 BOM001-005、NET001-004、PRJ001-006 共 15 条规则，输出中文结论、按错误>警告>提示排序的修复清单、电气/制造/装配/文档影响分类和可复现 CLI 命令。模型只负责选工具与解释，所有数字由代码计算，且有 6 轮/12 次工具/20 万 token 上限和 JSONL trace。

3. EDA 接入方案：
直接读取 .eprj3 文件夹工程：按 outer||inner| 解析记录，按 DOCHEAD 分文档，用工程索引 profile 定位 sch/<schematic>/<sheet>.esch2 与 pcb/<pcb>.epcb2；把原理图与 PCB 按位号合并，解决原理图封装为 null 的问题。工具层同时提供 CLI 与 MCP server，可被 Agent、IDE 或 CI 调用；不需要模型 Key 也能离线跑 scan/review/diff。

4. 预期交付与验证：
交付可运行 Python 包、CLI、MCP server、本地 Web 界面 BoardLens Studio、5 个可运行案例、87 项自动化测试、中文 README、规则文档和 3 分 30 秒演示视频。用官方 .eprj3 样例做基线（3 图页/1 PCB/12 元件/2 网络/3 行 BOM），再用变异工程验证 BOM004、NET001、NET002 和 R1 改值 diff；真实 qwen-plus 体检与改版对比已跑通（3412/2870 tokens），真实 deepseek-flash 体检也已在 STM32Ruler 工程跑通（5242 tokens），结果与工具输出一致。
```

---

## 5. 目标验收表（提交时附在 README/表单）

| 目标 | 验收方式 | 状态 |
| --- | --- | --- |
| 解析官方 `.eprj3` 样例 | `python -m boardlens scan tests/fixtures/example` 输出 3 图页 / 1 PCB / 12 元件 / 2 网络 | 通过 |
| 工程体检规则可触发 | 5 个案例覆盖 BOM004、NET001、NET002、diff | 通过（5/5） |
| 自动化测试 | `python -m unittest discover -s tests -t . -v` | 通过（87 个） |
| CLI | `scan` / `review` / `diff` / `mcp` / `agent` / `ui` | 通过（agent 用 mock 模型测试） |
| 报告格式 | Markdown / HTML / JSON | 通过 |
| CI 阻断 | `review --fail-on warning`、`diff --fail-on-change` 返回 2 | 通过 |
| MCP | initialize / tools/list / tools/call + stdio 子进程测试 | 通过 |
| 本地 Web 界面 | `python -m boardlens ui` 启动；体检/改版/Agent/报告 | 通过（HTTP 测试 + 无头浏览器渲染） |
| Qwen HTTP 协议 | 本地 OpenAI 兼容 mock：请求体、鉴权、工具调用、HTTP 错误 | 通过 |
| 真实 `qwen-plus` 调用 | 体检与改版对比均已用真实 Key 跑通（2026-12-05，3412 / 2870 tokens，trace 见 `docs/agent.md`） | 通过 |
| 真实 `deepseek-flash` 调用 | Studio Agent 对真实 STM32Ruler 工程体检（2026-12-12，5242 tokens，1 次工具，0 错误/1 警告/1 提示） | 通过 |
| GitHub 公开仓库 + 持续提交 | 已推送 Public 仓库（30+ 个提交），后续按周末迭代 | 通过（已推送） |
| 演示视频 | 录屏：Web UI 体检 → 改版对比 → Agent 工具调用 → 测试 | 待录制 |
| 报名立项 | 已提交项目名、赛道与目标，审核已通过 | 通过 |

---

## 6. 报名步骤（用户操作）

1. 打开 https://oshwhub.com/activities/ai-hardware-tool-ecosystem ，登录嘉立创账号。
2. 找到「报名立项」，填写：
   - 项目名称：`BoardLens Agent（板鉴智能体）`
   - 赛道：**AI Agent 赛道**
   - 项目简介：复制本文第 3 节
   - 目标/计划：复制第 4.4 节，按页面字数删减
   - 模型：Qwen `qwen-plus` 或 DeepSeek `deepseek-flash`（如果页面要求填写，以实际提交为准）
3. 提交后截图保存报名成功页（后续提交作品可能要用）。
4. GitHub 仓库已创建并推送：<https://github.com/wangshengqingfen/boardlens-agent>（Public）。
5. 本地 `main` 已跟踪 `origin/main`；当前 remote 使用 SSH：

```powershell
git remote -v
# origin  git@github.com:wangshengqingfen/boardlens-agent.git
```

6. 本机通过 `core.sshCommand` 指定专用密钥，不依赖全局 SSH 配置：

```powershell
git config core.sshCommand
```

换机器时，重新生成密钥、把公钥加到 GitHub，再设置 `core.sshCommand` 指向新私钥即可。不要提交私钥。

7. 推送成功后，打开仓库确认：是 Public；README 能正常显示；`tests/fixtures/example` 和代码都在。
8. README 的 `git clone` 已填真实地址：`https://github.com/wangshengqingfen/boardlens-agent`。

9. 录视频（见 `docs/demo.md`），上传后把链接填到提交页。
10. 在截止 **2027-02-12** 前提交作品；之后保持仓库可访问。

---

## 7. 提交前检查清单

- [x] GitHub 仓库是 **Public**
- [x] README 是中文，包含安装、运行命令、5 个案例预期结果、目标验收表
- [ ] `python -m unittest discover -s tests -t .` 在干净 clone 上通过（87 个）
- [ ] `python examples/run_cases.py` 输出 5/5
- [ ] `python -m boardlens ui` 能打开界面并完成一次体检
- [x] 真实 `qwen-plus` 体检已跑通（2026-12-05，3412 tokens），trace 见 `docs/agent.md`
- [x] 真实 `deepseek-flash` 体检已跑通（2026-12-12，5242 tokens，真实 STM32Ruler 工程）
- [x] 真实 `qwen-plus` 改版对比已跑通，trace 已保存
- [ ] 视频里能看到 Agent 调用工具、给出结论，而不只是命令行工具
- [ ] 没有提交 Key、token、个人隐私信息
- [x] 仓库有持续 Commit（不是最后一天一次性上传）
- [ ] 演示视频可访问，标题/简介带 `#嘉立创EDA AI生态热身赛`
- [ ] README 带话题 `#嘉立创EDA AI生态热身赛`
- [x] 报名页项目名、赛道、简介与实际仓库一致（审核已通过）
- [ ] 提交后保存作品提交成功截图

---

## 8. 常见问题

**Q：16 岁高中生能报名吗？**
A：赛事官网当前可见的《参赛须知》没有年龄/中小学生限制；限制主要是本人嘉立创账号、每人一次、一个项目、一个赛道、嘉立创员工禁赛。建议在群里再确认未成年人领奖/现场领奖是否需要监护人材料。阿里云实名如要求监护人，请家长协助，不要借用他人身份。

**Q：没有大模型 API Key 能先做吗？**
A：工具层 `scan/review/diff/mcp` 完全不需要 Key；Agent 的代码路径已用脚本化 FakeModel 和本地 HTTP mock 测试。真实 `qwen-plus` 与 `deepseek-flash` 均已跑通，可直接切到 DeepSeek 或 Qwen。

**Q：50 元够吗？**
A：开发调试 + 录视频通常远低于 50 元；免费额度一般够用。Agent 默认有 1200 max_tokens、6 轮、12 次工具、20 万 token 四道上限。实际以服务商账单为准。

**Q：可以用官方样例吗？**  
A：可以，样例仅作为只读测试 fixture，已在 `NOTICE.md` 标注来源；项目代码、规则和 Agent 是原创实现。

**Q：视频必须露脸吗？**  
A：不需要，录屏 + 中文旁白即可；重点是讲清问题、Agent 如何调工具、结果如何验证。

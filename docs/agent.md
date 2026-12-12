# BoardLens Agent：模型接入、成本与验证

本文档说明如何跑通 Agent、切换模型服务商，以及把成本控制在 50 元以内。默认使用阿里云百炼的 Qwen，也支持 DeepSeek、OpenAI、本地 Ollama 和任意 OpenAI 兼容端点。

---

## 1. 为什么默认用 Qwen

- 阿里云百炼提供 OpenAI 兼容接口，`qwen-plus` 支持 function calling，正好匹配 BoardLens 的工具调用循环。
- 新用户有免费额度，个人开发 + 录视频的量通常用不完；50 元作为超额保险。
- 不需要自建模型、不需要 GPU，一台普通 Windows 笔记本即可。

BoardLens 只依赖标准库 `urllib` 调 HTTP，不装 SDK，也不把 Key 写进代码。模型层是通用的：任何支持 `/chat/completions` 和 tool calling 的服务都能接。换服务商只改环境变量或 `--provider`，不改代码。

---

## 2. 开通 Qwen（默认服务商，可选）

1. 打开 [阿里云百炼](https://bailian.console.aliyun.com/)，用阿里云账号登录。
2. 按控制台提示完成**实名认证**。16 岁可以尝试；如果支付宝环节要求监护人，请让家长协助，**不要借用他人身份或账号**。
3. 开通「模型服务」，确认 `qwen-plus` 可用；如果页面提示需要开通，按提示操作。
4. 在「API-KEY」页面（<https://bailian.console.aliyun.com/cn-beijing/model/settings/api-key>）点「创建 API Key」，归属账号选**阿里云账号（主账号）**、业务空间选**默认业务空间**、权限选**全部**。创建成功后完整 Key **只显示一次**，立即复制保存；关闭弹窗后列表只显示脱敏值，没保存就只能重置或新建。也可以从控制台顶部「管理」→「API Key」进入。
5. 打开百炼控制台的「费用与成本」→「免费额度」（必须在北京地域），确认 `qwen-plus` 的剩余额度、到期时间，并打开右侧的「免费额度用完即停」开关。直达链接：<https://bailian.console.aliyun.com/cn-beijing/costing-balance/free-quota>。开关在 `qwen-plus` 这一行的最右侧「操作」列；表格太宽时向右滚动，或用页面顶部搜索框输入 `qwen-plus` 定位。也可以点页面右上角「批量设置」→「批量开启」，勾选 `qwen-plus` 后确认。不要开启无关的付费服务。

> 「免费额度」是首次开通百炼自动发放的新人额度；「资源包」是另外购买的抵扣包，两者不是一回事。阿里云的「费用与成本」总入口（<https://billing-cost.console.aliyun.com/home>）看的是余额和账单，免费额度余量要到上面的百炼「免费额度」页看。

找不到免费额度时，按顺序检查：

- 控制台左上角地域是否为**华北2（北京）**；其他地域不发放免费额度。
- 是否已完成实名认证；未实名不发放。
- 是否刚开通；额度可能延迟最多 2 小时显示。
- 是否进错页面：不是「资源包」，而是「费用与成本 → 免费额度」。

> 免费额度、模型价格、实名规则以百炼控制台当时显示为准。本文不写死价格，避免过期。

---

## 3. 配置环境变量

### 3.1 选择服务商

| `--provider` | 默认地址 | 默认模型 | Key 环境变量 |
| --- | --- | --- | --- |
| `qwen` | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` | `DASHSCOPE_API_KEY` |
| `deepseek` | `https://api.deepseek.com/v1` | `deepseek-flash` | `DEEPSEEK_API_KEY` |
| `openai` | `https://api.openai.com/v1` | `gpt-4o-mini` | `OPENAI_API_KEY` |
| `ollama` | `http://127.0.0.1:11434/v1` | `qwen2.5:7b` | 不需要 |
| `custom` | `BOARDLENS_BASE_URL` | `BOARDLENS_MODEL` | `BOARDLENS_API_KEY` |

也可以不设 `BOARDLENS_PROVIDER`，只设服务商专属 Key，客户端会自动识别。`BOARDLENS_API_KEY` 可以统一覆盖任意服务商的 Key；`BOARDLENS_MODEL`、`BOARDLENS_BASE_URL` 可覆盖默认值。旧版 `DASHSCOPE_API_KEY` 配置继续有效。

### 3.2 Qwen（默认）

PowerShell（当前窗口有效）：

```powershell
$env:BOARDLENS_PROVIDER = "qwen"
$env:DASHSCOPE_API_KEY = "sk-你的Key"
$env:BOARDLENS_MODEL = "qwen-plus"
```

可选：

```powershell
$env:DASHSCOPE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
$env:BOARDLENS_TIMEOUT = "60"
$env:BOARDLENS_MAX_TOKENS = "1200"
```

### 3.3 DeepSeek

先到 <https://platform.deepseek.com/> 注册并完成实名认证，在「充值」里保证账户有余额；再到 <https://platform.deepseek.com/api_keys> 创建 API Key（只显示一次）。余额不足时接口会返回 402。

```powershell
$env:BOARDLENS_PROVIDER = "deepseek"
$env:DEEPSEEK_API_KEY = "sk-你的Key"
# $env:BOARDLENS_MODEL = "deepseek-flash"   # 默认值
```

### 3.4 任意 OpenAI 兼容端点

```powershell
$env:BOARDLENS_PROVIDER = "custom"
$env:BOARDLENS_BASE_URL = "https://your-endpoint/v1"
$env:BOARDLENS_API_KEY = "sk-你的Key"
$env:BOARDLENS_MODEL = "your-model"
```

### 3.5 本地 Ollama

```powershell
$env:BOARDLENS_PROVIDER = "ollama"
# 默认 http://127.0.0.1:11434/v1，模型 qwen2.5:7b
```

检查是否设置成功（不要显示完整 Key）：

```powershell
python -c "import os; print('SET' if os.environ.get('BOARDLENS_API_KEY') or os.environ.get('DASHSCOPE_API_KEY') or os.environ.get('DEEPSEEK_API_KEY') or os.environ.get('OPENAI_API_KEY') or os.environ.get('BOARDLENS_PROVIDER') == 'ollama' else 'NOT_SET')"
```

**不要把 Key 写进** `.env`、README、测试文件、截图或视频。仓库的 `.gitignore` 已忽略 `out/` 和日志；提交前再搜一遍 `sk-`。

---

## 4. 运行

### 4.1 默认体检

```powershell
cd <仓库目录>
python -m boardlens agent "帮我体检这个工程，按严重程度告诉我先修什么。" --project tests/fixtures/example --trace out/agent-trace.jsonl
```

### 4.2 改版影响

```powershell
python examples/make_demo_variant.py
python -m boardlens agent "对比原工程和 out/demo-v2，哪些改动会影响制造？" --project tests/fixtures/example --trace out/diff-trace.jsonl
```

> `--project` 是工具默认工程；问题里也可以直接写路径。`boardlens_diff` 仍需要模型在参数里给 `old_project` / `new_project` 两个路径；如果模型没给全，工具会返回错误，Agent 会继续解释而不是崩溃。

### 4.3 限制预算

```powershell
python -m boardlens agent "只做快速体检，不要展开。" `
  --project tests/fixtures/example `
  --max-steps 3 `
  --max-tool-calls 4 `
  --max-total-tokens 30000 `
  --trace out/agent-trace.jsonl
```

### 4.4 看 trace

`out/agent-trace.jsonl` 每行一个 JSON 对象，类型包括：

- `assistant`：模型返回的消息、usage、model；
- `tool`：工具名、参数、返回结果；
- `final`：达到上限后“只总结”的那次调用。

快速查看工具调用：

```powershell
Get-Content out/agent-trace.jsonl | ForEach-Object { $_ | ConvertFrom-Json } | Where-Object type -eq "tool" | Select-Object name
```

trace 不包含 API Key；但可能包含工程路径、位号、网络名，分享前自行检查。

### 4.5 在 Web 界面里用

```powershell
python start.py
# 或
python -m boardlens ui --project tests/fixtures/example
```

浏览器打开 `http://127.0.0.1:8765/`：

1. 「工程路径」填 `.eprj3` 文件夹或索引文件，点「开始体检」；
2. 「问题清单」「BOM」看确定性结果；
3. 「改版影响」填旧版/新版路径，点「开始对比」；
4. 「Agent」选服务商，Key 可现场填（不会回显、不落盘），问题里写清工程和要调用的工具；
5. 「报告导出」生成 HTML/Markdown/JSON 并下载。

界面只监听本机；Key 只保存在当前请求的内存里，不写进工程或日志。没有 Key 时，体检、报告、改版仍可离线使用。

### 4.6 五个专家工作流（子智能体）

界面左侧「工作流」页提供 5 个预置角色。每个工作流 = 独立 system prompt + 工具白名单 + 默认问题；服务端会拒绝白名单外的工具调用。

| 工作流 | 子智能体 | 可用工具 | 默认任务 |
| --- | --- | --- | --- |
| 工程体检 | 体检子智能体 | scan / review / rules | 看全貌，按错误→警告→提示给修复清单 |
| 改版评审 | 改版评审子智能体 | diff / scan / rules | 对比旧版/新版，说明变更和影响维度；需要两个路径 |
| BOM 与制造 | BOM 审核子智能体 | scan / review / rules | BOM001-005、贴片面、归并是否正常 |
| 网络与连接 | 网络审核子智能体 | scan / review / rules | NET001-004、未连接焊盘、单焊盘网络 |
| 规则问答 | 规则解释子智能体 | rules / scan | 解释规则编号、边界和误报 |

选工作流后，Agent 页自动切换角色和默认问题；改版评审会展开旧版/新版输入框。它们是“同一套工具 + 不同角色提示词”，不是多个模型互相聊天，成本仍然只有一次 Agent 循环。

---

## 5. 成本控制

| 控制项 | 默认 | CLI 参数 | 说明 |
| --- | --- | --- | --- |
| 单次回复长度 | 1200 tokens | `--max-tokens` | 防止长篇输出 |
| Agent 轮数 | 6 | `--max-steps` | 每轮可能包含一次模型调用 |
| 工具调用次数 | 12 | `--max-tool-calls` | 防止反复扫同一个工程 |
| 总 token 预算 | 200000 | `--max-total-tokens` | 达到后只做一次总结 |
| 工具结果截断 | 80 条/类 | 代码内 | review 不会把整工程塞进上下文 |

一次典型演示的 token 量大致是：

- system prompt + 问题：约 1k；
- scan/review 工具结果：约 1–3k；
- 模型解释：约 0.5–1k；
- 总轮数 2–3 轮。

按 `qwen-plus` 的公开价格，单次演示通常远低于 1 元；免费额度内基本为 0。50 元预算足够覆盖开发、调试和多次录屏。**实际以百炼账单为准**。

如果发现费用异常：

1. 先看 trace 的 `usage.total_tokens`；
2. 降低 `--max-total-tokens` 和 `--max-steps`；
3. 用 `qwen-turbo` 做流程调试，最终演示再换 `qwen-plus`；
4. 在百炼控制台设置预算提醒/限额（如果可用）。

---

## 6. 验证记录

提交前请把真实调用结果补到下表；没有真实 Key 时不要写“已通过”。

| 项目 | 命令/方式 | 状态 |
| --- | --- | --- |
| 多服务商配置 | `python -m unittest tests.test_llm -v`（Qwen/DeepSeek/OpenAI/Ollama/custom） | 通过 |
| OpenAI HTTP 请求体、鉴权、工具调用解析 | `python -m unittest tests.test_http_client -v`（本地 mock） | 通过 |
| Agent 循环、非法参数、预算、trace | `python -m unittest tests.test_agent -v` | 通过 |
| 真实 `qwen-plus` 体检 | `python -m boardlens agent "..." --project tests/fixtures/example --trace out/agent-trace.jsonl` | 通过（2026-12-05，qwen-plus，3412 tokens，1 次工具调用，stop final） |
| 真实 `qwen-plus` 改版 | 对比 `tests/fixtures/example` 与 `out/demo-v2` | 通过（2026-12-05，qwen-plus，2870 tokens，1 次工具调用，stop final）；复现命令已修正为 `python -m boardlens diff` |
| 真实 `deepseek-flash` 体检（真实工程） | Studio Agent 页，工程 `work/real-projects/STM32Ruler/STM32Ruler_Demo.eprj3-master` | 通过（2026-12-12，deepseek-flash，5242 tokens，1 次工具调用，stop final；0 错误/1 警告/1 提示） |

真实调用通过后，把下面信息填上（不要写 Key）：

```text
日期：2026-12-05
模型：qwen-plus
命令：python -m boardlens agent "只根据工具结果体检这个工程；规则含义以 rule_legend 为准；复现命令用 python -m boardlens scan" --project tests\fixtures\example --trace out/agent-trace.jsonl
结果：通过。结论“未发现阻断性问题”；正确说明 0 问题只代表静态规则检查、不等于 DRC/DFM/可生产；未编造规则编号；复现命令为 `python -m boardlens scan`。
usage：prompt_tokens=3096 completion_tokens=316 total_tokens=3412（两次请求合计）
trace：out/agent-trace.jsonl（第 1 次 1186+25，第 2 次 1910+291）
备注：只调用 boardlens_scan 1 次；确定性检查 0 错误/0 警告/0 提示；trace 不含 Key。
```

### 6.1 真实改版对比

```text
日期：2026-12-05
模型：qwen-plus
命令：python -m boardlens agent "对比旧版 tests\fixtures\example 和新版 out\demo-v2，调用 boardlens_diff，说明 R1 改值的影响" --project tests\fixtures\example --trace out/agent-diff-trace.jsonl
结果：通过。仅 1 处电气变化：R1 从空值 `-` 改为 `10k`，类型 value_changed，影响 electrical；无封装/网络/位号/BOM 变化；未命中内置规则；模型建议确认 10k 是否符合设计意图。
usage：total_tokens=2870
trace：out/agent-diff-trace.jsonl
备注：首次输出把复现命令写成 `--old-project/--new-project`（CLI 不存在这两个参数）；已修 SYSTEM_PROMPT，并在 boardlens_diff 返回值中加 `reproduction` 字段，测试断言 CLI 为 `python -m boardlens diff "<old>" "<new>"`。
```

### 6.2 真实 DeepSeek 体检（真实工程）

```text
日期：2026-12-12
模型：deepseek-flash
方式：Studio → Agent → 工程体检工作流
工程：work/real-projects/STM32Ruler/STM32Ruler_Demo.eprj3-master
结果：通过。1 图页 / 1 PCB / 32 器件 / 49 网络 / BOM 19 行；0 错误 / 1 警告 / 1 提示。
结论：未发现阻断性问题；唯一警告是 U2（TLV75533PDBVR）焊盘 4 无网络，模型明确标注“需人工对照手册确认”，没有直接断言 NC。
BOM：正确解释 19 行对应 32 个位号是 device+footprint+value 归并，不是重复或异常；Value 为空显示 `-` 不代表型号差异。
边界：明确说明只做静态规则检查，未执行 DRC/DFM，不构成生产放行。
复现：`python -m boardlens scan --project work\real-projects\STM32Ruler\STM32Ruler_Demo.eprj3-master`
usage：5242 tokens，1 次工具调用，stop final。
备注：这是 DeepSeek 兼容层的首次真实通过；此前 401 是 Key 本身无效，不是代码问题。
```

---

## 7. 常见错误

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| `未设置 ... 的 API Key` | 环境变量没设或新开了终端 | 重新执行第 3 节；确认 `BOARDLENS_PROVIDER` 与 Key 匹配 |
| `模型接口返回 HTTP 401` | Key 错误/过期/没开通百炼 | 到百炼控制台重新创建 Key |
| `阿里云账号欠费或未结清` | 账号有未付账单/余额不足（`code=Arrearage`） | 到 https://billing-cost.console.aliyun.com/home 结清；免费额度不等于不会欠费 |
| `模型接口返回 HTTP 429` | 免费额度用完或并发限制 | 看控制台额度；降低频率；必要时充值 |
| `模型接口超时` | 网络不稳 | 重试；调大 `BOARDLENS_TIMEOUT`；换网络 |
| `模型返回没有 choices` | 接口返回格式异常/模型不支持 | 换支持 function calling 的模型；检查 `BOARDLENS_BASE_URL` 是否指向 `/v1` |
| Agent 反复调同一个工具 | 问题太模糊 | 在问题里给出工程路径和关注点；降低 `--max-steps` |
| 中文乱码 | Windows 终端编码 | `chcp 65001`；或输出重定向到文件 |
| 真实调用失败但测试通过 | 测试用的是 mock，不访问网络 | 这是正常的；按上表补真实验证 |

---

## 8. 安全与合规

- Key 只放环境变量；不提交、不截图、不写进 trace。
- 工具层只读工程，不修改 `.eprj3`；模型没有写文件工具。
- 不上传整工程到模型：只发工具返回的统计、问题、BOM 摘要；`review` 超过 80 条会截断。
- 录视频前关闭无关窗口，遮住 Key、邮箱、真实姓名（如果不想公开）。
- 未成年人参赛/领奖如需监护人材料，以赛事官方和监护人意见为准。

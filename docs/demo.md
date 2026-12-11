# BoardLens Agent 演示视频脚本

目标时长：**3 分 30 秒到 4 分钟**。不用露脸，录屏 + 中文旁白即可。重点是让评委看懂：**问题是什么、Agent 怎么调工具、结果如何验证**。

> 如果准备后期配音，用 [voiceover.md](voiceover.md)：先录无声画面，再录配音，最后用 ffmpeg 合成。
>
> **最快方式**：在仓库根目录运行 `python demo.py --record --wait`。它会自动跑完 scan/review/diff/agent 并录屏，每步按 Enter 继续。下面的手动命令用于讲解、排查或需要单独控制某一步时。

---

## 0. 录制前准备

在仓库根目录打开 PowerShell：

```powershell
chcp 65001
cd <仓库目录>
$py = "python"
$env:DASHSCOPE_API_KEY = "sk-..."   # 录制时不要拍到这一行
$env:BOARDLENS_MODEL = "qwen-plus"
```

建议：

- 终端字体调到 18–20 号，窗口最大化。
- 关闭微信、QQ、浏览器里与项目无关的标签页。
- 不要录到 API Key、GitHub token、密码、个人邮箱。
- 如果 Key 是用 `setx` 设置的，**已经打开的终端不会自动生效**：重开 PowerShell，或在这个窗口里临时设置一次，然后 `Clear-Host` 再录。
- 默认麦克风选「麦克风 (Realtek(R) Audio)」，不要选 VoiceMeeter / UU 远程虚拟音频设备，否则录出来可能没声音。
- 先完整走一遍命令，确认 Agent 能返回结果、`out/` 下能生成报告。
- 如果 API Key 在录屏里不小心出现，立即作废并重新生成。

可选：先清空演示产物。

```powershell
Remove-Item -Recurse -Force out -ErrorAction SilentlyContinue
```

---

## 1. 分镜表

### 0:00–0:20 开场：为什么做这个

**画面**：BoardLens 仓库根目录，或一张“原理图/PCB 并排”的示意图。

**旁白**：

> 大家好，我是 BoardLens Agent（板鉴智能体）的作者。硬件改版评审通常靠人眼对照原理图和 PCB：换了封装、改了电阻值、网络改名，很容易漏。嘉立创EDA 的 `.eprj3` 工程本身是结构化的，但它是给软件读的。BoardLens 先把工程变成可检查、可对比的数据，再让 Qwen 通过工具调用来解释结果。

### 0:20–0:45 展示工程结构

**画面**：资源管理器打开 `tests\fixtures\example`，展开 `sch`、`pcb`。

**旁白**：

> 这是一个真实的 `.eprj3` 文件夹工程：`sch` 下是图页，`pcb` 下是 PCB，每行记录是 `outer||inner|` 的 JSON。BoardLens 不依赖 EDA 客户端，直接解析这些记录。

**操作**：

```powershell
Get-ChildItem tests\fixtures\example
```

### 0:45–1:20 工具层：先体检

**画面**：终端。

**命令**：

```powershell
& $py -m boardlens scan tests\fixtures\example
```

**旁白**：

> 先看确定性工具层。它解析出 3 个图页、1 块 PCB、12 个元件、2 个网络、3 行 BOM，当前 0 错误 0 警告。关键不是这些数字，而是它把位号、器件、封装、焊盘网络合并成了同一份模型。

### 1:20–1:50 工具层：报告与改版

**命令**：

```powershell
& $py -m boardlens review tests\fixtures\example --format html --out out\report.html
& $py examples\make_demo_variant.py
& $py -m boardlens diff tests\fixtures\example out\demo-v2
```

**画面**：浏览器打开 `out\report.html`，再切回终端看 diff 表格。

**旁白**：

> `review` 生成可以直接发给同事的 HTML 报告；`diff` 按位号、封装、贴片面和每个焊盘的网络比较。这里把 R1 的值改成 10k，报告“R1 值变更，影响是电气”。

### 1:50–3:00 Agent：让 Qwen 自己选工具（重点）

**命令**：

```powershell
& $py -m boardlens agent "对比 tests/fixtures/example 和 out/demo-v2，哪些改动会影响制造？先修什么？" --project tests/fixtures/example --trace out\agent-trace.jsonl
```

**画面**：终端先出现工具调用过程，再出现中文结论；随后打开 trace。

**旁白**：

> 现在把同样的问题交给 Agent。Qwen 不会直接猜，它通过 function calling 选择 `boardlens_diff` 和 `boardlens_rules`，拿到真实的变更列表和规则含义，再按“错误 > 警告 > 提示”排序。这里它应该指出 R1 的值变化，并说明这属于电气影响，建议重新检查网络、电源和去耦。
>
> 整个循环有硬上限：最多 6 轮、12 次工具调用、20 万 token；达到上限后只做一次总结，不会无限烧钱。每次工具调用都写进 JSONL trace，评审可以回放。

**展示 trace**：

```powershell
Get-Content out\agent-trace.jsonl | Select-Object -First 5
```

**旁白**：

> trace 里有模型消息、工具名、参数和结果；没有 API Key。

### 3:00–3:25 测试收尾

**画面**：终端。

**命令**：

```powershell
& $py -m unittest discover -s tests -t . -v
```

**旁白**：

> 项目有 63 个测试和 5 个可运行案例。Agent 和 HTTP 协议用脚本化模型和本地 mock 覆盖，所以没有 Key 也能在 CI 里跑；真实 `qwen-plus` 的验证记录在 docs/agent.md。

### 3:25–3:45 收尾

**画面**：仓库首页 / README 的验收表。

**旁白**：

> BoardLens Agent 的定位是“工具查事实，模型做解释”。代码、规则说明、成本控制和验收表都在 GitHub 仓库里，README 和视频都带话题 #嘉立创EDA AI生态热身赛。如果这个项目对你有帮助，欢迎在赛事页面投票，谢谢。

---

## 2. 一句话备用开场（如果紧张）

> 改版评审最怕“看起来没改，其实改了”。BoardLens 先解析嘉立创EDA 的 `.eprj3` 工程，再让 Qwen 调用确定性检查工具，把漏改的封装、值和网络在出板前讲清楚。

---

## 3. 录制检查

- [ ] 视频开头或标题包含话题 `#嘉立创EDA AI生态热身赛`
- [ ] 画面能看清项目名 **BoardLens Agent（板鉴智能体）**
- [ ] 至少完整展示一次 `scan`、一次 `diff`、一次 `agent`
- [ ] Agent 段能看出“模型调用了工具”，不是纯聊天
- [ ] 说明“工具层零第三方依赖 / 离线可用 / 模型只读”
- [ ] 说明成本上限（6 轮、12 次工具、20 万 token）
- [ ] 结尾给出 GitHub 仓库地址（或屏幕上的仓库首页）
- [ ] 视频长度 3–5 分钟，不要超过 10 分钟
- [ ] 上传到 B 站/YouTube 等平台，设为公开或可访问

---

## 4. 如果某条命令失败

| 现象 | 处理 |
| --- | --- |
| `python` 打开应用商店 | 改用 `& $py`，或 `py -3` |
| `未设置 DASHSCOPE_API_KEY` | 重新执行第 0 节，确认是同一个 PowerShell 窗口 |
| `HTTP 401` | Key 错误/过期；到百炼控制台重新创建 |
| `HTTP 429` | 免费额度用完/并发限制；看控制台，必要时充值 |
| Agent 反复调同一个工具 | 问题里写清两个工程路径；降低 `--max-steps` |
| 中文乱码 | 先 `chcp 65001`；或把输出重定向到文件再打开 |
| `start` 打不开 | 手动在资源管理器里双击 `out\report.html` |
| `out\demo-v2` 已存在 | 脚本会自动删除重建，或手动删掉 |
| 录到了 Key | 停止录制，作废 Key，重新生成后再录 |

# BoardLens Agent 演示视频脚本（BoardLens Studio 版）

目标时长：**3 分 30 秒到 4 分钟**。不露脸，录浏览器 + 中文旁白即可。

重点不是“命令很多”，而是让评委看懂：

1. `.eprj3` 工程被解析成了什么；
2. 改版影响是怎么算出来的；
3. Agent 如何通过工具拿事实，而不是猜；
4. 这些结果怎么复现、怎么验证。

> 后期配音流程见 [voiceover.md](voiceover.md)。本文按“先录无声画面、再配音”的顺序写。

---

## 0. 录制前准备

### 0.1 启动 Studio

在仓库根目录打开 PowerShell：

```powershell
chcp 65001
cd <仓库目录>
python start.py
```

或双击 `run.cmd`。浏览器会自动打开：

```text
http://127.0.0.1:8765/
```

如果 8765 被占用：

```powershell
python start.py --ui --project tests/fixtures/example
python -m boardlens ui --port 0
```

### 0.2 准备模型 Key（Agent 段需要）

录屏时不要把 Key 拍进画面。推荐先在当前窗口设置，再清屏：

```powershell
$env:BOARDLENS_PROVIDER = "deepseek"
$env:DEEPSEEK_API_KEY = "sk-..."
Clear-Host
```

也可以不设置，直接在 Studio 的 Agent 页临时填入 Key；页面不会回显，也不会写进工程。

### 0.3 准备演示工程

用仓库自带官方样例：

```text
tests\fixtures\example
```

改版对比需要第二版。先生成：

```powershell
python examples\make_demo_variant.py
```

输出：

```text
out\demo-v2
```

它只改 R1 的 `Value`：空值 → `10k`，用于演示“一处电气变化”。

### 0.4 屏幕与隐私

- 分辨率 1920×1080，浏览器缩放 100%。
- 关闭微信、QQ、无关标签页；不要出现 Key、token、邮箱、真实姓名。
- 先完整走一遍，确认 Studio 能体检、能 diff、Agent 能返回。
- 如果不小心录到 Key，立即作废并重新生成。

---

## 1. 分镜表

### 0:00–0:20 开场：为什么做这个

**画面**：BoardLens Studio 首页，鼠标停在标题和工程路径上。

**旁白**：

> 大家好，我是 BoardLens Agent（板鉴智能体）的作者。硬件改版评审最怕“看起来没改，其实改了”：换了封装、改了电阻值、网络改名，人眼很难在原理图和 PCB 之间逐项对照。BoardLens 先把嘉立创EDA 的 `.eprj3` 工程变成可检查、可对比的数据，再让模型通过工具调用来解释结果。

### 0:20–0:45 打开工程，先看全貌

**操作**：

1. 左侧工程路径保持 `tests\fixtures\example`
2. 点「开始体检」
3. 等状态变成「体检完成」

**画面**：概览统计卡 + 结论 + 图页/PCB 列表。

**旁白**：

> 这是一个真实的 `.eprj3` 文件夹工程。BoardLens 不依赖 EDA 客户端，直接解析 `sch` 和 `pcb` 里的记录。这里解析出 3 个图页、1 块 PCB、12 个元件、2 条网络、3 行 BOM，当前没有规则问题。
>
> 注意，0 问题只代表静态规则通过，不等于 DRC、DFM 或可生产签核；这个边界在工具返回里会明确写出来。

### 0:45–1:20 问题清单与 BOM

**操作**：

1. 点左侧「问题清单」
2. 指一下筛选按钮「全部 / 错误 / 警告 / 提示」
3. 点「BOM」

**画面**：问题表头（级别/规则/对象/说明/建议），BOM 表（位号/数量/器件/封装/值/面）。

**旁白**：

> 规则按错误、警告、提示分级，编号稳定：BOM001 到 BOM005 管物料和位号，NET001 到 NET004 管网络，PRJ001 到 PRJ006 管工程结构。每条问题都带对象和建议，能直接定位到 R1、C2 这样的位号。
>
> BOM 不是简单罗列，而是按器件、封装和值归并；同一个器件多个位号会合成一行，数量自动累加。

### 1:20–2:00 改版影响：不是文本 diff

**操作**：

1. 点左侧「改版影响」
2. 旧版填 `tests\fixtures\example`
3. 新版填 `out\demo-v2`
4. 点「开始对比」

**画面**：影响统计（总变更/电气/制造/装配/文档）+ 变更表 + 下方 Markdown。

**旁白**：

> 现在把 R1 的值从空改成 10k，模拟一次改版。BoardLens 不是比文本，而是按位号、封装、贴片面和每个焊盘的网络来比。
>
> 结果只有一处变化：R1，值变更，旧值为空，新值 10k，影响分类是电气。没有封装、网络、位号或 BOM 归并变化。所以结论是“需要确认 10k 是否符合设计意图”，而不是直接说风险可控。

### 2:00–3:10 Agent：让模型先调工具，再说话（重点）

**操作**：

1. 点左侧「Agent」
2. 工作流选「改版评审」（子智能体自动切换，旧版/新版输入框展开）
3. 旧版填 `tests\fixtures\example`，新版填 `out\demo-v2`
4. 服务商选 `DeepSeek`（或 Qwen），模型名保持默认，Key 已配置可留空
5. 问题保留默认，或填：
   `对比旧版 tests\fixtures\example 和新版 out\demo-v2，调用 boardlens_diff，说明 R1 改值的影响`
6. 点「运行 Agent」

**画面**：等待时状态点变「Agent 运行中」；返回后展示中文结论、token 数、工具调用 trace。

**旁白**：

> 这里不是把整个工程塞给模型。BoardLens 先把工程解析成稳定模型，再把 scan、review、diff、rules 四个能力包装成工具。模型只负责选择工具和组织语言，所有数字、规则和 diff 都由代码计算。
>
> 这次选的是「改版评审」工作流，也就是改版评审子智能体：它只拿到 diff、scan、rules 三个工具，角色提示词也专门要求只描述变更事实和影响维度。服务端会拒绝白名单外的工具调用。
>
> 可以看到它调用了 `boardlens_diff`，拿到 R1 的改值影响，再给出复现命令。Agent 有 6 轮、12 次工具调用、20 万 token 的硬上限；每次工具调用都写进 trace，评审可以回放。模型没有写文件工具，不能改工程。

**如果 Agent 报错**：

- 未配置 Key：在页面填，或先设环境变量。
- 欠费/额度：按提示去阿里云或 DeepSeek 控制台处理。
- 网络错误：检查代理；离线时 scan/review/diff 仍然可用。

### 3:10–3:35 报告与测试

**操作**：

1. 点「报告导出」
2. 选 HTML，点「生成报告」
3. 指一下 iframe 里的报告
4. 切回终端，跑测试

```powershell
python -m unittest discover -s tests -t . -v
```

**旁白**：

> 报告可以导出 HTML、Markdown 或 JSON，直接发给同事或放进 CI。项目现在有 79 个自动化测试和 5 个可运行案例，覆盖解析、15 条规则、diff、MCP、HTTP 客户端、Agent 循环和 Web UI；没有 Key 也能在 CI 里跑。

### 3:35–3:55 收尾

**画面**：GitHub 仓库首页，或 README 的目标验收表。

**旁白**：

> 代码、测试、中文 README、规则文档都在 GitHub，仓库持续提交。BoardLens Agent 参加嘉立创EDA AI生态热身赛 AI Agent 赛道，话题 #嘉立创EDA AI生态热身赛。感谢观看。

---

## 2. 一句话备用开场

> 改版评审最怕“看起来没改，其实改了”。BoardLens 先解析嘉立创EDA 的 `.eprj3` 工程，再让模型调用确定性检查工具，把漏改的封装、值和网络在出板前讲清楚。

---

## 3. 录制检查

- [ ] 标题/简介带 `#嘉立创EDA AI生态热身赛`
- [ ] 画面能看清 **BoardLens Agent（板鉴智能体）** 和 **BoardLens Studio**
- [ ] 至少展示一次体检、一次 diff、一次 Agent
- [ ] Agent 段能看出“模型调用了工具”，不是纯聊天
- [ ] 说明“工具层零第三方依赖 / 离线可用 / 模型只读”
- [ ] 说明成本上限（6 轮、12 次工具、20 万 token）
- [ ] 结尾给出 GitHub 地址
- [ ] 时长 3:30–4:00
- [ ] 画面里没有 Key、密码、邮箱
- [ ] 上传到 B 站/YouTube，设为公开或可访问

---

## 4. 备用：纯 CLI 演示

如果浏览器录屏不方便，仍可用命令行：

```powershell
python demo.py --record --wait
```

它会依次跑 scan、review、diff、agent，并录 `out/screen-raw.mp4`。但**比赛提交优先用 Studio 版**，因为界面能更直观地展示“问题 → 改版 → Agent → 报告”的完整链路。

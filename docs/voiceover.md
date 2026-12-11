# 后期配音版录制与合成（BoardLens Studio）

本文用于“先录无声画面，再后期配音”。适合不想在录屏时同步说话，或麦克风环境不理想。

目标成片：**3 分 30 秒到 4 分钟，1920×1080，MP4**。

> 顺序：准备 Studio → 录无声画面 `screen-raw.mp4` → 裁成 `video-silent.mp4` → 对着它配音 → 合成 → 上传。不要先配音再裁画面，否则音画会错位。

---

## 1. 准备

```powershell
cd D:\DeepSeek\boardlens
chcp 65001
python -m boardlens --version
python examples\make_demo_variant.py
```

确认：

- `boardlens 0.6.0`
- `out\demo-v2` 已生成（R1 值改为 `10k`）
- `out\report.html` 可选，Studio 里也能生成

启动 Studio：

```powershell
python start.py
```

浏览器打开 `http://127.0.0.1:8765/`。提前把浏览器窗口放到 1920×1080，缩放 100%。

如果 Agent 段要用真实模型，先在**另一个** PowerShell 窗口设置，确认后清屏：

```powershell
$env:BOARDLENS_PROVIDER = "deepseek"
$env:DEEPSEEK_API_KEY = "sk-你的Key"
Clear-Host
```

不要在录屏窗口里显示这行；也不要把 Key 填进会录到的输入框后停留。

---

## 2. 录无声画面

### 2.1 开始录屏

用 ffmpeg 录整个桌面，不带音频：

```powershell
& C:\ffmpeg\bin\ffmpeg.exe -y -loglevel warning -f gdigrab -framerate 30 -i desktop -c:v libx264 -preset veryfast -crf 20 -pix_fmt yuv420p -an out\screen-raw.mp4
```

开始后 Alt+Tab 到浏览器；结束回到 ffmpeg 窗口按 `q`。

也可以直接用 OBS：来源选「显示器采集」，分辨率为 1920×1080，30fps，不录麦克风。

### 2.2 按分镜操作

| 时间 | 画面操作 | 旁白要点 |
| --- | --- | --- |
| 0:00–0:20 | Studio 首页，鼠标停在标题和工程路径 | 改版评审的痛点；`.eprj3` 人难直接 review |
| 0:20–0:45 | 点「开始体检」，等「体检完成」 | 3 图页 / 1 PCB / 12 元件 / 2 网络 / 3 行 BOM；0 问题≠可生产 |
| 0:45–1:20 | 点「问题清单」，再点「BOM」 | 15 条规则、错误>警告>提示、BOM 归并 |
| 1:20–2:00 | 点「改版影响」，旧版 `tests\fixtures\example`，新版 `out\demo-v2`，点对比 | R1 空值→10k；只有电气影响；需确认设计意图 |
| 2:00–3:10 | 点「Agent」，选 DeepSeek，填问题，点运行 | 模型调 `boardlens_diff`；6 轮/12 工具/20 万 token；trace；只读 |
| 3:10–3:35 | 点「报告导出」生成 HTML；点「运行官方 DRC」；终端跑测试 | HTML/Markdown/JSON；静态 0 / 官方 15；86 测试 + 5 案例 |
| 3:35–3:55 | 切到 GitHub 仓库首页 | 持续提交；话题标签；感谢 |

Agent 问题建议原文：

```text
对比旧版 tests\fixtures\example 和新版 out\demo-v2，调用 boardlens_diff，说明 R1 改值的影响
```

### 2.3 录完检查

```powershell
& C:\ffmpeg\bin\ffplay.exe out\screen-raw.mp4
```

记下每段的大致时间，配音时按画面停顿。

---

## 3. 裁成最终无声版

先粗剪，去掉开头/结尾的多余画面：

```powershell
& C:\ffmpeg\bin\ffmpeg.exe -y -ss 00:00:01.0 -i out\screen-raw.mp4 -to 00:03:55 -c:v libx264 -preset medium -crf 20 -an -movflags +faststart out\video-silent.mp4
```

如果中间某段太长，用支持关键帧的剪辑软件（剪映、DaVinci Resolve）删掉；导出 1920×1080、30fps、无音频。

目标无声版时长：**3:30–4:00**。

---

## 4. 录配音

用 Windows「录音机」：

1. 开始菜单搜索「录音机」。
2. 输入设备选 **麦克风 (Realtek(R) Audio)**。
3. 戴耳机，关风扇/音乐/通知。
4. 播放 `out\video-silent.mp4`，先熟悉一遍。
5. 开始录音，停 1 秒，再播放视频；按画面念台词。
6. 录完停止，复制到 `out\voice.m4a`。

录两遍，选更自然的一遍。

### 配音要点

- 语速比平时慢一点，每句留半拍。
- 像给同学讲项目，不要念新闻联播。
- 数字清楚：`3 个图页、1 块 PCB、12 个元件、2 条网络、3 行 BOM`。
- 说 `R1`、`10k`、`value_changed`、`electrical` 时放慢。
- 不过度承诺：说“静态检查”，不说“保证可生产”。

---

## 5. 台词

> 方括号内容按实际情况替换，不要照读。

### 开场（Studio 首页）

> 大家好，我是[你的名字]，参赛项目是 BoardLens Agent，板鉴智能体，参加 AI Agent 赛道。它解决的问题是：嘉立创EDA 的 .eprj3 工程改版之后，工程师很难快速判断电气、BOM 和制造影响。

### 体检（概览）

> 这是 BoardLens Studio。它直接解析 .eprj3，不靠模型猜。这里 3 个图页、1 块 PCB、12 个元件、2 条网络、3 行 BOM，0 个规则问题。它把位号、器件、封装、焊盘网络合并成了同一份模型。

### 问题与 BOM（问题清单 / BOM）

> 规则按错误、警告、提示分级，编号稳定。每条问题都带对象和建议，能直接定位到 R1、C2。BOM 按器件、封装和值归并，同一个器件多个位号会合成一行，数量自动累加。

### 改版（改版影响）

> 现在把 R1 的值从空改成 10k，模拟一次改版。这里不是文本 diff，而是按位号、封装、贴片面和每个焊盘的网络比较。结果只有一处电气变化：R1，value_changed，旧值为空，新值 10k。需要确认 10k 是否符合设计意图，而不是直接说风险可控。

### Agent（Agent 页）

> 接下来是 Agent。这里不是把整个工程塞给模型。BoardLens 先把工程解析成稳定模型，再把 scan、review、diff、rules 四个能力包装成工具。模型只负责选择工具和组织语言，所有数字、规则和 diff 都由代码计算。
>
> 这次选的是「改版评审」工作流，也就是改版评审子智能体：它只拿到 diff、scan、rules 三个工具，提示词也专门要求只描述变更事实和影响维度。服务端会拒绝白名单外的工具调用，不需要多个模型互相聊天。
>
> 它调用了 boardlens_diff，返回 R1 的改值影响，并给出复现命令。Agent 有 6 轮、12 次工具调用、20 万 token 的硬上限，每次调用都写进 trace，评审可以复现。

### 报告、官方 DRC 与测试（报告导出 / 终端）

> 报告可以导出 HTML、Markdown 或 JSON，直接发给同事或放进 CI。右边还能只读调用嘉立创EDA 的官方 DRC：同一份样例，静态规则 0 条，官方 DRC 15 条。静态规则看工程一致性，官方 DRC 看电气和制造，AI 只解释差异和优先级。项目现在有 86 个自动化测试和 5 个可运行案例；没有 Key 也能在 CI 里跑。

### 收尾（GitHub）

> 代码、测试、中文 README、规则文档都在 GitHub，仓库持续提交。项目参加嘉立创EDA AI生态热身赛 AI Agent 赛道，话题 #嘉立创EDA AI生态热身赛。感谢观看。

---

## 6. 合成

```powershell
& C:\ffmpeg\bin\ffmpeg.exe -y -i out\video-silent.mp4 -i out\voice.m4a -map 0:v:0 -map 1:a:0 -c:v copy -c:a aac -b:a 192k -af "highpass=f=80,loudnorm=I=-16:TP=-1.5:LRA=11" -movflags +faststart -shortest out\final.mp4
```

配音比画面晚开始，用 `-itsoffset`（秒）：

```powershell
& C:\ffmpeg\bin\ffmpeg.exe -y -i out\video-silent.mp4 -itsoffset 0.8 -i out\voice.m4a -map 0:v:0 -map 1:a:0 -c:v copy -c:a aac -b:a 192k -shortest out\final.mp4
```

配音开头有空白，先剪：

```powershell
& C:\ffmpeg\bin\ffmpeg.exe -y -ss 0.5 -i out\voice.m4a -c:a aac -b:a 192k out\voice-trim.m4a
```

检查：

```powershell
& C:\ffmpeg\bin\ffplay.exe out\final.mp4
& C:\ffmpeg\bin\ffprobe.exe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 out\final.mp4
```

目标 210–240 秒。改名 `BoardLens-Agent-demo.mp4` 再上传。

---

## 7. 上传前检查

- [ ] 画面没有 API Key、密码、邮箱
- [ ] Studio 能完整走完体检 → 改版 → Agent → 报告
- [ ] Agent 段显示工具调用与 trace
- [ ] 86 项测试显示 OK
- [ ] 视频里有 GitHub 地址
- [ ] 标题/简介带 `#嘉立创EDA AI生态热身赛`
- [ ] 时长 3:30–4:00
- [ ] 上传后设为公开或可访问

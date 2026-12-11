# 后期配音版录制与合成

本文档用于“先录无声画面，再后期配音”的做法。适合不想在录屏时同步说话、或麦克风环境不理想的情况。

目标成片：**3 分 30 秒到 4 分钟，1920×1080，MP4**。

> 推荐顺序：录 `screen-raw.mp4` → 先裁成 `video-silent.mp4` → 对着 `video-silent.mp4` 配音 → 合成。不要先配音再裁画面，否则音画会错位。

---

## 1. 先确认素材

在仓库根目录执行：

```powershell
cd D:\DeepSeek\boardlens
chcp 65001
python -m boardlens --version
python examples\make_demo_variant.py
python -m boardlens review tests\fixtures\example --format html --out out\report.html
```

确认：

- `boardlens 0.2.0`
- `out\demo-v2` 已生成
- `out\report.html` 已生成

浏览器提前打开：

1. `D:\DeepSeek\boardlens\out\report.html`
2. `https://github.com/wangshengqingfen/boardlens-agent`

终端另开一个窗口，停在 `D:\DeepSeek\boardlens`。

---

## 2. 录无声画面

用 ffmpeg 录整个桌面，不带音频。这样切换终端和浏览器都不会中断。

### 2.1 设置 Key（不要录进画面）

在演示用的 PowerShell 窗口里设置：

```powershell
$env:DASHSCOPE_API_KEY = "sk-你的Key"
$env:BOARDLENS_MODEL = "qwen-plus"
Clear-Host
if ($env:DASHSCOPE_API_KEY) { "Key 已设置" } else { "Key 未设置" }
```

确认显示 `Key 已设置`，然后清屏。

### 2.2 开始录屏

不用再手动开 ffmpeg，直接运行：

```powershell
python demo.py --record --wait
```

它会自动完成：

1. 生成 `out/demo-v2`
2. 依次运行 `scan`、`review`、`diff`、`agent`
3. 自动开始/停止录屏，输出 `out/screen-raw.mp4`

每一步结束后会停住，显示「按 Enter 继续...」。你讲完当前这一段，再按 Enter 进入下一步；不按就一直停着，方便控制语速。

> 没有设置 `DASHSCOPE_API_KEY` 时，Agent 步骤会自动跳过，前 3 步照常录制。
>
> 先不录、只走一遍流程：`python demo.py --wait`。

### 2.3 分镜操作

脚本已经按顺序执行，你只需要在每一步按 Enter，并用鼠标指向对应内容：

1. **scan**：指向 `图页 3 | PCB 1 | 元件 12 | 网络 2` 和 `0 错误`
2. **review**：打开 `out\report.html`，滚动到规则表和 BOM
3. **diff**：指向 `R1` 和 `电气 1`
4. **agent**：等 Qwen 返回，指向 `[model] ... tools 1 | stop final` 和复现命令
5. **收尾**：切到 GitHub 页面，滚动 README 和提交记录

录完先自己看一遍：

```powershell
& C:\ffmpeg\bin\ffplay.exe out\screen-raw.mp4
```

记下每个段落的大致时间，配音时按画面停顿。

---

## 3. 录配音

用 Windows 自带「录音机」（Voice Recorder）。

1. 开始菜单搜索「录音机」。
2. 输入设备选 **麦克风 (Realtek(R) Audio)**。
3. 戴上耳机，关掉风扇/音乐/通知。
4. 先播放 `out\screen-raw.mp4`，熟悉一遍画面。
5. 开始录音，停 1 秒，再播放视频；按画面念下面的台词。
6. 录完停止，文件默认在 `文档\录音`，复制到 `out\voice.m4a`。

不要追求一次完美。录两遍，选更自然的一遍。

### 配音要点

- 语速比平时慢一点，每句之间留半拍。
- 不要念成新闻联播；像给同学讲你做的项目。
- 数字要清楚：`3 个图页、1 块 PCB、12 个元件、2 条网络、3 行 BOM`。
- 说到 `R1`、`10k`、`value_changed`、`electrical` 时稍微放慢。
- 不要过度承诺：说“静态检查”，不说“保证可生产”。

---

## 4. 台词

> 方括号里的内容按你的实际情况替换，不要照读。

### 开场（画面：终端或标题卡）

> 大家好，我是[你的名字]，参赛项目是 BoardLens Agent，板鉴智能体，参加 AI Agent 赛道。它解决的问题是：嘉立创EDA 的 .eprj3 工程改版之后，工程师很难快速判断电气、BOM 和制造影响。

### 体检（画面：scan 输出）

> 先看确定性工具层。BoardLens 直接解析 .eprj3，不靠模型猜。这里 3 个图页、1 块 PCB、12 个元件、2 条网络、3 行 BOM，0 个问题。它把位号、器件、封装、焊盘网络合并成了同一份模型。

### 报告（画面：HTML 报告）

> 这是生成的 HTML 报告，结论、规则、BOM 和问题都在一页，工程师和评审可以直接复核。注意，0 问题只表示静态规则通过，不等于 DRC、DFM 或可生产签核。

### 改版（画面：diff 输出）

> 现在把 R1 的值从空改成 10k，模拟一次改版。diff 只报 1 处电气变化：R1，value_changed，旧值为空，新值 10k。没有封装、网络、位号或 BOM 归并变化。所以影响集中在电气参数，需要确认 10k 是否符合设计意图，而不是直接说风险可控。

### Agent（画面：Agent 输出）

> 接下来是 Agent 部分。这里不是把整个工程塞给模型。BoardLens 先把工程解析成稳定模型，再把 scan、review、diff、rules 四个能力包装成工具。Qwen 只负责选择工具和组织语言，所有数字、规则和 diff 都由代码计算。
>
> 这次我让它对比旧版和新版。可以看到它调用了 boardlens_diff，返回 R1 的改值影响，并给出复现命令。Agent 有 6 轮、12 次工具调用、20 万 token 的硬上限，每次调用都写进 trace，评审可以复现。

### 测试（画面：63 tests / 5 cases）

> 63 项自动化测试，覆盖解析、15 条规则、diff、MCP、HTTP 客户端和 Agent 循环。5 个可运行案例，覆盖干净工程、缺封装、未连接焊盘、单焊盘网络和改值 diff。

### 收尾（画面：GitHub）

> 代码、测试、中文 README、规则文档都在 GitHub，仓库持续提交。项目参加嘉立创EDA AI生态热身赛 AI Agent 赛道，话题 #嘉立创EDA AI生态热身赛。感谢观看。

---

## 5. 合成

把画面和配音合在一起：

```powershell
& C:\ffmpeg\bin\ffmpeg.exe -y -i out\screen-raw.mp4 -i out\voice.m4a -map 0:v:0 -map 1:a:0 -c:v copy -c:a aac -b:a 192k -af "highpass=f=80,loudnorm=I=-16:TP=-1.5:LRA=11" -movflags +faststart -shortest out\final.mp4
```

如果配音比画面晚开始，用 `-itsoffset` 延迟音频（单位秒）：

```powershell
& C:\ffmpeg\bin\ffmpeg.exe -y -i out\screen-raw.mp4 -itsoffset 0.8 -i out\voice.m4a -map 0:v:0 -map 1:a:0 -c:v copy -c:a aac -b:a 192k -shortest out\final.mp4
```

如果配音开头有空白，先剪掉：

```powershell
& C:\ffmpeg\bin\ffmpeg.exe -y -ss 0.5 -i out\voice.m4a -c:a aac -b:a 192k out\voice-trim.m4a
```

然后重新合成。

检查成片：

```powershell
& C:\ffmpeg\bin\ffplay.exe out\final.mp4
```

---

## 6. 裁掉开头和结尾

如果开头有 ffmpeg 窗口、结尾有按 `q` 的画面，裁掉：

```powershell
& C:\ffmpeg\bin\ffmpeg.exe -y -ss 00:00:01.5 -i out\final.mp4 -to 00:03:50 -c:v libx264 -preset medium -crf 20 -c:a aac -b:a 192k -movflags +faststart out\final-trim.mp4
```

确认时长：

```powershell
& C:\ffmpeg\bin\ffprobe.exe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 out\final-trim.mp4
```

目标 210–240 秒。把 `final-trim.mp4` 改名成 `BoardLens-Agent-demo.mp4` 再上传。

---

## 7. 上传前检查

- [ ] 画面里没有 API Key、密码、个人邮箱
- [ ] 没有未提交的代码改动（`git status` 干净）
- [ ] 63 项测试显示 OK
- [ ] Agent 段显示 `tools 1` 和 `stop final`
- [ ] 视频里有 GitHub 地址
- [ ] 标题/简介带 `#嘉立创EDA AI生态热身赛`
- [ ] 时长 3:30–4:00

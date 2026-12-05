# BoardLens 演示视频脚本

目标时长：**3 分 30 秒左右**。不用露脸，录屏 + 中文旁白即可。重点是让评委在几分钟内看懂：**问题是什么、工具做了什么、结果如何验证**。

---

## 0. 录制前准备

在仓库根目录打开 PowerShell：

```powershell
chcp 65001
cd D:\DeepSeek\boardlens
$py = "C:\Users\Administrator\AppData\Local\Programs\Python\Python314\python.exe"
```

建议：

- 终端字体调到 18–20 号，窗口最大化。
- 关闭微信、QQ、浏览器里与项目无关的标签页。
- 不要录到 GitHub token、密码、个人邮箱。
- 先完整走一遍命令，确认 `out/` 下能生成报告。

可选：先清空演示产物。

```powershell
Remove-Item -Recurse -Force out -ErrorAction SilentlyContinue
```

---

## 1. 分镜表

### 0:00–0:25 开场：为什么做这个

**画面**：BoardLens 仓库根目录，或一张“原理图/PCB 并排”的示意图。

**旁白**：

> 大家好，我是 BoardLens（板鉴）的作者。硬件改版评审通常靠人眼对照原理图和 PCB：换了封装、改了电阻值、网络改名，很容易漏。嘉立创EDA 的 `.eprj3` 工程本身是结构化的，但它是给软件读的，不是给人或 AI 读的。BoardLens 就是把 `.eprj3` 变成可检查、可对比、可被 AI 调用的数据。

### 0:25–0:50 展示工程结构

**画面**：资源管理器打开 `tests\fixtures\example`，展开 `sch`、`pcb`。

**旁白**：

> 这是一个真实的 `.eprj3` 文件夹工程：`sch` 下是图页，`pcb` 下是 PCB，每行记录是 `outer||inner|` 的 JSON。BoardLens 不依赖 EDA 客户端，直接解析这些记录。

**操作**：

```powershell
Get-ChildItem tests\fixtures\example
```

### 0:50–1:25 工程体检

**画面**：终端。

**命令**：

```powershell
& $py -m boardlens scan tests\fixtures\example
```

**旁白**：

> 先做一次体检。它解析出 3 个图页、1 块 PCB、12 个元件、2 个网络、3 行 BOM，当前 0 错误 0 警告。这里的关键不是数字，而是它把位号、器件、封装、焊盘网络合并成了同一份模型。

### 1:25–2:00 生成 HTML 报告

**命令**：

```powershell
& $py -m boardlens review tests\fixtures\example --format html --out out\report.html
start out\report.html
```

**画面**：浏览器打开报告，滚动展示：

- 顶部统计
- 问题列表（当前为空）
- BOM 表
- 规则说明

**旁白**：

> `review` 会生成一份可以直接发给同事的 HTML 报告：统计、问题、BOM 和规则都在同一页。它也可以输出 Markdown 或 JSON；JSON 适合接 CI。

### 2:00–2:40 改版影响分析（重点）

**命令**：

```powershell
& $py examples\make_demo_variant.py
& $py -m boardlens diff tests\fixtures\example out\demo-v2
```

**画面**：终端输出 diff 表格。

**旁白**：

> 现在模拟一次改版：把 R1 的值改成 10k。`diff` 不只看文本差异，它会按位号、封装、贴片面和每个焊盘的网络来比较，并给出影响分类。这里报告“R1 值变更，影响是电气”，评审提示要求重新检查网络、电源和去耦。

**可选**：再改一个封装，展示“制造影响”。

### 2:40–3:15 MCP：让 AI 助手读工程

**画面**：终端，或编辑器里的 MCP 配置。

**命令**：

```powershell
'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' | & $py -m boardlens mcp
```

**旁白**：

> 除了人用，BoardLens 还可以作为 MCP server 被 AI 助手调用。它暴露 scan、review、diff 三个工具，AI 不需要理解 `.eprj3` 的底层格式，也不需要模型 API Key——模型是客户端自己的，BoardLens 只负责读工程。

**画面**：展示配置片段（README 第 7 节）：

```json
{
  "mcpServers": {
    "boardlens": {
      "command": "python",
      "args": ["-m", "boardlens", "mcp", "--project", "D:/path/to/project"]
    }
  }
}
```

### 3:15–3:30 收尾

**画面**：`python -m unittest discover -s tests -t .` 输出 `OK`，或仓库首页。

**命令**：

```powershell
& $py -m unittest discover -s tests -t . -v
```

**旁白**：

> 项目是纯 Python 标准库，零第三方依赖，离线可跑；有 32 个测试和 5 个可运行案例。代码、规则说明和验收表都在 GitHub 仓库里。如果这个工具对你有帮助，欢迎在赛事页面给 BoardLens 投票，谢谢。

---

## 2. 一句话备用开场（如果紧张）

> 改版评审最怕“看起来没改，其实改了”。BoardLens 把嘉立创EDA 的 `.eprj3` 工程变成可检查、可对比、可被 AI 调用的数据，让漏改的封装、值和网络在出板前暴露出来。

---

## 3. 录制检查

- [ ] 视频开头或标题包含话题 `#嘉立创EDA AI生态热身赛`
- [ ] 画面能看清项目名 **BoardLens（板鉴）**
- [ ] 至少完整展示一次 `scan`、一次 `review`、一次 `diff`
- [ ] 说明“零第三方依赖 / 离线 / 不需要模型 Key”
- [ ] 结尾给出 GitHub 仓库地址（或屏幕上的仓库首页）
- [ ] 视频长度 3–5 分钟，不要超过 10 分钟
- [ ] 上传到 B 站/YouTube 等平台，设为公开或可访问

---

## 4. 如果某条命令失败

| 现象 | 处理 |
| --- | --- |
| `python` 打开应用商店 | 改用 `& $py`，或 `py -3` |
| 中文乱码 | 先 `chcp 65001`；或把输出重定向到文件再打开 |
| `start` 打不开 | 手动在资源管理器里双击 `out\report.html` |
| MCP 命令没有输出 | 确认 JSON 是一行；PowerShell 管道可能提前关闭，改用 `cmd /c echo {...} | python -m boardlens mcp` |
| `out\demo-v2` 已存在 | 脚本会自动删除重建，或手动删掉 |

# 嘉立创 EDA 官方 DRC 接入（只读）

![BoardLens Studio 官方 DRC 入口](images/studio-jlc.png)

BoardLens 的静态规则检查的是 **工程数据一致性**：位号、封装、BOM 归并、网络命名、原理图/PCB 位号是否对得上。它不替代嘉立创EDA 的 DRC，也不做制造签核。

从 0.6.0 起，BoardLens 提供一个可选的只读桥：

```text
BoardLens 静态规则  ──┐
                      ├── 同一份 .eprj3 → 同一份审查报告
嘉立创官方 DRC      ──┘
```

## 1. 为什么不直接调用“嘉立创 AI”

截至 2026-12-11，嘉立创公开的接口里没有“设计 AI 模型”的 API：

- `open.jlc.com` 开放平台主要是订单、ERP、生产类接口；
- 嘉立创EDA V4 的 AI 功能在编辑器内部，公开扩展 API 没有对应的模型调用入口；
- 第三方 AI 插件/MCP 调用的是 EDA 扩展 API、自动布线、DRC，不是嘉立创自研大模型。

所以 BoardLens 不假装已经接入“嘉立创 AI”。它接入的是嘉立创**真正开放、可验证**的 EDA 引擎能力：打开工程、读取工程信息、打开 PCB、运行官方 DRC。等嘉立创未来开放设计 AI API，只需在现有 `LLMClient` provider 体系里加一个适配器。

## 2. 环境要求

- Windows；
- 已安装嘉立创EDA专业版（本机验证版本 4.1.126）；
- `lceda-pro.exe` 可被自动找到，或设置：

```powershell
$env:BOARDLENS_LCEDA_EXE = "D:\管理\lceda-pro\lceda-pro.exe"
```

BoardLens 会先把工程复制到临时目录，再以 `--headless true` 打开副本、运行 DRC，结束后自动 `session close --destroy` 并删除临时目录。原工程不会被写入，也不会上传。

## 3. CLI

```powershell
python -m boardlens jlc --status
python -m boardlens jlc --project tests\fixtures\example
python -m boardlens jlc --project tests\fixtures\example --json
python -m boardlens jlc --project tests\fixtures\example --fail-on-error
```

`--pcb` 可指定 PCB 名称或 UUID；不填取第一块 PCB。

示例输出：

```text
嘉立创官方 DRC（只读）
工程: D:\DeepSeek\boardlens\tests\fixtures\example\eprj3-example.eprj3
PCB: PCB1 (31fcc6617aca97ff)
状态: failed   问题: 15
分类: No Connection 14  Netlist Error 1
```

`--json` 返回结构化结果，便于 CI 或二次处理。

## 4. Studio

打开 `python start.py`，进入「报告导出」页，点「运行官方 DRC」。页面会显示：

- 官方 DRC 状态与总数；
- `No Connection` / `Netlist Error` 等分类计数；
- 前 8 条问题；
- 与上方 BoardLens 静态规则结果并列对照。

## 5. 样例对照（官方示例工程）

| 检查 | 结果 |
| --- | --- |
| BoardLens 静态规则 | 0 错误 / 0 警告 / 0 提示 |
| 嘉立创官方 DRC | 15 条：14 × No Connection，1 × Netlist Error |

这个差异是**预期**的：官方示例的 PCB 与原理图网表并不完全同步，且部分 SMD 焊盘没有连接。它说明：

- BoardLens 的“0 问题”只代表静态规则通过，不代表 DRC/DFM/可生产；
- 把官方 DRC 拉进同一份报告，能避免“工具说没问题”的误判；
- AI 只解释两边差异和修复优先级，不替代官方签核。

## 6. 安全边界

- 只监听本机 Studio；DRC 通过本机 `lceda-pro` 进程执行；
- 不修改 `.eprj3`，不写回 EDA；
- 不把工程上传到云端；
- 会话用完即关；
- 不把 DRC 结果说成“AI 结果”。

## 7. 未来

如果嘉立创开放设计 AI API，计划增加：

```text
provider = "jlc"
```

并复用现有的工具白名单、token 预算、trace 和错误映射。当前不建议用 UI 自动化点编辑器里的 AI 按钮：脆弱、不可复现，也无法在 CI 中验证。

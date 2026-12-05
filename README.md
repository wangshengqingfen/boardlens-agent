# BoardLens（板鉴）

> 把嘉立创EDA `.eprj3` 工程变成可读、可检查、可对比、可被 AI 调用的结构化数据。

**参赛项目**：嘉立创EDA「AI驱动硬件开发工具生态热身赛」· 工具生态赛道  
**话题**：#嘉立创EDA AI生态热身赛

BoardLens 是一个**零第三方依赖**的 Python 工具：直接解析嘉立创EDA专业版的 `.eprj3` 文件夹工程，做工程体检、BOM/网络检查、两版工程对比，并同时提供 CLI、Markdown/HTML/JSON 报告和 MCP stdio server。全程离线，不需要大模型 API Key。

---

## 1. 它解决什么问题

硬件改版评审通常靠人眼对照原理图和 PCB：

- 换了封装，BOM 和钢网要不要重出？
- 改了上拉电阻值，哪些网络 affected？
- 位号重复、焊盘没连、原理图和 PCB 对不上，能不能在出板前发现？
- AI 助手想帮忙看工程，却读不懂 EDA 的二进制/私有格式。

BoardLens 的思路是：**先把工程文件解析成稳定的数据模型，再把“体检”和“改版影响”做成可重复运行的规则**。这样人、CI、AI 助手都能用同一份结果。

---

## 2. 功能

| 能力 | 命令 | 说明 |
| --- | --- | --- |
| 工程体检 | `boardlens scan` | 图页/PCB/元件/网络/BOM 统计 + 主要问题 |
| 完整体检报告 | `boardlens review` | Markdown / HTML / JSON，可写入文件 |
| 改版影响分析 | `boardlens diff` | 增删元件、器件/值/封装/贴片面、引脚网络、网络改名 |
| CI 阻断 | `review --fail-on warning`、`diff --fail-on-change` | 达到条件返回退出码 2 |
| AI 助手接入 | `boardlens mcp` | MCP stdio server，暴露 scan/review/diff 三个工具 |

**规则编号**（稳定，便于在报告和 CI 中引用）：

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

## 3. 安装

要求：**Python 3.10+**，不需要安装任何第三方包。

```bash
git clone <你的仓库地址>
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

## 4. 快速开始

仓库自带官方 `.eprj3` 样例，位于 `tests/fixtures/example`。

```bash
# 1) 快速体检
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

### 退出码

| 退出码 | 含义 |
| --- | --- |
| 0 | 成功；`review` 未达到 `--fail-on` 条件 |
| 1 | 路径/格式/解析错误 |
| 2 | `review` 达到 `--fail-on` 条件，或 `diff --fail-on-change` 发现差异 |

---

## 5. 五个可运行案例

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

- [规则说明](docs/rules.md)：每条规则查什么、怎么判、为什么会误报。
- [演示视频脚本](docs/demo.md)：3 分钟录屏分镜和旁白。
- [报名与提交资料](docs/submission.md)：报名页可复制的项目简介、目标验收表、推送步骤。

---

## 6. 测试

```bash
python -m unittest discover -s tests -t . -v
```

当前共 **32 个测试**，覆盖：

- 记录格式解析（`outer||inner|`、空 inner、多文档、索引文件）
- 官方样例的图页/PCB/元件/网络/BOM 数量与器件合并
- BOM001 / BOM002 / BOM004 / BOM005、NET001 / NET002 / NET003、PRJ001
- Markdown / HTML / JSON 报告
- 改版 diff：值变化、位号重命名、网络改名、无差异
- MCP：initialize、tools/list、scan/review 调用、未知工具、stdio 子进程
- CLI：scan JSON、review 写文件、`--fail-on`、`--fail-on-change`、错误路径

测试不依赖网络、不依赖 EDA 客户端。

---

## 7. MCP：让 AI 助手读工程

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

## 8. 目录结构

```text
boardlens/
├─ boardlens/
│  ├─ model.py       # 数据类：Component / Page / Pcb / Issue / Project
│  ├─ parser.py      # .eprj3 记录、文档、工程索引、原理图/PCB 解析
│  ├─ checks.py      # BOM / NET / PRJ 规则
│  ├─ diff.py        # 两版工程对比与影响分类
│  ├─ report.py      # Markdown / HTML / JSON 报告
│  ├─ mcp.py         # MCP stdio server（JSON-RPC 2.0）
│  └─ cli.py         # scan / review / diff / mcp
├─ tests/
│  ├─ fixtures/example/   # 官方 .eprj3 样例
│  ├─ helpers.py
│  ├─ test_core.py
│  └─ test_integration.py
├─ examples/
│  ├─ run_cases.py
│  └─ make_demo_variant.py
├─ docs/
│  ├─ rules.md
│  ├─ demo.md
│  └─ submission.md
├─ pyproject.toml
├─ LICENSE
└─ README.md
```

---

## 9. 设计取舍

1. **零第三方依赖**：只用 Python 标准库，评委和同学 clone 下来就能跑，不需要装 EDA、Node 或模型 SDK。
2. **直接解析 `.eprj3`**：体检/对比不依赖 GUI 或 CLI；需要 DRC、截图时再调嘉立创EDA CLI 即可。
3. **原理图封装为空时不误报**：官方样例中原理图 `Footprint` 属性多为 `null`，封装要从 PCB 同位号合并；BoardLens 先合并再检查 BOM004。
4. **网络连接以 PCB `PAD_NET` 为准**：v0.1 不做完整的原理图导线追踪，避免把“画了线但没生成网络”的情况误判为已连接。
5. **JSON 不含时间戳**：方便 CI 做稳定 diff；Markdown/HTML 才带生成时间。
6. **MCP 只读**：当前工具只读取工程，不修改文件，降低 AI 误操作风险。

---

## 10. 已知限制

- 只支持 `.eprj3` 文件夹工程，不支持旧的 `.eprj` / `.eprj2`。
- v0.1 是静态检查，不替代 DRC/ERC；不检查线宽、间距、阻抗、叠层等几何规则。
- 原理图导线没有做完整网络追踪；网络规则主要基于 PCB 的 `PAD_NET`。只有原理图、没有 PCB 的工程，网络类规则会明显减少。
- 多板工程当前按合并后的位号统计，可能误报重复位号（会给出 `PRJ005` 提示）。
- 设计变体（Variant）、层次图跨页网络、面板文件尚未覆盖。
- 器件/封装名依赖工程内的 `DEVICE` / `FOOTPRINT` 文档；外部库未解析。
- BOM 的“值”字段在样例中为空，当前按 `(device, footprint, value)` 分组。

---

## 11. 目标验收表

| 目标 | 验收方式 | 状态 |
| --- | --- | --- |
| 解析官方 `.eprj3` 样例 | `python -m boardlens scan tests/fixtures/example` 输出 3 图页 / 1 PCB / 12 元件 / 2 网络 | 通过 |
| 工程体检规则可触发 | 5 个案例覆盖 BOM004、NET001、NET002、diff | 通过（5/5） |
| 单元/集成测试 | `python -m unittest discover -s tests -t . -v` | 通过（32 个） |
| CLI 可用 | `scan` / `review` / `diff` / `mcp` 四个子命令 | 通过 |
| 报告格式 | Markdown / HTML / JSON 三种输出 | 通过 |
| CI 阻断 | `review --fail-on warning`、`diff --fail-on-change` 返回 2 | 通过 |
| MCP 接入 | initialize / tools/list / tools/call + stdio 子进程测试 | 通过 |
| GitHub 公开仓库 + 持续提交 | 报名后创建，按周末迭代提交 | 待完成 |
| 演示视频 | 录屏：体检 → 改版对比 → MCP 调用 | 待录制 |
| 报名立项 | 赛事页面提交项目名与目标 | 待完成 |

---

## 12. 比赛交付清单

- [x] 中文 README（安装、运行命令、案例预期结果、验收表）
- [x] 至少 3 个可运行测试案例（实际 5 个）
- [x] 自动化测试（32 个，unittest）
- [x] 演示用的真实 `.eprj3` 样例
- [ ] GitHub 公开仓库（报名后创建）
- [ ] 演示视频（平台不限）
- [ ] README / 视频带话题 `#嘉立创EDA AI生态热身赛`
- [ ] 从启动起持续 Commit/PR，不临截止一次性上传

---

## 13. 后续计划

- `diff` 增加 BOM/位号/封装的 CSV 导出，方便采购和贴片核对。
- 增加 GitHub Action 示例：PR 里自动跑 `review --fail-on error` 和 `diff`。
- 支持设计变体（Variant）与多板工程的按板检查。
- 增加一个可选的嘉立创EDA CLI 适配层：需要 DRC/截图时调用客户端，不改变离线体检的主路径。
- 用真实项目（如 555 呼吸灯板）做端到端演示，补更多 fixture。

---

## 14. 许可证

MIT License，见 [LICENSE](LICENSE)。

`tests/fixtures/example` 是嘉立创EDA 官方格式仓库的示例工程，仅作只读测试 fixture，来源与版权说明见 [NOTICE.md](NOTICE.md)。

---

如果这个工具对你有帮助，欢迎在赛事页面给 BoardLens 投票，或提 Issue 告诉我你想检查的工程规则。

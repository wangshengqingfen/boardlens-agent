# 报名与提交资料

> 用途：复制到赛事报名页 / 提交页。带 `<...>` 的内容请在提交前替换成真实信息。
> 赛事官网：https://oshwhub.com/activities/ai-hardware-tool-ecosystem

---

## 1. 基本信息（报名页）

| 字段 | 填写 |
| --- | --- |
| 项目名称 | **BoardLens（板鉴）** |
| 参赛赛道 | **工具生态赛道** |
| 项目类型 | EDA 工程文件解析 / 工程体检 / 改版影响分析 / MCP 工具 |
| 是否使用大模型 | 否（工具本身离线运行；可作为 MCP server 被 AI 客户端调用） |
| GitHub 仓库 | `https://github.com/<你的用户名>/boardlens` |
| 演示视频 | `<视频链接>` |
| 作者 | `<你的名字或昵称>` |
| 身份 | 高中生 / 个人参赛 |

> 每人只能报名 1 次、提交 1 个项目、选择 1 个赛道。不要重复建项目。

---

## 2. 一句话介绍

> 把嘉立创EDA `.eprj3` 工程变成可读、可检查、可对比、可被 AI 调用的结构化数据，让改版评审在出板前发现封装、值和网络的变化。

---

## 3. 项目简介（约 300 字，可直接粘贴）

BoardLens（板鉴）是一个面向嘉立创EDA `.eprj3` 工程的离线体检与改版影响分析工具。它不依赖 EDA 客户端，直接解析工程文件夹里的 JSON 记录，把图页、PCB、元件、封装、焊盘和网络合并成统一模型，然后做三件事：

1. **工程体检**：检查缺位号、位号重复、缺器件/封装、原理图与 PCB 不一致、焊盘未连接、单焊盘网络、网络名重复等问题，输出 Markdown / HTML / JSON 报告。
2. **改版影响分析**：对比两版工程，按位号、器件、值、封装、贴片面和每个焊盘的网络给出变更，并分类为电气、制造、装配、文档影响。
3. **AI 接入**：通过 MCP stdio server 暴露 scan / review / diff 三个工具，AI 助手不需要理解 `.eprj3` 底层格式，也不需要模型 API Key。

项目纯 Python 标准库实现，零第三方依赖，离线可跑；自带 5 个可运行案例和 32 个自动化测试，适合个人开发者、学生和 CI 使用。

---

## 4. 项目说明（约 600 字，提交页/README 可复用）

### 4.1 背景

硬件改版评审通常靠人眼对照原理图和 PCB。换封装、改电阻值、网络改名、位号重复，这些变化在图上不显眼，却会影响 BOM、钢网、贴片和调试。嘉立创EDA 的 `.eprj3` 已经是结构化的文件夹工程，但它的记录格式是给软件读的，人很难直接 review，AI 助手也缺少稳定入口。

### 4.2 做法

BoardLens 先做“解析”，再做“规则”，最后做“输出”：

- **解析**：按 `outer||inner|` 拆分记录，按 `DOCHEAD` 分文档，读取工程索引 `profile` 定位图页/PCB；把原理图与 PCB 按位号合并，解决“原理图封装为 null、封装只在 PCB”这一常见情况。
- **规则**：15 条稳定编号的规则，覆盖 BOM（BOM001–005）、网络（NET001–004）、工程（PRJ001–006）。规则只做静态检查，不替代 DRC/ERC。
- **输出**：CLI `scan / review / diff / mcp`；报告支持 Markdown、HTML、JSON；JSON 不含时间戳，方便 CI 稳定 diff；`--fail-on` / `--fail-on-change` 返回退出码 2，可阻断流水线。
- **AI 接入**：MCP stdio server 提供 `boardlens_scan`、`boardlens_review`、`boardlens_diff`，客户端可以是任何支持 MCP 的 AI 工具。

### 4.3 技术亮点

- **零第三方依赖**：只用 Python 标准库，clone 下来就能跑，评委可复现。
- **直接解析 `.eprj3`**：体检和对比不需要打开 EDA，适合 CI 和批量检查。
- **改版影响分类**：不是文本 diff，而是按位号/焊盘网络比较，能识别“网络改名但引脚集合不变”。
- **MCP 只读**：AI 只能读工程，不能改文件，降低误操作风险。
- **可验证**：5 个案例 + 32 个测试，覆盖解析、规则、报告、diff、MCP、CLI。

### 4.4 当前进度

- 已完成：解析器、15 条规则、diff、三种报告、CLI、MCP server、5 个案例、32 个测试、中文 README、规则说明、GitHub Actions 配置。
- 进行中：真实工程样例扩充、视频录制、GitHub 持续提交。
- 后续：设计变体（Variant）、多板按板检查、原理图导线网络追踪、规则抑制配置。

---

## 5. 目标验收表（提交时附在 README/表单）

| 目标 | 验收方式 | 状态 |
| --- | --- | --- |
| 解析官方 `.eprj3` 样例 | `python -m boardlens scan tests/fixtures/example` 输出 3 图页 / 1 PCB / 12 元件 / 2 网络 | 通过 |
| 工程体检规则可触发 | 5 个案例覆盖 BOM004、NET001、NET002、diff | 通过（5/5） |
| 自动化测试 | `python -m unittest discover -s tests -t . -v` | 通过（32 个） |
| CLI | `scan` / `review` / `diff` / `mcp` | 通过 |
| 报告格式 | Markdown / HTML / JSON | 通过 |
| CI 阻断 | `review --fail-on warning`、`diff --fail-on-change` 返回 2 | 通过 |
| MCP | initialize / tools/list / tools/call + stdio 子进程测试 | 通过 |
| GitHub 公开仓库 + 持续提交 | 报名后创建，按周末迭代提交 | 进行中 |
| 演示视频 | 录屏：体检 → 报告 → 改版对比 → MCP | 进行中 |
| 报名立项 | 赛事页面提交项目名与目标 | 待完成 |

---

## 6. 报名步骤（用户操作）

1. 打开 https://oshwhub.com/activities/ai-hardware-tool-ecosystem ，登录嘉立创账号。
2. 找到「报名立项」，填写：
   - 项目名称：`BoardLens（板鉴）`
   - 赛道：`工具生态赛道`
   - 项目简介：复制本文第 3 节
   - 目标/计划：复制第 4.4 节，按页面字数删减
3. 提交后截图保存报名成功页（后续提交作品可能要用）。
4. 在 GitHub 新建 **Public** 仓库，名称建议 `boardlens`，**不要**勾选初始化 README（本地已有提交）。

> 本机未安装全局 Git：下面所有 `git` 都可替换为 `D:\DeepSeek\tools\PortableGit\cmd\git.exe`。
5. 在本地仓库推送：

```powershell
cd <仓库目录>
git remote add origin https://github.com/<你的用户名>/boardlens.git
git push -u origin main
```

6. 认证并推送。PortableGit 自带的 GCM 可能启动失败，推荐改用 Windows 凭据管理器 + PAT：
   ```powershell
   git config credential.helper wincred
   git push -u origin main
   ```
   用户名填 GitHub 用户名；密码填 **Personal Access Token（PAT）**，不是 GitHub 登录密码。
   PAT 生成：GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic) → Generate new token (classic)，勾选 `repo`。
   也可以改用 GitHub Desktop：登录后 `File → Add local repository` 选择本目录，再 `Publish repository`（取消勾选 private）。
7. 推送成功后，打开仓库确认：
   - 是 Public
   - README 能正常显示
   - `tests/fixtures/example` 和代码都在
8. 把仓库地址替换进 README 的 `git clone <你的仓库地址>`，再提交一次：

```powershell
git add README.md
git commit -m "docs: add repository URL"
git push
```

9. 录视频（见 `docs/demo.md`），上传后把链接填到提交页。
10. 在截止 **2027-02-12** 前提交作品；之后保持仓库可访问。

---

## 7. 提交前检查清单

- [ ] GitHub 仓库是 **Public**
- [ ] README 是中文，包含安装、运行命令、5 个案例预期结果、目标验收表
- [ ] `python -m unittest discover -s tests -t .` 在干净 clone 上通过
- [ ] `python examples/run_cases.py` 输出 5/5
- [ ] 仓库有持续 Commit（不是最后一天一次性上传）
- [ ] 演示视频可访问，标题/简介带 `#嘉立创EDA AI生态热身赛`
- [ ] README 带话题 `#嘉立创EDA AI生态热身赛`
- [ ] 报名页项目名、赛道、简介与实际仓库一致
- [ ] 没有提交密钥、token、个人隐私信息
- [ ] 提交后保存作品提交成功截图

---

## 8. 常见问题

**Q：报名页要求“项目目标”，写多少？**  
A：写 3–5 条可验收的目标即可，直接参考第 5 节，不要写“做一个平台”这种无法验收的话。

**Q：没有大模型 API Key 会影响吗？**  
A：本项目是工具生态赛道，工具本身不调用模型；MCP 是给有模型的客户端用的，评委可以用任意 MCP 客户端验证。答辩时说明这一点即可。

**Q：可以用官方样例吗？**  
A：可以，样例仅作为只读测试 fixture，已在 `NOTICE.md` 标注来源；项目代码和规则是原创实现。

**Q：视频必须露脸吗？**  
A：不需要，录屏 + 旁白即可；重点是讲清问题和演示。

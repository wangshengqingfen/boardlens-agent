"use strict";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const state = {
  project: "",
  data: null,
  diff: null,
  report: null,
  meta: null,
  issueFilter: "all",
  workflow: "",
};

function escapeHtml(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function setStatus(text, kind = "idle") {
  $("#statusText").textContent = text;
  const dot = $("#statusDot");
  dot.className = "status-dot" + (kind === "idle" ? "" : " " + kind);
}

function showToast(message, isError = false) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.className = "toast" + (isError ? " error" : "");
  toast.classList.remove("hidden");
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(() => toast.classList.add("hidden"), 5200);
}

async function api(path, body) {
  const options = {
    method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json" },
  };
  if (body !== undefined) options.body = JSON.stringify(body);
  const response = await fetch(path, options);
  let payload;
  try {
    payload = await response.json();
  } catch (error) {
    throw new Error(`服务返回了非 JSON 内容（HTTP ${response.status}）`);
  }
  if (!response.ok || payload.ok === false) {
    throw new Error(payload.error || `请求失败（HTTP ${response.status}）`);
  }
  return payload;
}

function setBusy(button, busy, label) {
  if (!button) return;
  button.disabled = busy;
  if (label) {
    if (!button.dataset.label) button.dataset.label = button.textContent;
    button.textContent = busy ? label : button.dataset.label;
  } else if (!busy && button.dataset.label) {
    button.textContent = button.dataset.label;
  }
}

function renderProviderOptions(meta) {
  const options = meta.providers
    .map((provider) => `<option value="${escapeHtml(provider.name)}">${escapeHtml(provider.label)}</option>`)
    .join("");
  $("#provider").innerHTML = options;
  $("#agentProvider").innerHTML = options;
  const defaultProvider = meta.default_provider || "deepseek";
  $("#provider").value = defaultProvider;
  $("#agentProvider").value = defaultProvider;
  syncProvider(defaultProvider);
}

function providerMeta(name) {
  if (!state.meta) return null;
  return state.meta.providers.find((provider) => provider.name === name) || null;
}

function syncProvider(name) {
  const provider = providerMeta(name);
  if (!provider) return;
  $("#provider").value = name;
  $("#agentProvider").value = name;
  const modelInput = $("#agentModel");
  if (!modelInput.value || modelInput.dataset.auto !== "false") {
    modelInput.value = provider.model;
    modelInput.dataset.auto = "true";
  }
  const available = Boolean(state.meta && state.meta.key_available[name]);
  const badge = $("#keyBadge");
  badge.textContent = provider.allow_empty_key ? "本地" : available ? "已配置" : "未配置";
  badge.className = "key-badge " + (provider.allow_empty_key || available ? "ok" : "missing");
  $("#agentKeyHint").textContent = provider.allow_empty_key
    ? "本地服务通常不需要 Key。"
    : available
      ? "服务端已检测到 Key，可留空。"
      : "未检测到 Key，可在这里临时填入；不会写入工程。";
}

function workflowById(id) {
  return (state.workflows || []).find((workflow) => workflow.id === id) || null;
}

function renderWorkflowOptions(meta) {
  state.workflows = (meta && meta.workflows) || [];
  const options = [`<option value="">自由审查（全部工具）</option>`]
    .concat(state.workflows.map((workflow) => (
      `<option value="${escapeHtml(workflow.id)}">${escapeHtml(workflow.name)} · ${escapeHtml(workflow.agent)}</option>`
    )))
    .join("");
  $("#agentWorkflow").innerHTML = options;
  renderWorkflowCards();
}

function renderWorkflowCards() {
  const container = $("#workflowCards");
  if (!container) return;
  if (!state.workflows.length) {
    container.innerHTML = `<div class="empty-inline">工作流未加载。</div>`;
    return;
  }
  container.innerHTML = state.workflows.map((workflow) => {
    const active = workflow.id === state.workflow ? " active" : "";
    const tools = (workflow.tools || []).map((tool) => {
      const name = typeof tool === "string" ? tool : tool.name;
      const label = typeof tool === "string" ? tool : (tool.label || tool.name);
      return `<span title="${escapeHtml(name)}">${escapeHtml(label)}</span>`;
    }).join("");
    return `
      <button class="workflow-card${active}" data-workflow="${escapeHtml(workflow.id)}">
        <div class="wf-top"><span class="wf-icon">${escapeHtml(workflow.icon || "🧩")}</span><span class="badge neutral">${escapeHtml(workflow.agent)}</span></div>
        <h3>${escapeHtml(workflow.name)}</h3>
        <p>${escapeHtml(workflow.tagline)}</p>
        <p>${escapeHtml(workflow.description)}</p>
        <div class="wf-tools">${tools}</div>
      </button>`;
  }).join("");
}

function selectWorkflow(id, jump = false) {
  const workflow = workflowById(id);
  state.workflow = workflow ? workflow.id : "";
  const select = $("#agentWorkflow");
  if (select.value !== state.workflow) select.value = state.workflow;
  $("#agentWorkflowBadge").textContent = workflow ? workflow.agent : "自由审查";
  $("#agentWorkflowHint").textContent = workflow
    ? `${workflow.agent}：${workflow.description}`
    : "自由审查：开放全部工具，适合自己提问。";
  const needsDiff = Boolean(workflow && workflow.needs_diff);
  $("#agentDiffFields").classList.toggle("hidden", !needsDiff);
  if (workflow) {
    $("#agentQuestion").value = workflow.default_question;
    if (needsDiff) {
      if (!$("#agentOld").value) $("#agentOld").value = $("#diffOld").value || (state.data && state.data.root) || "";
      if (!$("#agentNew").value) $("#agentNew").value = $("#diffNew").value || "out/demo-v2";
    }
  }
  renderWorkflowCards();
  if (jump) switchTab("agent");
}

function showWorkspace() {
  $("#emptyState").classList.add("hidden");
  $("#workspace").classList.remove("hidden");
}

function showEmpty() {
  $("#emptyState").classList.remove("hidden");
  $("#workspace").classList.add("hidden");
}

function renderOverview() {
  const data = state.data;
  if (!data) return;
  const counts = data.counts;
  $("#statPages").textContent = counts.pages;
  $("#statPcbs").textContent = counts.pcbs;
  $("#statParts").textContent = counts.parts;
  $("#statNets").textContent = counts.nets;
  $("#statBom").textContent = counts.bom_lines;
  $("#statErrors").textContent = counts.errors;
  $("#statWarnings").textContent = counts.warnings;
  $("#navErrors").textContent = (data.issues || []).length;
  $("#navErrors").className = "pill " + (counts.errors ? "danger" : (counts.warnings ? "warn" : ""));
  $("#navBom").textContent = counts.bom_lines;

  const verdict = $("#verdict");
  verdict.textContent = `结论：${data.verdict}`;
  verdict.className = "verdict" + (counts.errors ? " bad" : "");

  $("#projectName").textContent = data.name || data.root;
  $("#overviewSub").textContent = `${data.root} · 静态规则体检`;
  $("#summaryText").textContent = data.summary || "";

  $("#pagesCount").textContent = `${data.pages.length} 页`;
  $("#pagesList").innerHTML = data.pages.length
    ? data.pages.map((page) => `
      <div class="list-item">
        <strong>${escapeHtml(page.title)}</strong>
        <span>${escapeHtml(page.schematic || "-")} · ${page.parts.length} 元件</span>
      </div>`).join("")
    : `<div class="empty-cell">没有图页</div>`;

  $("#pcbsCount").textContent = `${data.pcbs.length} 块`;
  $("#pcbsList").innerHTML = data.pcbs.length
    ? data.pcbs.map((pcb) => `
      <div class="list-item">
        <strong>${escapeHtml(pcb.title)}</strong>
        <span>${pcb.parts.length} 元件 · ${pcb.nets.length} 网络</span>
      </div>`).join("")
    : `<div class="empty-cell">没有 PCB</div>`;

  const warnings = data.warnings || [];
  $("#warningsPanel").classList.toggle("hidden", warnings.length === 0);
  $("#warningsList").innerHTML = warnings.map((warning) => `<li>${escapeHtml(warning)}</li>`).join("");

  $("#diffOld").value = data.root;
  $("#diffNew").value = "out/demo-v2";
}

function renderIssues() {
  if (!state.data) return;
  const issues = state.data.issues || [];
  const filtered = state.issueFilter === "all"
    ? issues
    : issues.filter((issue) => issue.severity === state.issueFilter);
  const severityLabels = { error: "错误", warning: "警告", info: "提示" };
  $("#issuesBody").innerHTML = filtered.length
    ? filtered.map((issue) => `
      <tr>
        <td><span class="badge ${escapeHtml(issue.severity)}">${escapeHtml(severityLabels[issue.severity] || issue.severity)}</span></td>
        <td><code>${escapeHtml(issue.rule)}</code></td>
        <td>${escapeHtml((issue.refs || []).join(", ") || "-")}</td>
        <td>${escapeHtml(issue.detail)}</td>
        <td>${escapeHtml(issue.suggestion || "-")}</td>
      </tr>`).join("")
    : `<tr><td colspan="5" class="empty-cell">当前筛选下没有问题。</td></tr>`;
}

function renderBom() {
  if (!state.data) return;
  const bom = state.data.bom || [];
  $("#bomBadge").textContent = `${bom.length} 行`;
  $("#bomBody").innerHTML = bom.length
    ? bom.map((line) => `
      <tr>
        <td>${escapeHtml((line.designators || []).join(", "))}</td>
        <td>${line.qty}</td>
        <td>${escapeHtml(line.device || "-")}</td>
        <td>${escapeHtml(line.footprint || "-")}</td>
        <td>${escapeHtml(line.value || "-")}</td>
        <td>${escapeHtml(line.side || "-")}</td>
      </tr>`).join("")
    : `<tr><td colspan="6" class="empty-cell">没有可识别的元件。</td></tr>`;
}

function renderAll() {
  renderOverview();
  renderIssues();
  renderBom();
}

async function scanProject() {
  const project = $("#project").value.trim();
  if (!project) {
    showToast("请先填写 .eprj3 工程路径。", true);
    return;
  }
  setBusy($("#scanBtn"), true, "体检中…");
  setBusy($("#refreshBtn"), true, "…");
  setStatus("体检中", "busy");
  try {
    const result = await api("/api/scan", { project });
    state.data = result.project;
    state.project = result.project.root;
    $("#project").value = result.project.root;
    showWorkspace();
    renderAll();
    setStatus("体检完成", "ok");
    showToast(`已加载 ${result.project.name}：${result.project.counts.parts} 个元件，${result.project.counts.errors} 个错误`);
  } catch (error) {
    setStatus("体检失败", "error");
    showToast(error.message, true);
  } finally {
    setBusy($("#scanBtn"), false);
    setBusy($("#refreshBtn"), false);
  }
}

async function runDiff() {
  const oldPath = $("#diffOld").value.trim();
  const newPath = $("#diffNew").value.trim();
  if (!oldPath || !newPath) {
    showToast("请填写旧版和新版工程路径。", true);
    return;
  }
  setBusy($("#diffBtn"), true, "对比中…");
  setStatus("对比改版", "busy");
  try {
    const result = await api("/api/diff", { old: oldPath, new: newPath });
    state.diff = result.diff;
    renderDiff();
    setStatus("对比完成", "ok");
  } catch (error) {
    setStatus("对比失败", "error");
    showToast(error.message, true);
  } finally {
    setBusy($("#diffBtn"), false);
  }
}

function renderDiff() {
  const diff = state.diff;
  if (!diff) return;
  $("#diffPlaceholder").classList.add("hidden");
  $("#diffResult").classList.remove("hidden");
  const summary = diff.data.summary || {};
  const cards = [
    ["总变更", summary.total || 0, ""],
    ["电气", summary.electrical || 0, "error"],
    ["制造", summary.manufacturing || 0, "warning"],
    ["装配", summary.assembly || 0, ""],
    ["文档", summary.documentation || 0, ""],
  ];
  $("#diffStats").innerHTML = cards.map(([label, value, cls]) => `
    <div class="stat ${cls}"><span>${value}</span><label>${label}</label></div>`).join("");

  const changes = diff.data.changes || [];
  $("#diffBody").innerHTML = changes.length
    ? changes.map((change) => `
      <tr>
        <td><span class="badge ${change.impact === "electrical" ? "error" : change.impact === "manufacturing" ? "warning" : "info"}">${escapeHtml(change.impact_label || change.impact)}</span></td>
        <td>${escapeHtml(change.kind_label || change.kind)}</td>
        <td><code>${escapeHtml(change.target)}</code></td>
        <td>${escapeHtml(change.detail)}</td>
      </tr>`).join("")
    : `<tr><td colspan="4" class="empty-cell">两个工程未发现差异。</td></tr>`;
  $("#diffMarkdown").textContent = diff.markdown || "";
}

async function runAgent() {
  if (!state.data) {
    showToast("请先体检一个工程。", true);
    return;
  }
  const question = $("#agentQuestion").value.trim();
  if (!question) {
    showToast("请填写要问 Agent 的问题。", true);
    return;
  }
  const provider = $("#agentProvider").value;
  const model = $("#agentModel").value.trim();
  const apiKey = $("#agentKey").value.trim();
  const workflow = workflowById(state.workflow);
  const oldPath = $("#agentOld").value.trim();
  const newPath = $("#agentNew").value.trim();
  if (workflow && workflow.needs_diff && (!oldPath || !newPath)) {
    showToast("改版评审工作流需要旧版和新版工程路径。", true);
    return;
  }
  setBusy($("#agentBtn"), true, "运行中…");
  setStatus("Agent 运行中", "busy");
  try {
    const result = await api("/api/agent", {
      project: state.project,
      question,
      provider,
      model,
      api_key: apiKey,
      workflow: workflow ? workflow.id : "",
      old: oldPath,
      new: newPath,
    });
    renderAgent(result);
    setStatus("Agent 完成", "ok");
  } catch (error) {
    setStatus("Agent 失败", "error");
    showToast(error.message, true);
  } finally {
    setBusy($("#agentBtn"), false);
  }
}

function renderAgent(result) {
  $("#agentPlaceholder").classList.add("hidden");
  $("#agentResult").classList.remove("hidden");
  $("#agentAnswer").textContent = result.answer || "";
  const usage = result.usage || {};
  $("#agentMeta").textContent = [
    result.agent || "",
    result.provider || "",
    result.model || "",
    `${usage.total_tokens || 0} tokens`,
    `${(result.tool_calls || []).length} 次工具`,
    `stop ${result.stopped_reason || "-"}`,
  ].filter(Boolean).join(" · ");
  const trace = result.tool_calls || [];
  $("#agentTrace").innerHTML = trace.length
    ? trace.map((call, index) => `
      <div class="trace-item">
        <div class="trace-head">#${index + 1} ${escapeHtml(call.name || "tool")} <span class="muted">step ${call.step || "-"}</span></div>
        <pre>${escapeHtml(JSON.stringify(call.arguments || {}, null, 2))}</pre>
        <pre>${escapeHtml(JSON.stringify(call.result || {}, null, 2).slice(0, 8000))}</pre>
      </div>`).join("")
    : `<div class="empty-cell">本次没有工具调用。</div>`;
}

async function generateReport() {
  if (!state.data) {
    showToast("请先体检一个工程。", true);
    return;
  }
  const format = $("#reportFormat").value;
  setBusy($("#reportBtn"), true, "生成中…");
  setStatus("生成报告", "busy");
  try {
    const result = await api("/api/review", { project: state.project, format });
    state.report = result;
    $("#reportPlaceholder").classList.add("hidden");
    $("#reportResult").classList.remove("hidden");
    const frame = $("#reportFrame");
    const text = $("#reportText");
    if (result.format === "html") {
      frame.classList.remove("hidden");
      text.classList.add("hidden");
      frame.srcdoc = result.content;
    } else {
      frame.classList.add("hidden");
      text.classList.remove("hidden");
      text.textContent = result.content;
    }
    $("#downloadBtn").disabled = false;
    setStatus("报告已生成", "ok");
  } catch (error) {
    setStatus("报告生成失败", "error");
    showToast(error.message, true);
  } finally {
    setBusy($("#reportBtn"), false);
  }
}

function downloadReport() {
  if (!state.report) return;
  const types = {
    html: "text/html;charset=utf-8",
    markdown: "text/markdown;charset=utf-8",
    json: "application/json;charset=utf-8",
  };
  const blob = new Blob([state.report.content], { type: types[state.report.format] || "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = state.report.name || "boardlens-report.txt";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

async function runJlcDrc() {
  const button = $("#jlcDrcBtn");
  const box = $("#jlcDrcResult");
  setBusy(button, true, "运行中…");
  box.className = "muted";
  box.textContent = "正在打开嘉立创EDA 并运行官方 DRC，大约 10–20 秒…";
  setStatus("运行嘉立创 DRC", "busy");
  try {
    const result = await api("/api/jlc/drc", { project: state.project });
    const drc = result.drc || {};
    const counts = Object.entries(drc.counts || {})
      .map(([name, value]) => `<span>${escapeHtml(name)} ${value}</span>`)
      .join("");
    const items = (drc.violations || [])
      .slice(0, 8)
      .map((item) => `<li>${escapeHtml(item.type || item.rule)} · ${escapeHtml(item.obj_type || "")} ${escapeHtml(item.explanation || "")}</li>`)
      .join("");
    box.className = "";
    box.innerHTML = `
      <div><strong>${escapeHtml(drc.state || "unknown")}</strong> · 共 ${drc.total || 0} 条 · PCB ${escapeHtml((drc.pcb || {}).name || "")}</div>
      <div class="jlc-count">${counts}</div>
      ${items ? `<ul class="jlc-list">${items}</ul>` : ""}
      ${drc.total > 8 ? `<div class="muted">仅显示前 8 条，完整结果见 CLI --json。</div>` : ""}
    `;
    setStatus(`官方 DRC：${drc.state || "完成"}`, drc.state === "failed" ? "error" : "ok");
  } catch (error) {
    box.className = "muted";
    box.textContent = `官方 DRC 失败：${error.message}`;
    setStatus("官方 DRC 失败", "error");
    showToast(error.message, true);
  } finally {
    setBusy(button, false);
  }
}

function switchTab(name) {
  $$(".nav button").forEach((button) => button.classList.toggle("active", button.dataset.tab === name));
  $$(".tab-panel").forEach((panel) => panel.classList.toggle("hidden", panel.dataset.panel !== name));
  if (name === "issues") renderIssues();
  if (name === "bom") renderBom();
}

function bindEvents() {
  $("#scanBtn").addEventListener("click", scanProject);
  $("#refreshBtn").addEventListener("click", scanProject);
  $("#demoBtn").addEventListener("click", () => {
    if (state.meta && state.meta.demo_project) {
      $("#project").value = state.meta.demo_project;
      scanProject();
    }
  });
  $("#emptyDemoBtn").addEventListener("click", () => {
    if (state.meta && state.meta.demo_project) {
      $("#project").value = state.meta.demo_project;
      scanProject();
    }
  });
  $("#project").addEventListener("keydown", (event) => {
    if (event.key === "Enter") scanProject();
  });
  $$(".nav button").forEach((button) => {
    button.addEventListener("click", () => switchTab(button.dataset.tab));
  });
  $("#diffBtn").addEventListener("click", runDiff);
  $("#workflowCards").addEventListener("click", (event) => {
    const card = event.target.closest("[data-workflow]");
    if (card) selectWorkflow(card.dataset.workflow, true);
  });
  $("#agentWorkflow").addEventListener("change", (event) => selectWorkflow(event.target.value));
  $("#agentBtn").addEventListener("click", runAgent);
  $("#agentQuestion").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) runAgent();
  });
  $("#agentModel").addEventListener("input", () => {
    $("#agentModel").dataset.auto = "false";
  });
  $("#provider").addEventListener("change", () => syncProvider($("#provider").value));
  $("#agentProvider").addEventListener("change", () => syncProvider($("#agentProvider").value));
  $$("#issueFilters button").forEach((button) => {
    button.addEventListener("click", () => {
      state.issueFilter = button.dataset.filter;
      $$("#issueFilters button").forEach((item) => item.classList.toggle("active", item === button));
      renderIssues();
    });
  });
  $("#reportBtn").addEventListener("click", generateReport);
  $("#downloadBtn").addEventListener("click", downloadReport);
  $("#jlcDrcBtn").addEventListener("click", runJlcDrc);
}

async function init() {
  bindEvents();
  setStatus("连接本机服务", "busy");
  try {
    const meta = await api("/api/state");
    state.meta = meta;
    $("#versionText").textContent = "v" + meta.version;
    renderProviderOptions(meta);
    renderWorkflowOptions(meta);
    selectWorkflow("triage", false);
    const requestedTab = new URLSearchParams(window.location.search).get("tab");
    if (requestedTab && $$(".nav button").some((button) => button.dataset.tab === requestedTab)) {
      switchTab(requestedTab);
    }
    if (meta.default_project) {
      $("#project").value = meta.default_project;
      await scanProject();
    } else {
      showEmpty();
      setStatus("就绪", "ok");
    }
  } catch (error) {
    setStatus("无法连接服务", "error");
    showToast(`无法连接 BoardLens Studio：${error.message}`, true);
  }
}

document.addEventListener("DOMContentLoaded", init);

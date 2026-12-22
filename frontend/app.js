(() => {
  "use strict";

  const state = {
    examples: [],
    activeExampleId: null,
    activeFilter: "all",
    mockMode: "response",
    searchQuery: "",
    diffData: null,
    checkedMigrations: new Set(),
    isRunning: false,
  };

  const els = {
    examplesList: document.getElementById("examples-list"),
    formatSelect: document.getElementById("format-select"),
    btnSwap: document.getElementById("btn-swap"),
    btnRunDiff: document.getElementById("btn-run-diff"),
    editorOld: document.getElementById("editor-old"),
    editorNew: document.getElementById("editor-new"),
    paneOld: document.getElementById("pane-old"),
    paneNew: document.getElementById("pane-new"),
    oldLines: document.getElementById("old-lines"),
    newLines: document.getElementById("new-lines"),
    fileOld: document.getElementById("file-old"),
    fileNew: document.getElementById("file-new"),
    btnClearOld: document.getElementById("btn-clear-old"),
    btnClearNew: document.getElementById("btn-clear-new"),
    errorBanner: document.getElementById("error-banner"),
    errorTitle: document.getElementById("error-title"),
    errorDetail: document.getElementById("error-detail"),
    btnDismissError: document.getElementById("btn-dismiss-error"),
    riskBadge: document.getElementById("risk-badge"),
    riskScore: document.getElementById("risk-score"),
    countBreaking: document.getElementById("count-breaking"),
    countWarning: document.getElementById("count-warning"),
    countSafe: document.getElementById("count-safe"),
    semverBadge: document.getElementById("semver-badge"),
    changesContainer: document.getElementById("changes-container"),
    migrationContainer: document.getElementById("migration-container"),
    checklistDone: document.getElementById("checklist-done"),
    checklistTotal: document.getElementById("checklist-total"),
    btnToggleAllMigrations: document.getElementById("btn-toggle-all-migrations"),
    changeSearch: document.getElementById("change-search"),
    mockEndpointSelect: document.getElementById("mock-endpoint-select"),
    mockModeTabs: Array.from(document.querySelectorAll(".mock-mode-tab")),
    mockContainer: document.getElementById("mock-container"),
    btnCopyMock: document.getElementById("btn-copy-mock"),
    btnExportMd: document.getElementById("btn-export-md"),
    btnCopyMd: document.getElementById("btn-copy-md"),
    btnExportJson: document.getElementById("btn-export-json"),
    filterTabs: Array.from(document.querySelectorAll(".filter-tab")),
  };

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function updateLineCount(textarea, labelEl) {
    const text = textarea.value;
    const count = text ? text.split(/\r?\n/).length : 0;
    labelEl.textContent = `${count} 行`;
  }

  function clearActiveExamplePill() {
    state.activeExampleId = null;
    els.examplesList.querySelectorAll(".example-pill").forEach((btn) => {
      btn.classList.remove("active");
    });
  }

  function clearError() {
    els.errorBanner.classList.add("hidden");
    els.paneOld.classList.remove("has-error");
    els.paneNew.classList.remove("has-error");
  }

  function focusEditorLine(textarea, lineNum) {
    if (!lineNum || lineNum < 1) return;
    const lines = textarea.value.split(/\r?\n/);
    let offset = 0;
    for (let i = 0; i < Math.min(lineNum - 1, lines.length); i += 1) {
      offset += lines[i].length + 1;
    }
    const lineLen = (lines[lineNum - 1] || "").length;
    textarea.focus();
    textarea.setSelectionRange(offset, offset + lineLen);
  }

  function showError(errPayload) {
    const side = (errPayload.side || "").toLowerCase();
    const line = errPayload.line;
    const col = errPayload.column;
    const field = errPayload.field;

    const locParts = [];
    if (side) locParts.push(`位置: ${side.toUpperCase()}`);
    if (line) locParts.push(`第 ${line} 行`);
    if (col) locParts.push(`第 ${col} 列`);
    if (field) locParts.push(`字段: ${field}`);

    els.errorTitle.textContent = locParts.length
      ? `契约解析失败 (${locParts.join(" · ")})`
      : "契约解析失败";
    els.errorDetail.textContent = errPayload.error || "未知解析错误，请检查输入语法。";
    els.errorBanner.classList.remove("hidden");

    els.paneOld.classList.toggle("has-error", side === "old");
    els.paneNew.classList.toggle("has-error", side === "new");

    if (side === "old" && line) {
      focusEditorLine(els.editorOld, line);
    } else if (side === "new" && line) {
      focusEditorLine(els.editorNew, line);
    }
  }

  function renderLoadingSkeletons() {
    const skeletonHtml = `
      <div class="skeleton-list" aria-label="正在分析契约差异">
        <div class="skeleton-row"></div>
        <div class="skeleton-row"></div>
        <div class="skeleton-row"></div>
      </div>
    `;
    els.changesContainer.innerHTML = skeletonHtml;
    els.migrationContainer.innerHTML = skeletonHtml;
    els.mockContainer.innerHTML = skeletonHtml;
  }

  function resetResultsUI() {
    els.countBreaking.textContent = "0";
    els.countWarning.textContent = "0";
    els.countSafe.textContent = "0";
    els.semverBadge.textContent = "--";
    els.riskBadge.classList.remove("risk-low", "risk-medium", "risk-high");
    els.riskBadge.classList.add("risk-idle");
    const riskLabelEl = els.riskBadge.querySelector(".risk-label");
    if (riskLabelEl) riskLabelEl.textContent = "等待对比";
    els.riskScore.textContent = "--";
    els.btnExportMd.disabled = true;
    els.btnCopyMd.disabled = true;
    els.btnExportJson.disabled = true;
    els.mockEndpointSelect.innerHTML = `<option value="">-- 无端点 --</option>`;
    els.mockEndpointSelect.disabled = true;
    els.btnCopyMock.disabled = true;
    state.mockMode = "response";
    els.mockModeTabs.forEach((tab) => {
      const mode = tab.getAttribute("data-mock-mode");
      const active = mode === "response";
      tab.classList.toggle("active", active);
      tab.setAttribute("aria-selected", String(active));
      if (mode === "request") tab.disabled = true;
    });
    els.checklistDone.textContent = "0";
    els.checklistTotal.textContent = "0";
    if (els.btnToggleAllMigrations) {
      els.btnToggleAllMigrations.disabled = true;
      els.btnToggleAllMigrations.textContent = "全部勾选";
    }
    updateFilterTabLabels(null);
  }

  function updateFilterTabLabels(summary) {
    const labels = {
      all: "全部",
      breaking: "Breaking",
      warning: "Warning",
      safe: "Safe",
    };
    const total = summary
      ? (summary.breaking ?? 0) + (summary.warning ?? 0) + (summary.safe ?? 0)
      : null;
    els.filterTabs.forEach((tab) => {
      const key = tab.getAttribute("data-filter") || "all";
      const base = labels[key] || key;
      if (!summary) {
        tab.textContent = base;
      } else {
        const count = key === "all" ? total : (summary[key] ?? 0);
        tab.textContent = `${base} (${count})`;
      }
    });
  }

  function updateHeaderTelemetry(data) {
    const { risk_score: score, risk_level: level, summary, recommended_semver: semver } = data;
    els.countBreaking.textContent = String(summary.breaking ?? 0);
    els.countWarning.textContent = String(summary.warning ?? 0);
    els.countSafe.textContent = String(summary.safe ?? 0);
    els.semverBadge.textContent = semver ? semver.toUpperCase() : "--";

    els.riskBadge.classList.remove("risk-idle", "risk-low", "risk-medium", "risk-high");
    const riskLabelEl = els.riskBadge.querySelector(".risk-label");
    if (level === "high") {
      els.riskBadge.classList.add("risk-high");
      riskLabelEl.textContent = "高风险 · Breaking";
    } else if (level === "medium") {
      els.riskBadge.classList.add("risk-medium");
      riskLabelEl.textContent = "中风险 · 需复核";
    } else {
      els.riskBadge.classList.add("risk-low");
      riskLabelEl.textContent = "低风险 · 兼容演进";
    }
    els.riskScore.textContent = `${score}/100`;

    els.btnExportMd.disabled = false;
    els.btnCopyMd.disabled = false;
    els.btnExportJson.disabled = false;
    updateFilterTabLabels(summary);
  }

  function renderChanges() {
    if (!state.diffData) return;
    const allChanges = state.diffData.changes || [];
    const byLevel =
      state.activeFilter === "all"
        ? allChanges
        : allChanges.filter((c) => c.level === state.activeFilter);
    const q = state.searchQuery.trim().toLowerCase();
    const filtered = q
      ? byLevel.filter(
          (c) =>
            String(c.path || "").toLowerCase().includes(q) ||
            String(c.method || "").toLowerCase().includes(q) ||
            String(c.kind || "").toLowerCase().includes(q) ||
            String(c.detail || "").toLowerCase().includes(q)
        )
      : byLevel;

    if (filtered.length === 0) {
      const msg =
        allChanges.length === 0
          ? "两版契约语义完全一致，未检测到任何差异。"
          : q
            ? `没有匹配 "${state.searchQuery.trim()}" 的变更条目。`
            : `当前过滤等级 (${state.activeFilter.toUpperCase()}) 下无变更条目。`;
      els.changesContainer.innerHTML = `
        <div class="empty-state">
          <p class="empty-title">无匹配变更</p>
          <p class="empty-hint">${escapeHtml(msg)}</p>
        </div>
      `;
      return;
    }

    els.changesContainer.innerHTML = filtered
      .map(
        (ch, idx) => `
        <article class="change-row" style="--row-index: ${idx};">
          <div class="change-meta">
            <span class="level-tag level-${escapeHtml(ch.level)}">${escapeHtml(ch.level)}</span>
            <span class="method-tag mono">${escapeHtml(ch.method)}</span>
            <span class="path-tag mono">${escapeHtml(ch.path)}</span>
            <span class="kind-tag mono">${escapeHtml(ch.kind)}</span>
          </div>
          <p class="change-detail">${escapeHtml(ch.detail)}</p>
        </article>
      `
      )
      .join("");
  }

  function migrationItemKey(ch, idx) {
    return `${idx}:${ch.level}:${ch.method}:${ch.path}:${ch.kind}`;
  }

  function updateChecklistCounter(items) {
    const total = items.length;
    const done = items.filter((item, idx) =>
      state.checkedMigrations.has(migrationItemKey(item, idx))
    ).length;
    els.checklistTotal.textContent = String(total);
    els.checklistDone.textContent = String(done);
    if (els.btnToggleAllMigrations) {
      els.btnToggleAllMigrations.disabled = total === 0;
      els.btnToggleAllMigrations.textContent = total > 0 && done === total ? "全部取消" : "全部勾选";
    }
  }

  function renderMigrationChecklist() {
    if (!state.diffData) return;
    const actionable = (state.diffData.changes || []).filter(
      (c) => c.level === "breaking" || c.level === "warning"
    );

    updateChecklistCounter(actionable);

    if (actionable.length === 0) {
      els.migrationContainer.innerHTML = `
        <div class="empty-state">
          <p class="empty-title">无需破坏性迁移</p>
          <p class="empty-hint">本次变更无 Breaking 或 Warning 项，可按 Minor/Patch 版本直接平滑发布。</p>
        </div>
      `;
      return;
    }

    els.migrationContainer.innerHTML = actionable
      .map((ch, idx) => {
        const key = migrationItemKey(ch, idx);
        const checked = state.checkedMigrations.has(key);
        const mig = ch.migration || {};
        const semver = mig.semver_bump || (ch.level === "breaking" ? "major" : "minor");
        return `
          <label class="migration-row ${checked ? "completed" : ""}">
            <input
              type="checkbox"
              class="migration-check"
              data-mig-key="${escapeHtml(key)}"
              ${checked ? "checked" : ""}
            />
            <div class="migration-body">
              <div class="migration-head">
                <span class="migration-title">${escapeHtml(mig.title || ch.detail)}</span>
                <span class="semver-chip mono ${semver === "major" ? "semver-major" : ""}">
                  ${escapeHtml(semver)}
                </span>
              </div>
              <div class="migration-notes">
                <div><span class="migration-label">客户端改法：</span>${escapeHtml(mig.client_action || "-")}</div>
                <div><span class="migration-label">兼容策略：</span>${escapeHtml(mig.compat_strategy || "-")}</div>
              </div>
            </div>
          </label>
        `;
      })
      .join("");

    els.migrationContainer.querySelectorAll(".migration-check").forEach((box) => {
      box.addEventListener("change", (ev) => {
        const key = ev.target.getAttribute("data-mig-key");
        if (ev.target.checked) {
          state.checkedMigrations.add(key);
        } else {
          state.checkedMigrations.delete(key);
        }
        ev.target.closest(".migration-row").classList.toggle("completed", ev.target.checked);
        updateChecklistCounter(actionable);
      });
    });
  }

  function renderMockPreview() {
    if (!state.diffData || !state.diffData.mock) return;
    const mock = state.diffData.mock;
    const endpoints = mock.endpoints || {};
    const keys = Object.keys(endpoints);

    els.mockEndpointSelect.innerHTML = "";
    if (keys.length === 0) {
      els.mockEndpointSelect.innerHTML = `<option value="">-- 无可生成端点 --</option>`;
      els.mockEndpointSelect.disabled = true;
      els.btnCopyMock.disabled = true;
      els.mockContainer.innerHTML = `
        <div class="empty-state">
          <p class="empty-title">未发现 2xx 响应 Schema</p>
          <p class="empty-hint">新版文档中未包含可生成 JSON 示例的响应体定义。</p>
        </div>
      `;
      return;
    }

    keys.forEach((ep) => {
      const opt = document.createElement("option");
      opt.value = ep;
      opt.textContent = ep;
      els.mockEndpointSelect.appendChild(opt);
    });
    if (mock.primary_endpoint && endpoints[mock.primary_endpoint]) {
      els.mockEndpointSelect.value = mock.primary_endpoint;
    }
    els.mockEndpointSelect.disabled = false;
    els.btnCopyMock.disabled = false;
    drawSelectedMock();
  }

  function syncMockModeTabs(entry) {
    const hasReq = Boolean(entry && entry.request_sample !== undefined);
    if (!hasReq && state.mockMode === "request") {
      state.mockMode = "response";
    }
    els.mockModeTabs.forEach((tab) => {
      const mode = tab.getAttribute("data-mock-mode");
      if (mode === "request") {
        tab.disabled = !hasReq;
      }
      const isActive = mode === state.mockMode;
      tab.classList.toggle("active", isActive);
      tab.setAttribute("aria-selected", String(isActive));
    });
  }

  function drawSelectedMock() {
    if (!state.diffData || !state.diffData.mock) return;
    const ep = els.mockEndpointSelect.value;
    const entry = (state.diffData.mock.endpoints || {})[ep];
    if (!entry) return;
    syncMockModeTabs(entry);

    const isReq = state.mockMode === "request" && entry.request_sample !== undefined;
    const payload = isReq ? entry.request_sample : entry.body;
    const prettyJson = JSON.stringify(payload, null, 2);
    const mediaType = isReq
      ? entry.request_media_type || "application/json"
      : entry.media_type || "application/json";
    const metaRight = isReq
      ? `REQUEST · ${mediaType}`
      : `HTTP ${entry.status} · ${mediaType}`;

    let headersHtml = "";
    if (!isReq && entry.headers && Object.keys(entry.headers).length > 0) {
      headersHtml = `
        <div class="mock-headers-bar mono">
          <span class="mock-headers-label">Headers:</span>
          <span>${escapeHtml(JSON.stringify(entry.headers))}</span>
        </div>
      `;
    }

    els.mockContainer.innerHTML = `
      <div class="mock-meta-bar mono">
        <span>${escapeHtml(ep)}</span>
        <span>${escapeHtml(metaRight)}</span>
      </div>
      ${headersHtml}
      <pre class="mock-pre mono" id="mock-json-pre">${escapeHtml(prettyJson)}</pre>
    `;
  }

  async function runDiff() {
    if (state.isRunning) return;
    clearError();
    state.isRunning = true;
    els.btnRunDiff.disabled = true;
    renderLoadingSkeletons();

    try {
      const resp = await fetch("/api/diff", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          old: els.editorOld.value,
          new: els.editorNew.value,
          format: els.formatSelect.value,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        showError(data);
        state.diffData = null;
        state.checkedMigrations = new Set();
        resetResultsUI();
        els.changesContainer.innerHTML = `
          <div class="empty-state">
            <p class="empty-title">等待修复契约语法</p>
            <p class="empty-hint">请根据上方定位提示修正文档后重新点击开始对比。</p>
          </div>
        `;
        els.migrationContainer.innerHTML = els.changesContainer.innerHTML;
        els.mockContainer.innerHTML = els.changesContainer.innerHTML;
        return;
      }

      state.diffData = data;
      state.checkedMigrations = new Set();
      updateHeaderTelemetry(data);
      renderChanges();
      renderMigrationChecklist();
      renderMockPreview();
    } catch (err) {
      state.diffData = null;
      state.checkedMigrations = new Set();
      resetResultsUI();
      showError({ error: `网络或服务请求失败: ${err.message}` });
      const errHtml = `
        <div class="empty-state">
          <p class="empty-title">请求未完成</p>
          <p class="empty-hint">请检查本地服务状态后重试。</p>
        </div>
      `;
      els.changesContainer.innerHTML = errHtml;
      els.migrationContainer.innerHTML = errHtml;
      els.mockContainer.innerHTML = errHtml;
    } finally {
      state.isRunning = false;
      els.btnRunDiff.disabled = false;
    }
  }

  function buildMarkdownReport() {
    const d = state.diffData;
    if (!d) return "";
    const lines = [
      `# ContractDiff OpenAPI 契约审查报告`,
      ``,
      `- **风险评分**: \`${d.risk_score}/100\` (${String(d.risk_level || "").toUpperCase()})`,
      `- **推荐 SemVer 升级**: \`${String(d.recommended_semver || "none").toUpperCase()}\``,
      `- **变更统计**: Breaking \`${d.summary.breaking}\` · Warning \`${d.summary.warning}\` · Safe \`${d.summary.safe}\``,
      ``,
      `## 语义变更明细`,
      ``,
    ];

    if (!d.changes.length) {
      lines.push(`未检测到契约差异。`);
    } else {
      const byEp = new Map();
      d.changes.forEach((ch) => {
        const key = `${ch.method} ${ch.path}`;
        if (!byEp.has(key)) byEp.set(key, { breaking: 0, warning: 0, safe: 0 });
        const stats = byEp.get(key);
        stats[ch.level] = (stats[ch.level] || 0) + 1;
      });
      lines.push(
        `| 端点 / 范围 | Breaking | Warning | Safe |`,
        `| :--- | :---: | :---: | :---: |`
      );
      byEp.forEach((stats, ep) => {
        lines.push(`| \`${ep}\` | ${stats.breaking} | ${stats.warning} | ${stats.safe} |`);
      });
      lines.push(``);
      d.changes.forEach((ch) => {
        lines.push(`- **[${ch.level.toUpperCase()}]** \`${ch.method} ${ch.path}\` (${ch.kind}) — ${ch.detail}`);
      });
    }

    const actionable = d.changes.filter((c) => c.level === "breaking" || c.level === "warning");
    if (actionable.length) {
      lines.push(``, `## 迁移检查表 (Migration Checklist)`, ``);
      actionable.forEach((ch, idx) => {
        const key = migrationItemKey(ch, idx);
        const mark = state.checkedMigrations.has(key) ? "x" : " ";
        const mig = ch.migration || {};
        lines.push(`- [${mark}] **${mig.title || ch.detail}** (\`${mig.semver_bump || "major"}\`)`);
        if (mig.client_action) lines.push(`  - 客户端改法: ${mig.client_action}`);
        if (mig.compat_strategy) lines.push(`  - 兼容策略: ${mig.compat_strategy}`);
      });
    }

    if (d.mock && d.mock.primary_endpoint) {
      lines.push(
        ``,
        `## 新版 Mock 响应示例 (\`${d.mock.primary_endpoint}\`)`,
        ``,
        "```json",
        JSON.stringify(d.mock.sample, null, 2),
        "```"
      );
    }

    return lines.join("\n");
  }

  function downloadFile(filename, content, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  async function copyWithFeedback(buttonEl, text, originalLabel) {
    let copied = false;
    let lastErr = null;
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      try {
        await navigator.clipboard.writeText(text);
        copied = true;
      } catch (err) {
        lastErr = err;
      }
    }
    if (!copied) {
      try {
        const helper = document.createElement("textarea");
        helper.value = text;
        helper.setAttribute("readonly", "");
        helper.style.position = "fixed";
        helper.style.opacity = "0";
        document.body.appendChild(helper);
        helper.select();
        copied = document.execCommand("copy");
        helper.remove();
      } catch (err) {
        lastErr = err;
      }
    }
    if (copied) {
      const span = buttonEl.querySelector("span");
      if (span) {
        span.textContent = "已复制";
        setTimeout(() => {
          span.textContent = originalLabel;
        }, 1600);
      }
    } else {
      showError({
        error: `剪贴板写入失败，请手动复制或使用导出功能 (${lastErr ? lastErr.message : "unsupported"})`,
      });
    }
  }

  function loadExample(example, autoRun = true) {
    state.activeExampleId = example.id;
    els.editorOld.value = example.old;
    els.editorNew.value = example.new;
    els.formatSelect.value = example.format || "auto";
    updateLineCount(els.editorOld, els.oldLines);
    updateLineCount(els.editorNew, els.newLines);
    clearError();

    els.examplesList.querySelectorAll(".example-pill").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-example-id") === example.id);
    });

    if (autoRun) {
      runDiff();
    }
  }

  async function initExamples() {
    try {
      const resp = await fetch("/api/examples");
      const data = await resp.json();
      state.examples = data.examples || [];
      els.examplesList.innerHTML = "";
      state.examples.forEach((ex) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "example-pill";
        btn.setAttribute("data-example-id", ex.id);
        btn.title = ex.description || ex.title;
        btn.innerHTML = `
          <span>${escapeHtml(ex.title)}</span>
          <span class="example-pill-fmt">${escapeHtml(ex.format || "yaml")}</span>
        `;
        btn.addEventListener("click", () => loadExample(ex, true));
        els.examplesList.appendChild(btn);
      });

      if (state.examples.length > 0) {
        loadExample(state.examples[0], true);
      }
    } catch (err) {
      showError({ error: `加载内置示例失败: ${err.message}` });
    }
  }

  function bindFileUpload(inputEl, targetTextarea, lineLabel) {
    inputEl.addEventListener("change", (ev) => {
      const file = ev.target.files && ev.target.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        targetTextarea.value = String(reader.result || "");
        updateLineCount(targetTextarea, lineLabel);
        clearActiveExamplePill();
        clearError();
      };
      reader.readAsText(file, "utf-8");
      ev.target.value = "";
    });
  }

  // Wire up events
  els.editorOld.addEventListener("input", () => {
    updateLineCount(els.editorOld, els.oldLines);
    clearActiveExamplePill();
  });
  els.editorNew.addEventListener("input", () => {
    updateLineCount(els.editorNew, els.newLines);
    clearActiveExamplePill();
  });

  bindFileUpload(els.fileOld, els.editorOld, els.oldLines);
  bindFileUpload(els.fileNew, els.editorNew, els.newLines);

  els.btnClearOld.addEventListener("click", () => {
    els.editorOld.value = "";
    updateLineCount(els.editorOld, els.oldLines);
    clearActiveExamplePill();
    clearError();
  });

  els.btnClearNew.addEventListener("click", () => {
    els.editorNew.value = "";
    updateLineCount(els.editorNew, els.newLines);
    clearActiveExamplePill();
    clearError();
  });

  els.btnSwap.addEventListener("click", () => {
    const tmp = els.editorOld.value;
    els.editorOld.value = els.editorNew.value;
    els.editorNew.value = tmp;
    updateLineCount(els.editorOld, els.oldLines);
    updateLineCount(els.editorNew, els.newLines);
    if (els.editorOld.value.trim() && els.editorNew.value.trim()) {
      runDiff();
    }
  });

  els.btnRunDiff.addEventListener("click", runDiff);
  els.btnDismissError.addEventListener("click", clearError);

  document.addEventListener("keydown", (ev) => {
    if ((ev.ctrlKey || ev.metaKey) && ev.key === "Enter") {
      ev.preventDefault();
      runDiff();
    }
  });

  els.filterTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      state.activeFilter = tab.getAttribute("data-filter") || "all";
      els.filterTabs.forEach((t) => {
        const isActive = t === tab;
        t.classList.toggle("active", isActive);
        t.setAttribute("aria-selected", String(isActive));
      });
      renderChanges();
    });
  });

  if (els.changeSearch) {
    els.changeSearch.addEventListener("input", (ev) => {
      state.searchQuery = ev.target.value || "";
      renderChanges();
    });
  }

  if (els.btnToggleAllMigrations) {
    els.btnToggleAllMigrations.addEventListener("click", () => {
      if (!state.diffData) return;
      const actionable = (state.diffData.changes || []).filter(
        (c) => c.level === "breaking" || c.level === "warning"
      );
      if (!actionable.length) return;
      const allChecked = actionable.every((item, idx) =>
        state.checkedMigrations.has(migrationItemKey(item, idx))
      );
      if (allChecked) {
        state.checkedMigrations.clear();
      } else {
        actionable.forEach((item, idx) => {
          state.checkedMigrations.add(migrationItemKey(item, idx));
        });
      }
      renderMigrationChecklist();
    });
  }

  els.mockEndpointSelect.addEventListener("change", drawSelectedMock);

  els.mockModeTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      if (tab.disabled) return;
      state.mockMode = tab.getAttribute("data-mock-mode") || "response";
      drawSelectedMock();
    });
  });

  els.btnCopyMock.addEventListener("click", () => {
    const ep = els.mockEndpointSelect.value;
    const entry = state.diffData && state.diffData.mock && state.diffData.mock.endpoints[ep];
    if (!entry) return;
    const payload =
      state.mockMode === "request" && entry.request_sample !== undefined
        ? entry.request_sample
        : entry.body;
    copyWithFeedback(els.btnCopyMock, JSON.stringify(payload, null, 2), "复制 JSON");
  });

  els.btnExportMd.addEventListener("click", () => {
    if (!state.diffData) return;
    downloadFile("contractdiff-report.md", buildMarkdownReport(), "text/markdown;charset=utf-8");
  });

  els.btnCopyMd.addEventListener("click", () => {
    if (!state.diffData) return;
    copyWithFeedback(els.btnCopyMd, buildMarkdownReport(), "复制 PR 报告");
  });

  els.btnExportJson.addEventListener("click", () => {
    if (!state.diffData) return;
    downloadFile(
      "contractdiff-report.json",
      JSON.stringify(state.diffData, null, 2),
      "application/json;charset=utf-8"
    );
  });

  initExamples();
})();

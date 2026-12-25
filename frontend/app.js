(() => {
  "use strict";

  const VALID_VIEWS = new Set(["overview", "workspace", "results"]);
  const VALID_RESULT_TABS = new Set(["changes", "migration", "mock"]);

  const state = {
    activeView: "overview",
    activeResultTab: "changes",
    examples: [],
    activeExampleId: null,
    activeFilter: "all",
    mockMode: "response",
    searchQuery: "",
    diffData: null,
    checkedMigrations: new Set(),
    isRunning: false,
    isDirty: false,
  };

  const els = {
    // Navigation & shell
    views: Array.from(document.querySelectorAll(".view[data-view]")),
    navTabs: Array.from(document.querySelectorAll(".nav-tab[data-nav-view]")),
    navResultsBadge: document.getElementById("nav-results-badge"),
    headerVerdictChip: document.getElementById("header-verdict-chip"),
    headerVerdictText: document.getElementById("header-verdict-text"),
    headerVerdictScore: document.getElementById("header-verdict-score"),
    headerCtaLink: document.getElementById("header-cta-link"),

    // Overview
    overviewExamplesList: document.getElementById("overview-examples-list"),
    overviewVerdictCard: document.getElementById("overview-verdict-card"),
    overviewSpecTitle: document.getElementById("overview-spec-title"),
    overviewSpecMeta: document.getElementById("overview-spec-meta"),
    overviewRiskBadge: document.getElementById("overview-risk-badge"),
    overviewRiskLabel: document.getElementById("overview-risk-label"),
    overviewRiskScore: document.getElementById("overview-risk-score"),
    overviewSemver: document.getElementById("overview-semver"),
    overviewRiskMeterFill: document.getElementById("overview-risk-meter-fill"),
    overviewVerdictSummary: document.getElementById("overview-verdict-summary"),
    overviewCountBreaking: document.getElementById("overview-count-breaking"),
    overviewCountWarning: document.getElementById("overview-count-warning"),
    overviewCountSafe: document.getElementById("overview-count-safe"),
    overviewTopChanges: document.getElementById("overview-top-changes"),

    // Workspace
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
    workspaceStatus: document.getElementById("workspace-status"),
    workspaceGotoResults: document.getElementById("workspace-goto-results"),

    // Results header & subnav
    resultsSpecTitle: document.getElementById("results-spec-title"),
    resultsImpactMeta: document.getElementById("results-impact-meta"),
    resultsCopyAlert: document.getElementById("results-copy-alert"),
    riskBadge: document.getElementById("risk-badge"),
    riskScore: document.getElementById("risk-score"),
    countBreaking: document.getElementById("count-breaking"),
    countWarning: document.getElementById("count-warning"),
    countSafe: document.getElementById("count-safe"),
    semverBadge: document.getElementById("semver-badge"),
    btnExportMd: document.getElementById("btn-export-md"),
    btnCopyMd: document.getElementById("btn-copy-md"),
    btnExportJson: document.getElementById("btn-export-json"),
    resultSubnavTabs: Array.from(document.querySelectorAll(".subnav-tab[data-result-tab]")),
    resultPanels: {
      changes: document.getElementById("panel-changes"),
      migration: document.getElementById("panel-migration"),
      mock: document.getElementById("panel-mock"),
    },
    tabCountChanges: document.getElementById("tab-count-changes"),
    tabCountMigration: document.getElementById("tab-count-migration"),
    tabCountMock: document.getElementById("tab-count-mock"),

    // Results panels
    endpointImpactStrip: document.getElementById("endpoint-impact-strip"),
    changesContainer: document.getElementById("changes-container"),
    changeFilterTabs: Array.from(document.querySelectorAll(".change-filter-tab")),
    changeSearch: document.getElementById("change-search"),
    nextMigrationLabel: document.getElementById("next-migration-label"),

    migrationContainer: document.getElementById("migration-container"),
    checklistDone: document.getElementById("checklist-done"),
    checklistTotal: document.getElementById("checklist-total"),
    checklistProgressFill: document.getElementById("checklist-progress-fill"),
    btnToggleAllMigrations: document.getElementById("btn-toggle-all-migrations"),

    mockEndpointSelect: document.getElementById("mock-endpoint-select"),
    mockModeTabs: Array.from(document.querySelectorAll(".mock-mode-tab")),
    mockContainer: document.getElementById("mock-container"),
    btnCopyMock: document.getElementById("btn-copy-mock"),
  };

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function parseRouteFromHash() {
    const raw = (window.location.hash || "").replace(/^#/, "").trim().toLowerCase();
    if (!raw) return { view: "overview", resultTab: state.activeResultTab };
    const [viewPart, subPart] = raw.split("/");
    const view = VALID_VIEWS.has(viewPart) ? viewPart : "overview";
    const resultTab =
      view === "results" && VALID_RESULT_TABS.has(subPart)
        ? subPart
        : state.activeResultTab;
    return { view, resultTab };
  }

  function updateHeaderCta() {
    const link = els.headerCtaLink;
    if (!link) return;
    const span = link.querySelector("span");
    if (state.activeView === "workspace") {
      link.setAttribute("href", "#results");
      link.setAttribute("data-goto-view", "results");
      if (span) span.textContent = "查看结果";
    } else {
      link.setAttribute("href", "#workspace");
      link.setAttribute("data-goto-view", "workspace");
      if (span) span.textContent = "编辑契约";
    }
  }

  function applyResultTab(tabName) {
    const nextTab = VALID_RESULT_TABS.has(tabName) ? tabName : "changes";
    state.activeResultTab = nextTab;

    els.resultSubnavTabs.forEach((btn) => {
      const isActive = btn.getAttribute("data-result-tab") === nextTab;
      btn.classList.toggle("active", isActive);
      btn.setAttribute("aria-selected", String(isActive));
    });

    Object.entries(els.resultPanels).forEach(([key, panel]) => {
      if (!panel) return;
      const isActive = key === nextTab;
      panel.classList.toggle("active", isActive);
      panel.hidden = !isActive;
    });
  }

  function navigateTo(viewName, options = {}) {
    const view = VALID_VIEWS.has(viewName) ? viewName : "overview";
    const resultTab = options.resultTab || state.activeResultTab;
    const updateHash = options.updateHash !== false;
    state.activeView = view;

    els.views.forEach((sec) => {
      const isActive = sec.getAttribute("data-view") === view;
      sec.classList.toggle("active", isActive);
      sec.hidden = !isActive;
    });

    els.navTabs.forEach((tab) => {
      const isActive = tab.getAttribute("data-nav-view") === view;
      tab.classList.toggle("active", isActive);
      if (isActive) {
        tab.setAttribute("aria-current", "page");
      } else {
        tab.removeAttribute("aria-current");
      }
    });

    if (view === "results") {
      applyResultTab(resultTab);
    }

    updateHeaderCta();

    if (updateHash) {
      const targetHash =
        view === "results" && resultTab !== "changes"
          ? `#results/${resultTab}`
          : `#${view}`;
      if (window.location.hash !== targetHash) {
        window.location.hash = targetHash;
      }
    }

    if (options.scrollTop !== false) {
      window.scrollTo({ top: 0, behavior: "auto" });
    }
  }

  function updateLineCount(textarea, labelEl) {
    const text = textarea.value;
    const count = text ? text.split(/\r?\n/).length : 0;
    labelEl.textContent = `${count} 行`;
  }

  function extractSpecInfo(text) {
    if (!text) return { title: "", version: "" };
    const titleMatch = text.match(/["']?title["']?\s*:\s*["']?([^"'\n,}]+)["']?/);
    const versionMatch = text.match(/["']?version["']?\s*:\s*["']?([^"'\n,}]+)["']?/);
    return {
      title: titleMatch ? titleMatch[1].trim() : "",
      version: versionMatch ? versionMatch[1].trim() : "",
    };
  }

  function getActiveSpecLabels() {
    const activeEx = state.examples.find((ex) => ex.id === state.activeExampleId);
    const oldInfo = extractSpecInfo(els.editorOld.value);
    const newInfo = extractSpecInfo(els.editorNew.value);
    const title = activeEx
      ? activeEx.title
      : newInfo.title || oldInfo.title || "自定义契约对比";
    const meta =
      oldInfo.version && newInfo.version
        ? `${oldInfo.title || title} · v${oldInfo.version} → v${newInfo.version}`
        : activeEx
          ? activeEx.subtitle || String(activeEx.format || "auto").toUpperCase()
          : `${els.formatSelect.value.toUpperCase()} 自定义输入`;
    return { title, meta };
  }

  function clearActiveExamplePill() {
    state.activeExampleId = null;
    state.isDirty = true;
    els.examplesList.querySelectorAll(".example-pill").forEach((btn) => {
      btn.classList.remove("active");
    });
    els.overviewExamplesList.querySelectorAll(".scenario-item").forEach((btn) => {
      btn.classList.remove("active");
    });
    updateWorkspaceStatus();
  }

  function updateWorkspaceStatus() {
    if (!els.workspaceStatus) return;
    if (state.isRunning) {
      els.workspaceStatus.textContent = "正在本地解析并对比两版契约...";
      return;
    }
    if (state.isDirty) {
      els.workspaceStatus.textContent = "文档已修改，点击「开始对比」或按 Ctrl+Enter 更新审查结果。";
      return;
    }
    if (state.diffData) {
      const score = state.diffData.risk_score;
      const semver = String(state.diffData.recommended_semver || "none").toUpperCase();
      els.workspaceStatus.textContent = `最近对比已完成 · 风险评分 ${score}/100 · 建议 SemVer ${semver}`;
      return;
    }
    els.workspaceStatus.textContent = "准备就绪 · 点击「开始对比」生成语义差异、迁移清单与 Mock 示例。";
  }

  function clearError() {
    els.errorBanner.classList.add("hidden");
    els.paneOld.classList.remove("has-error");
    els.paneNew.classList.remove("has-error");
    if (els.resultsCopyAlert) {
      els.resultsCopyAlert.classList.add("hidden");
      els.resultsCopyAlert.textContent = "";
    }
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

  function showError(errPayload, opts = {}) {
    const side = (errPayload.side || "").toLowerCase();
    const line = errPayload.line;
    const col = errPayload.column;
    const field = errPayload.field;

    const locParts = [];
    if (side) locParts.push(`位置: ${side.toUpperCase()}`);
    if (line) locParts.push(`第 ${line} 行`);
    if (col) locParts.push(`第 ${col} 列`);
    if (field) locParts.push(`字段: ${field}`);

    const title = locParts.length
      ? `契约解析失败 (${locParts.join(" · ")})`
      : "契约解析失败";
    const detail = errPayload.error || "未知解析错误，请检查输入语法。";

    if (opts.inlineInResults && els.resultsCopyAlert) {
      els.resultsCopyAlert.textContent = `${title}: ${detail}`;
      els.resultsCopyAlert.classList.remove("hidden");
      return;
    }

    els.errorTitle.textContent = title;
    els.errorDetail.textContent = detail;
    els.errorBanner.classList.remove("hidden");

    els.paneOld.classList.toggle("has-error", side === "old");
    els.paneNew.classList.toggle("has-error", side === "new");

    if (opts.focus && state.activeView === "workspace") {
      if (side === "old" && line) {
        focusEditorLine(els.editorOld, line);
      } else if (side === "new" && line) {
        focusEditorLine(els.editorNew, line);
      }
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
    els.overviewTopChanges.innerHTML = `
      <div class="skeleton-row skeleton-compact"></div>
      <div class="skeleton-row skeleton-compact"></div>
    `;
  }

  function setRiskPillClass(el, level) {
    el.classList.remove("risk-idle", "risk-low", "risk-medium", "risk-high");
    if (level === "high") el.classList.add("risk-high");
    else if (level === "medium") el.classList.add("risk-medium");
    else if (level === "low") el.classList.add("risk-low");
    else el.classList.add("risk-idle");
  }

  function riskVerdictLabel(level, compact = false) {
    if (level === "high") return compact ? "高风险" : "高风险 · 建议阻断";
    if (level === "medium") return compact ? "中风险" : "中风险 · 需复核";
    if (level === "low") return compact ? "低风险" : "低风险 · 兼容演进";
    return "等待对比";
  }

  function resetResultsUI() {
    els.countBreaking.textContent = "0";
    els.countWarning.textContent = "0";
    els.countSafe.textContent = "0";
    els.semverBadge.textContent = "--";
    setRiskPillClass(els.riskBadge, "idle");
    const riskLabelEl = els.riskBadge.querySelector(".risk-label");
    if (riskLabelEl) riskLabelEl.textContent = "等待对比";
    els.riskScore.textContent = "--";

    // Header badge & chip
    els.navResultsBadge.classList.add("hidden");
    els.headerVerdictChip.classList.add("hidden");
    setRiskPillClass(els.headerVerdictChip, "idle");
    els.workspaceGotoResults.classList.add("hidden");

    // Overview verdict sheet
    els.overviewVerdictCard.classList.remove("verdict-low", "verdict-medium", "verdict-high");
    els.overviewVerdictCard.classList.add("verdict-idle");
    setRiskPillClass(els.overviewRiskBadge, "idle");
    els.overviewRiskLabel.textContent = "等待对比";
    els.overviewRiskScore.textContent = "--";
    els.overviewSemver.textContent = "--";
    els.overviewRiskMeterFill.style.transform = "scaleX(0)";
    els.overviewCountBreaking.textContent = "0";
    els.overviewCountWarning.textContent = "0";
    els.overviewCountSafe.textContent = "0";
    els.overviewVerdictSummary.textContent = "请前往工作台修正文档并重新运行对比。";
    els.overviewTopChanges.innerHTML = `<p class="signal-empty">暂无可用对比结果。</p>`;

    // Subnav counts
    els.tabCountChanges.textContent = "0";
    els.tabCountMigration.textContent = "0/0";
    els.tabCountMock.textContent = "0";
    if (els.resultsImpactMeta) {
      els.resultsImpactMeta.classList.add("hidden");
      els.resultsImpactMeta.textContent = "";
    }
    if (els.endpointImpactStrip) {
      els.endpointImpactStrip.classList.add("hidden");
      els.endpointImpactStrip.innerHTML = "";
    }

    // Export & mock buttons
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
    els.checklistProgressFill.style.transform = "scaleX(0)";
    if (els.btnToggleAllMigrations) {
      els.btnToggleAllMigrations.disabled = true;
      els.btnToggleAllMigrations.textContent = "全部勾选";
    }
    updateFilterTabLabels(null);
    updateWorkspaceStatus();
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
    els.changeFilterTabs.forEach((tab) => {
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

  function updateOverviewVerdict(data) {
    const {
      risk_score: score,
      risk_level: level,
      summary,
      recommended_semver: semver,
      changes = [],
    } = data;
    const { title, meta } = getActiveSpecLabels();
    const breaking = summary.breaking ?? 0;
    const warning = summary.warning ?? 0;
    const safe = summary.safe ?? 0;

    els.overviewSpecTitle.textContent = title;
    els.overviewSpecMeta.textContent = meta;

    els.overviewVerdictCard.classList.remove(
      "verdict-idle",
      "verdict-low",
      "verdict-medium",
      "verdict-high"
    );
    els.overviewVerdictCard.classList.add(`verdict-${level || "low"}`);

    setRiskPillClass(els.overviewRiskBadge, level);
    els.overviewRiskLabel.textContent = riskVerdictLabel(level, false);
    els.overviewRiskScore.textContent = String(score);
    els.overviewSemver.textContent = semver ? semver.toUpperCase() : "NONE";

    const clamped = Math.max(0, Math.min(100, Number(score) || 0));
    if (els.overviewVerdictCard.dataset.hydrated === "true") {
      els.overviewVerdictCard.classList.add("meter-animated");
    } else {
      els.overviewVerdictCard.classList.remove("meter-animated");
      els.overviewVerdictCard.dataset.hydrated = "true";
    }
    els.overviewRiskMeterFill.style.transform = `scaleX(${clamped / 100})`;

    els.overviewCountBreaking.textContent = String(breaking);
    els.overviewCountWarning.textContent = String(warning);
    els.overviewCountSafe.textContent = String(safe);

    const impact = data.impact || {};
    const epAffected = impact.endpoints_affected ?? 0;
    const epBreaking = impact.breaking_endpoints ?? 0;
    const renameCount = (impact.detected_renames || []).length;
    const impactSuffix =
      epAffected > 0
        ? ` 涉及 ${epAffected} 个端点（${epBreaking} 个阻断）${renameCount > 0 ? `，疑似 ${renameCount} 组字段重命名` : ""}。`
        : "";

    if (breaking > 0) {
      els.overviewVerdictSummary.textContent = `检测到 ${breaking} 项破坏性变更与 ${warning} 项告警，直接发布会导致现有调用方请求失败或解析报错。${impactSuffix}`;
    } else if (warning > 0) {
      els.overviewVerdictSummary.textContent = `无直接阻断项，但存在 ${warning} 项行为或约束告警，建议通知调用方复核后发版。${impactSuffix}`;
    } else {
      els.overviewVerdictSummary.textContent = `未发现破坏性变更，所有 ${safe} 项新增与放宽均向后兼容，可按 ${String(semver || "patch").toUpperCase()} 版本发布。${impactSuffix}`;
    }

    const priorityOrder = { breaking: 0, warning: 1, safe: 2 };
    const sorted = [...changes].sort(
      (a, b) => (priorityOrder[a.level] ?? 9) - (priorityOrder[b.level] ?? 9)
    );
    const top = sorted.slice(0, 3);
    if (!top.length) {
      els.overviewTopChanges.innerHTML = `<p class="signal-empty">两版契约语义完全一致，未检测到差异。</p>`;
    } else {
      els.overviewTopChanges.innerHTML = top
        .map(
          (ch) => `
          <div class="signal-row">
            <div class="signal-head">
              <span class="level-tag level-${escapeHtml(ch.level)}">${escapeHtml(ch.level)}</span>
              <span class="signal-endpoint mono">${escapeHtml(ch.method)} ${escapeHtml(ch.path)}</span>
            </div>
            <p class="signal-detail">${escapeHtml(ch.detail)}</p>
          </div>
        `
        )
        .join("");
    }
  }

  function updateHeaderTelemetry(data) {
    const {
      risk_score: score,
      risk_level: level,
      summary,
      recommended_semver: semver,
      mock,
    } = data;
    const breaking = summary.breaking ?? 0;
    const warning = summary.warning ?? 0;
    const safe = summary.safe ?? 0;
    const total = breaking + warning + safe;
    const { title, meta } = getActiveSpecLabels();

    const impact = data.impact || {};
    const epAffected = impact.endpoints_affected ?? 0;
    const epBreaking = impact.breaking_endpoints ?? 0;
    const renameCount = (impact.detected_renames || []).length;
    els.resultsSpecTitle.innerHTML = `${escapeHtml(title)} <span class="results-spec-sep">·</span> <span class="mono results-spec-meta">${escapeHtml(meta)}</span>`;
    if (els.resultsImpactMeta) {
      if (epAffected > 0) {
        const parts = [`影响 ${epAffected} 个端点`];
        if (epBreaking > 0) parts.push(`${epBreaking} 个阻断`);
        if (renameCount > 0) parts.push(`${renameCount} 组疑似重命名`);
        els.resultsImpactMeta.textContent = parts.join(" · ");
        els.resultsImpactMeta.classList.remove("hidden");
      } else {
        els.resultsImpactMeta.textContent = "";
        els.resultsImpactMeta.classList.add("hidden");
      }
    }
    els.countBreaking.textContent = String(breaking);
    els.countWarning.textContent = String(warning);
    els.countSafe.textContent = String(safe);
    els.semverBadge.textContent = semver ? semver.toUpperCase() : "--";

    setRiskPillClass(els.riskBadge, level);
    const riskLabelEl = els.riskBadge.querySelector(".risk-label");
    if (riskLabelEl) riskLabelEl.textContent = riskVerdictLabel(level, false);
    els.riskScore.textContent = `${score}/100`;

    // Global nav badge & header chip
    if (breaking > 0) {
      els.navResultsBadge.textContent = String(breaking);
      els.navResultsBadge.className = "nav-count mono nav-count-danger";
    } else if (warning > 0) {
      els.navResultsBadge.textContent = String(warning);
      els.navResultsBadge.className = "nav-count mono nav-count-warn";
    } else {
      els.navResultsBadge.textContent = String(total);
      els.navResultsBadge.className = "nav-count mono nav-count-safe";
    }

    setRiskPillClass(els.headerVerdictChip, level);
    els.headerVerdictChip.classList.remove("hidden");
    els.headerVerdictText.textContent = riskVerdictLabel(level, true);
    els.headerVerdictScore.textContent = `${score}`;

    els.workspaceGotoResults.classList.remove("hidden");

    // Subnav counts
    els.tabCountChanges.textContent = String(total);
    const endpointCount = Object.keys((mock && mock.endpoints) || {}).length;
    els.tabCountMock.textContent = String(endpointCount);

    els.btnExportMd.disabled = false;
    els.btnCopyMd.disabled = false;
    els.btnExportJson.disabled = false;
    updateFilterTabLabels(summary);
    updateOverviewVerdict(data);
    updateWorkspaceStatus();
  }

  function setChangeFilter(filterKey) {
    state.activeFilter = filterKey || "all";
    els.changeFilterTabs.forEach((t) => {
      const isActive = (t.getAttribute("data-filter") || "all") === state.activeFilter;
      t.classList.toggle("active", isActive);
      t.setAttribute("aria-selected", String(isActive));
    });
    renderChanges();
  }

  function renderEndpointImpactStrip() {
    const strip = els.endpointImpactStrip;
    if (!strip) return;
    const endpoints = (state.diffData && state.diffData.impact && state.diffData.impact.endpoints) || [];
    if (endpoints.length === 0) {
      strip.classList.add("hidden");
      strip.innerHTML = "";
      return;
    }

    const activeQuery = state.searchQuery.trim().toLowerCase();
    const labelHtml = `<span class="impact-strip-label">受影响端点</span>`;
    const chipsHtml = endpoints
      .map((ep) => {
        const isActive = activeQuery === String(ep.path || "").toLowerCase();
        const counts = [];
        if (ep.breaking > 0) counts.push(`${ep.breaking}B`);
        if (ep.warning > 0) counts.push(`${ep.warning}W`);
        if (ep.safe > 0) counts.push(`${ep.safe}S`);
        return `
          <button
            type="button"
            class="impact-chip impact-${escapeHtml(ep.max_level || "safe")} ${isActive ? "active" : ""}"
            data-impact-path="${escapeHtml(ep.path)}"
            title="点击按此路径筛选变更"
          >
            <span class="impact-chip-method mono">${escapeHtml(ep.method)}</span>
            <span class="impact-chip-path mono">${escapeHtml(ep.path)}</span>
            <span class="impact-chip-counts mono">${escapeHtml(counts.join(" "))}</span>
          </button>
        `;
      })
      .join("");

    strip.innerHTML = `${labelHtml}<div class="impact-chip-list">${chipsHtml}</div>`;
    strip.classList.remove("hidden");

    strip.querySelectorAll(".impact-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetPath = btn.getAttribute("data-impact-path") || "";
        const nextQuery =
          state.searchQuery.trim().toLowerCase() === targetPath.toLowerCase() ? "" : targetPath;
        state.searchQuery = nextQuery;
        if (els.changeSearch) els.changeSearch.value = nextQuery;
        renderChanges();
      });
    });
  }

  function renderChanges() {
    if (!state.diffData) return;
    renderEndpointImpactStrip();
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
      .map((ch) => {
        const rename = ch.rename_suggestion;
        const renameHtml = rename
          ? `<div class="rename-hint-row">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <polyline points="17 1 21 5 17 9" />
                <path d="M3 11V9a4 4 0 0 1 4-4h14" />
              </svg>
              <span>疑似字段重命名：<code class="inline-code">${escapeHtml(rename.from)}</code> → <code class="inline-code">${escapeHtml(rename.to)}</code></span>
              <span class="rename-kind">${rename.match_type === "exact_style" ? "命名风格变更" : "名称高度相似"}</span>
            </div>`
          : "";
        return `
        <article class="change-row">
          <div class="change-meta">
            <span class="level-tag level-${escapeHtml(ch.level)}">${escapeHtml(ch.level)}</span>
            <span class="method-tag mono">${escapeHtml(ch.method)}</span>
            <span class="path-tag mono">${escapeHtml(ch.path)}</span>
            <span class="kind-tag mono">${escapeHtml(ch.kind)}</span>
          </div>
          <p class="change-detail">${escapeHtml(ch.detail)}</p>
          ${renameHtml}
        </article>
      `;
      })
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
    els.tabCountMigration.textContent = `${done}/${total}`;
    els.checklistProgressFill.style.transform = `scaleX(${total > 0 ? done / total : 0})`;
    if (els.nextMigrationLabel) {
      els.nextMigrationLabel.textContent =
        total > 0
          ? `下一步：处理迁移检查表 (${total - done} 项待办)`
          : "下一步：查看迁移检查表";
    }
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
          <p class="empty-hint">本次变更无 Breaking 或 Warning 项，可按 Minor 或 Patch 版本平滑发布。</p>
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
              <div class="migration-grid">
                <div class="migration-col">
                  <span class="migration-label">客户端改法</span>
                  <p class="migration-text">${escapeHtml(mig.client_action || "-")}</p>
                </div>
                <div class="migration-col">
                  <span class="migration-label">兼容策略</span>
                  <p class="migration-text">${escapeHtml(mig.compat_strategy || "-")}</p>
                </div>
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
          <span class="mock-headers-label">Response Headers</span>
          <span>${escapeHtml(JSON.stringify(entry.headers))}</span>
        </div>
      `;
    }

    els.mockContainer.innerHTML = `
      <div class="mock-viewer">
        <div class="mock-meta-bar mono">
          <span class="mock-endpoint-label">${escapeHtml(ep)}</span>
          <span class="mock-status-label">${escapeHtml(metaRight)}</span>
        </div>
        ${headersHtml}
        <pre class="mock-pre mono" id="mock-json-pre">${escapeHtml(prettyJson)}</pre>
      </div>
    `;
  }

  async function runDiff(options = {}) {
    if (state.isRunning) return;
    const navigateOnSuccess = Boolean(options.navigateOnSuccess);
    const navigateOnError = Boolean(options.navigateOnError);
    clearError();
    state.isRunning = true;
    els.btnRunDiff.disabled = true;
    updateWorkspaceStatus();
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
        state.diffData = null;
        state.checkedMigrations = new Set();
        resetResultsUI();
        if (navigateOnError && state.activeView !== "workspace") {
          navigateTo("workspace");
        }
        showError(data, { focus: navigateOnError || state.activeView === "workspace" });
        const errHtml = `
          <div class="empty-state">
            <p class="empty-title">等待修复契约语法</p>
            <p class="empty-hint">请前往工作台根据定位提示修正文档后重新运行对比。</p>
          </div>
        `;
        els.changesContainer.innerHTML = errHtml;
        els.migrationContainer.innerHTML = errHtml;
        els.mockContainer.innerHTML = errHtml;
        return;
      }

      state.diffData = data;
      state.checkedMigrations = new Set();
      state.isDirty = false;
      updateHeaderTelemetry(data);
      renderChanges();
      renderMigrationChecklist();
      renderMockPreview();

      if (navigateOnSuccess) {
        navigateTo("results", { resultTab: "changes" });
      }
    } catch (err) {
      state.diffData = null;
      state.checkedMigrations = new Set();
      resetResultsUI();
      if (navigateOnError && state.activeView !== "workspace") {
        navigateTo("workspace");
      }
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
      updateWorkspaceStatus();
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

    if (d.impact && Array.isArray(d.impact.detected_renames) && d.impact.detected_renames.length) {
      lines.push(``, `## 疑似字段重命名`, ``);
      d.impact.detected_renames.forEach((rn) => {
        const reason = rn.match_type === "exact_style" ? "命名风格变更" : `相似度 ${rn.similarity}`;
        lines.push(`- \`${rn.method} ${rn.path}\`: \`${rn.from}\` → \`${rn.to}\` (${reason})`);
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
      showError(
        {
          error: `剪贴板写入失败，请手动复制或使用导出功能 (${lastErr ? lastErr.message : "unsupported"})`,
        },
        { inlineInResults: state.activeView === "results" }
      );
    }
  }

  function syncActiveExampleIndicators() {
    els.examplesList.querySelectorAll(".example-pill").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-example-id") === state.activeExampleId);
    });
    els.overviewExamplesList.querySelectorAll(".scenario-item").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-example-id") === state.activeExampleId);
    });
  }

  function loadExample(example, autoRun = true, runOptions = {}) {
    state.activeExampleId = example.id;
    state.isDirty = false;
    els.editorOld.value = example.old;
    els.editorNew.value = example.new;
    els.formatSelect.value = example.format || "auto";
    updateLineCount(els.editorOld, els.oldLines);
    updateLineCount(els.editorNew, els.newLines);
    clearError();
    syncActiveExampleIndicators();

    if (autoRun) {
      runDiff(runOptions);
    } else {
      updateWorkspaceStatus();
    }
  }

  async function initExamples() {
    try {
      const resp = await fetch("/api/examples");
      const data = await resp.json();
      state.examples = data.examples || [];

      els.examplesList.innerHTML = "";
      els.overviewExamplesList.innerHTML = "";

      state.examples.forEach((ex) => {
        // Workspace pill
        const pill = document.createElement("button");
        pill.type = "button";
        pill.className = "example-pill";
        pill.setAttribute("data-example-id", ex.id);
        pill.title = ex.description || ex.title;
        pill.innerHTML = `
          <span>${escapeHtml(ex.title)}</span>
          <span class="example-pill-fmt mono">${escapeHtml(ex.format || "yaml")}</span>
        `;
        pill.addEventListener("click", () => loadExample(ex, true, { navigateOnSuccess: false }));
        els.examplesList.appendChild(pill);

        // Overview editorial scenario row (strip redundant format prefix from subtitle)
        const cleanSubtitle = String(ex.subtitle || ex.description || "")
          .replace(/^(YAML|JSON)\s*[·•-]\s*/i, "")
          .trim();
        const row = document.createElement("button");
        row.type = "button";
        row.className = "scenario-item";
        row.setAttribute("data-example-id", ex.id);
        row.innerHTML = `
          <div class="scenario-body">
            <div class="scenario-title-row">
              <span class="scenario-title">${escapeHtml(ex.title)}</span>
              <span class="scenario-fmt mono">${escapeHtml(ex.format || "yaml")}</span>
            </div>
            <p class="scenario-desc">${escapeHtml(cleanSubtitle)}</p>
          </div>
          <svg class="scenario-arrow" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <polyline points="9 18 15 12 9 6" />
          </svg>
        `;
        row.addEventListener("click", () => loadExample(ex, true, { navigateOnSuccess: false }));
        els.overviewExamplesList.appendChild(row);
      });

      if (state.examples.length > 0) {
        loadExample(state.examples[0], true, { navigateOnSuccess: false, navigateOnError: false });
      }
    } catch (err) {
      showError({ error: `加载内置示例失败: ${err.message}` });
      els.overviewVerdictSummary.textContent = `加载内置示例失败: ${err.message}`;
      els.overviewTopChanges.innerHTML = "";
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

  // Navigation event wiring
  els.navTabs.forEach((link) => {
    link.addEventListener("click", (ev) => {
      ev.preventDefault();
      navigateTo(link.getAttribute("data-nav-view"));
    });
  });

  document.querySelectorAll("[data-goto-view]").forEach((el) => {
    el.addEventListener("click", (ev) => {
      ev.preventDefault();
      navigateTo(el.getAttribute("data-goto-view"));
    });
  });

  document.querySelectorAll("[data-filter-jump]").forEach((el) => {
    el.addEventListener("click", (ev) => {
      ev.preventDefault();
      const filterKey = el.getAttribute("data-filter-jump");
      setChangeFilter(filterKey);
      navigateTo("results", { resultTab: "changes" });
    });
  });

  if (els.headerVerdictChip) {
    els.headerVerdictChip.addEventListener("click", (ev) => {
      ev.preventDefault();
      navigateTo("results", { resultTab: "changes" });
    });
  }

  els.resultSubnavTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      const next = tab.getAttribute("data-result-tab");
      navigateTo("results", { resultTab: next, scrollTop: false });
    });
  });

  document.querySelectorAll("[data-result-tab-jump]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const next = btn.getAttribute("data-result-tab-jump");
      navigateTo("results", { resultTab: next, scrollTop: true });
    });
  });

  window.addEventListener("hashchange", () => {
    const route = parseRouteFromHash();
    navigateTo(route.view, { resultTab: route.resultTab, updateHash: false, scrollTop: false });
  });

  // Editor event wiring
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
    state.isDirty = true;
    updateWorkspaceStatus();
    if (els.editorOld.value.trim() && els.editorNew.value.trim()) {
      runDiff({ navigateOnSuccess: false, navigateOnError: false });
    }
  });

  els.btnRunDiff.addEventListener("click", () => {
    runDiff({ navigateOnSuccess: true, navigateOnError: true });
  });
  els.btnDismissError.addEventListener("click", clearError);

  document.addEventListener("keydown", (ev) => {
    if ((ev.ctrlKey || ev.metaKey) && ev.key === "Enter") {
      ev.preventDefault();
      runDiff({ navigateOnSuccess: true, navigateOnError: true });
    }
  });

  els.changeFilterTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      setChangeFilter(tab.getAttribute("data-filter") || "all");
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

  // Boot from hash route & load examples
  const initialRoute = parseRouteFromHash();
  navigateTo(initialRoute.view, { resultTab: initialRoute.resultTab, updateHash: false });
  initExamples();
})();

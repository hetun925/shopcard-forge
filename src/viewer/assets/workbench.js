(function () {
  "use strict";

  const data = JSON.parse(document.getElementById('scf-data').textContent);

  const PNG_DATA_PREFIX = "data:image/png;base64,";
  const RATIOS = ["1:1", "3:4"];
  const KINDS = [
    { kind: "selling_point", label: "卖点主图 Selling", short: "卖点主图" },
    { kind: "color_matrix", label: "色卡矩阵 Colors", short: "色卡矩阵" },
    { kind: "sku_compare", label: "SKU 对比 SKU", short: "SKU 对比" },
    { kind: "geometric_demo", label: "几何演示 Demo", short: "几何演示" }
  ];
  const RATIO_WIDTH_LABELS = {
    "1:1": "方图",
    "3:4": "竖图"
  };
  const SEVERITIES = ["error", "warning", "info"];
  const GRADES = ["A", "B", "C", "D", "F"];

  const manifest = data.manifest || {};
  const report = data.report === undefined ? null : data.report;
  const artifacts = Array.isArray(manifest.artifacts) ? manifest.artifacts : [];
  const assets = Array.isArray(data.assets) ? data.assets : [];
  const assetMap = new Map();
  assets.forEach(function (asset) {
    if (asset && asset.artifact_id) {
      assetMap.set(String(asset.artifact_id), asset);
    }
  });

  const firstArtifact = artifacts.length > 0 ? artifacts[0] : null;
  const state = {
    kind: firstArtifact ? firstArtifact.kind : "selling_point",
    ratio: firstArtifact && RATIOS.indexOf(firstArtifact.ratio) !== -1 ? firstArtifact.ratio : "1:1",
    showGrid: false,
    showSafeArea: true,
    showTextBoxes: true,
    fullPixel: false,
    showCompare: false,
    selectedElementId: null
  };

  const headerBadges = document.getElementById("header-badges");
  const warningsRegion = document.getElementById("warnings-region");
  const kindTabsEl = document.getElementById("kind-tabs");
  const ratioSwitchEl = document.getElementById("ratio-switch");
  const overlayControlsEl = document.getElementById("overlay-controls");
  const zoomControlsEl = document.getElementById("zoom-controls");
  const stageMetaEl = document.getElementById("stage-meta");
  const stageViewport = document.getElementById("stage-viewport");
  const stageInner = document.getElementById("stage-inner");
  const boxInspectorEl = document.getElementById("box-inspector");
  const compliancePanelEl = document.getElementById("compliance-panel");
  const footerPathEl = document.getElementById("footer-path");
  const pageTitleEl = document.getElementById("page-title");

  function makeEl(tag, className, text) {
    const node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined && text !== null) {
      node.textContent = String(text);
    }
    return node;
  }

  function appendText(parent, tag, className, text) {
    const node = makeEl(tag, className, text);
    parent.appendChild(node);
    return node;
  }

  function yesNo(value) {
    return value ? "是 Yes" : "否 No";
  }

  function safeGrade(grade) {
    return GRADES.indexOf(grade) !== -1 ? grade : "F";
  }

  function safeSeverity(severity) {
    return SEVERITIES.indexOf(severity) !== -1 ? severity : "info";
  }

  function findArtifact(kind, ratio) {
    for (let i = 0; i < artifacts.length; i += 1) {
      const art = artifacts[i];
      if (art && art.kind === kind && art.ratio === ratio) {
        return art;
      }
    }
    return null;
  }

  function findArtifactById(artifactId) {
    const wanted = String(artifactId);
    for (let i = 0; i < artifacts.length; i += 1) {
      if (artifacts[i] && String(artifacts[i].artifact_id) === wanted) {
        return artifacts[i];
      }
    }
    return null;
  }

  function kindLabel(kind) {
    for (let i = 0; i < KINDS.length; i += 1) {
      if (KINDS[i].kind === kind) {
        return KINDS[i].label;
      }
    }
    return String(kind);
  }

  function nonEmptyString(value) {
    return typeof value === "string" && value.length > 0;
  }

  function applyPercentRect(node, rect, art) {
    // Formula: (box.x / art.width * 100).toFixed(4) + '%' keeps boxes aligned at every scale.
    node.style.left = (rect.x / art.width * 100).toFixed(4) + "%";
    node.style.top = (rect.y / art.height * 100).toFixed(4) + "%";
    node.style.width = (rect.width / art.width * 100).toFixed(4) + "%";
    node.style.height = (rect.height / art.height * 100).toFixed(4) + "%";
  }

  function positionPercent(node, xRatio, yRatio) {
    node.style.left = (xRatio * 100).toFixed(4) + "%";
    node.style.top = (yRatio * 100).toFixed(4) + "%";
  }

  function mergeSpans(spans, textLen) {
    const parsedLen = Number(textLen);
    const cleanLen = Number.isFinite(parsedLen) ? Math.max(0, Math.trunc(parsedLen)) : 0;
    const merged = [];
    if (cleanLen === 0 || !Array.isArray(spans)) {
      return merged;
    }
    const intervals = [];
    spans.forEach(function (item) {
      if (!item) {
        return;
      }
      const rawS = Number(Array.isArray(item) ? item[0] : item.start);
      const rawE = Number(Array.isArray(item) ? item[1] : item.end);
      if (!Number.isFinite(rawS) || !Number.isFinite(rawE)) {
        return;
      }
      const s = Math.max(0, Math.trunc(rawS));
      const e = Math.min(cleanLen, Math.trunc(rawE));
      if (e > s) {
        intervals.push([s, e]);
      }
    });
    intervals.sort(function (a, b) {
      return (a[0] - b[0]) || (a[1] - b[1]);
    });
    intervals.forEach(function (pair) {
      const last = merged.length > 0 ? merged[merged.length - 1] : null;
      if (last && pair[0] <= last[1]) {
        last[1] = Math.max(last[1], pair[1]);
      } else {
        merged.push([pair[0], pair[1]]);
      }
    });
    return merged;
  }

  function buildHighlightedText(text, spans) {
    const source = String(text === undefined || text === null ? "" : text);
    const chars = Array.from(source);
    const intervals = mergeSpans(spans, chars.length);
    const container = document.createElement("span");
    container.className = "highlight-text";
    let cursor = 0;
    intervals.forEach(function (pair) {
      if (pair[0] > cursor) {
        container.appendChild(document.createTextNode(chars.slice(cursor, pair[0]).join("")));
      }
      const mark = document.createElement("mark");
      mark.textContent = chars.slice(pair[0], pair[1]).join("");
      container.appendChild(mark);
      cursor = pair[1];
    });
    if (cursor < chars.length) {
      container.appendChild(document.createTextNode(chars.slice(cursor).join("")));
    }
    return container;
  }

  function iterBoxesInPreferredOrder() {
    const boxes = [];
    const orderedArts = artifacts.filter(function (a) {
      return a && a.kind === "selling_point";
    }).concat(artifacts.filter(function (a) {
      return a && a.kind !== "selling_point";
    }));
    orderedArts.forEach(function (art) {
      const boxesList = Array.isArray(art.text_boxes) ? art.text_boxes : [];
      boxesList.forEach(function (box) {
        if (box) {
          boxes.push(box);
        }
      });
    });
    return boxes;
  }

  function resolveOriginalTitle(rep) {
    const allBoxes = iterBoxesInPreferredOrder();
    for (let i = 0; i < allBoxes.length; i += 1) {
      const box = allBoxes[i];
      if ((box.role === "title" || box.role === "main_title") && nonEmptyString(box.text)) {
        return { text: box.text, approximate: false };
      }
    }
    return {
      text: nonEmptyString(rep.suggested_title) ? rep.suggested_title : "",
      approximate: true
    };
  }

  function textForField(field, originalTitle) {
    const allBoxes = iterBoxesInPreferredOrder();
    for (let i = 0; i < allBoxes.length; i += 1) {
      if (allBoxes[i].role === field && nonEmptyString(allBoxes[i].text)) {
        return allBoxes[i].text;
      }
    }
    return originalTitle;
  }

  function makeBadge(className, text, titleText) {
    const badge = makeEl("span", className, text);
    if (titleText) {
      badge.title = titleText;
    }
    return badge;
  }

  function renderHeader() {
    pageTitleEl.textContent = String(data.page_title || "shopcard-forge 离线审图台");
    document.title = String(data.page_title || "shopcard-forge 离线审图台");
    headerBadges.replaceChildren();

    if (report) {
      const scorePill = makeEl("span", "score-pill");
      scorePill.appendChild(makeEl("span", "score-value", report.score));
      scorePill.appendChild(makeEl("span", "score-max", "/ 100"));
      const gradeBadge = makeEl("span", "grade-badge grade-" + safeGrade(report.grade), report.grade);
      gradeBadge.title = "合规等级 Grade " + String(report.grade);
      scorePill.appendChild(gradeBadge);
      scorePill.title = "及格线 pass_threshold = " + String(report.pass_threshold);
      headerBadges.appendChild(scorePill);

      headerBadges.appendChild(
        makeBadge(
          "status-pill " + (report.passed ? "status-pass" : "status-fail"),
          report.passed ? "✓ 通过 Passed" : "! 待改进 Check",
          "passed = " + String(report.passed)
        )
      );
    } else {
      headerBadges.appendChild(makeBadge("status-pill status-neutral", "未附加报告 · No report"));
    }

    headerBadges.appendChild(makeBadge("platform-pill", "平台 " + String(manifest.platform || (report && report.platform) || "-")));
  }

  function collectWarnings() {
    const merged = [];
    const manifestWarnings = Array.isArray(manifest.warnings) ? manifest.warnings : [];
    const reportWarnings = report && Array.isArray(report.warnings) ? report.warnings : [];
    manifestWarnings.concat(reportWarnings).forEach(function (item) {
      const text = String(item);
      if (merged.indexOf(text) === -1) {
        merged.push(text);
      }
    });
    return merged;
  }

  function renderWarnings() {
    warningsRegion.replaceChildren();
    const warnings = collectWarnings();

    if (warnings.indexOf("FONT_FALLBACK_ASCII") !== -1) {
      const banner = makeEl("div", "warning-banner warning-font");
      banner.setAttribute("role", "alert");
      banner.appendChild(makeEl("div", "warning-icon", "!"));
      const body = makeEl("div", "warning-body");
      const title = makeEl("div", "warning-title", "字体字形降级警告");
      title.appendChild(makeEl("span", "warning-code", "FONT_FALLBACK_ASCII"));
      body.appendChild(title);
      body.appendChild(
        makeEl(
          "div",
          "warning-text",
          "部分文字缺少系统字体字形，已显式降级为 ASCII 标签（非完整中文排版），建议安装 Noto Sans CJK 或指定 --font 后重渲染"
        )
      );
      banner.appendChild(body);
      warningsRegion.appendChild(banner);
    }

    const otherWarnings = warnings.filter(function (code) {
      return code !== "FONT_FALLBACK_ASCII";
    });
    otherWarnings.forEach(function (code) {
      const banner = makeEl("div", "warning-banner warning-item");
      banner.appendChild(makeEl("div", "warning-icon", "!"));
      const body = makeEl("div", "warning-body");
      body.appendChild(makeEl("span", "warning-code", code));
      body.appendChild(makeEl("span", "warning-text", "检测到渲染或检查警告，请结合叠加标注与问题列表复核。"));
      banner.appendChild(body);
      warningsRegion.appendChild(banner);
    });

    if (warnings.length === 0) {
      const okBanner = makeEl("div", "warning-banner warning-ok");
      okBanner.appendChild(makeEl("div", "warning-icon", "✓"));
      okBanner.appendChild(
        makeEl("div", "warning-body", "未收到字体降级或渲染警告 · No manifest/report warnings")
      );
      warningsRegion.appendChild(okBanner);
    }
  }

  function makeToggleButton(label, shortcut, active, extraClass, titleText, onToggle) {
    const cls = "toggle-btn" + (active ? " active" : "") + (extraClass ? " " + extraClass : "");
    const button = makeEl("button", cls);
    button.type = "button";
    button.setAttribute("aria-pressed", active ? "true" : "false");
    button.title = titleText;
    const dot = makeEl("span", "toggle-dot");
    dot.setAttribute("aria-hidden", "true");
    button.appendChild(dot);
    button.appendChild(document.createTextNode(label + " "));
    button.appendChild(makeEl("kbd", "", shortcut));
    button.addEventListener("click", onToggle);
    return button;
  }

  function renderControls() {
    kindTabsEl.replaceChildren();
    KINDS.forEach(function (entry, index) {
      const hasKind = artifacts.some(function (art) {
        return art && art.kind === entry.kind;
      });
      const active = state.kind === entry.kind;
      const btn = makeEl("button", "kind-tab" + (active ? " active" : "") + (hasKind ? "" : " kind-missing"));
      btn.type = "button";
      btn.setAttribute("role", "tab");
      btn.setAttribute("aria-selected", active ? "true" : "false");
      btn.textContent = entry.label;
      btn.title = "快捷键 " + String(index + 1) + (hasKind ? "" : "（当前 manifest 未生成该品类，可点击后查看提示）");
      btn.addEventListener("click", function () {
        selectKind(entry.kind);
      });
      kindTabsEl.appendChild(btn);
    });

    ratioSwitchEl.replaceChildren();
    RATIOS.forEach(function (ratio) {
      const art = findArtifact(state.kind, ratio);
      const active = state.ratio === ratio;
      const btn = makeEl("button", "ratio-btn" + (active ? " active" : ""));
      btn.type = "button";
      btn.setAttribute("aria-pressed", active ? "true" : "false");
      btn.textContent = ratio;
      btn.disabled = !art;
      btn.title = art
        ? ("画幅 " + ratio + " · " + art.width + "×" + art.height + " px（" + RATIO_WIDTH_LABELS[ratio] + "）")
        : ("当前品类未生成 " + ratio + " 画幅");
      btn.addEventListener("click", function () {
        selectRatio(ratio);
      });
      ratioSwitchEl.appendChild(btn);
    });

    overlayControlsEl.replaceChildren();
    overlayControlsEl.appendChild(
      makeToggleButton(
        "安全区叠加",
        "S",
        state.showSafeArea,
        "toggle-safe",
        "显示安全区边界与四边距像素标注（快捷键 S）",
        function () {
          state.showSafeArea = !state.showSafeArea;
          renderControls();
          renderStage();
        }
      )
    );
    overlayControlsEl.appendChild(
      makeToggleButton(
        "三分网格",
        "G",
        state.showGrid,
        "",
        "显示/隐藏三分构图网格（快捷键 G）",
        function () {
          state.showGrid = !state.showGrid;
          renderControls();
          renderStage();
        }
      )
    );
    overlayControlsEl.appendChild(
      makeToggleButton(
        "文本框标注",
        "B",
        state.showTextBoxes,
        "toggle-box",
        "显示/隐藏文本框状态叠加层（快捷键 B）",
        function () {
          state.showTextBoxes = !state.showTextBoxes;
          renderControls();
          renderStage();
        }
      )
    );

    zoomControlsEl.replaceChildren();
    [
      { label: "适宽 Fit", full: false, hint: "图片宽度自适应舞台宽度" },
      { label: "100% 原像素", full: true, hint: "按画布原始像素显示，可横向/纵向滚动查看细节" }
    ].forEach(function (mode) {
      const active = state.fullPixel === mode.full;
      const btn = makeEl("button", "seg-btn" + (active ? " active" : ""), mode.label);
      btn.type = "button";
      btn.setAttribute("aria-pressed", active ? "true" : "false");
      btn.title = mode.hint;
      btn.addEventListener("click", function () {
        state.fullPixel = mode.full;
        renderControls();
        renderStage();
      });
      zoomControlsEl.appendChild(btn);
    });
  }

  function selectKind(kind) {
    state.kind = kind;
    state.selectedElementId = null;
    if (!findArtifact(state.kind, state.ratio)) {
      for (let i = 0; i < RATIOS.length; i += 1) {
        if (findArtifact(state.kind, RATIOS[i])) {
          state.ratio = RATIOS[i];
          break;
        }
      }
    }
    renderControls();
    renderStage();
    renderFooter();
  }

  function selectRatio(ratio) {
    if (!findArtifact(state.kind, ratio)) {
      return;
    }
    state.ratio = ratio;
    state.selectedElementId = null;
    renderControls();
    renderStage();
    renderFooter();
  }

  function renderStageMeta(art) {
    stageMetaEl.replaceChildren();
    const left = makeEl("div", "stage-meta-left");
    if (art) {
      left.appendChild(makeEl("span", "stage-title", kindLabel(art.kind)));
      left.appendChild(makeEl("span", "meta-chip", String(art.ratio)));
      left.appendChild(makeEl("span", "meta-chip", String(art.width) + " × " + String(art.height) + " px"));
      left.appendChild(makeEl("span", "meta-chip", String(art.artifact_id)));
      const boxCount = Array.isArray(art.text_boxes) ? art.text_boxes.length : 0;
      left.appendChild(makeEl("span", "meta-chip", "文本框 " + String(boxCount)));
    } else {
      left.appendChild(makeEl("span", "stage-title", kindLabel(state.kind) + " · " + state.ratio));
      left.appendChild(makeEl("span", "meta-chip", "组合未生成"));
    }
    stageMetaEl.appendChild(left);

    const right = makeEl("div", "stage-meta-right");
    if (state.showTextBoxes) {
      const legend = makeEl("div", "legend");
      [
        ["sw-ok", "OK"],
        ["sw-overflow", "溢出"],
        ["sw-safe", "越安全区"],
        ["sw-contrast", "对比度低"]
      ].forEach(function (pair) {
        const item = makeEl("span", "legend-item");
        item.appendChild(makeEl("span", "legend-swatch " + pair[0]));
        item.appendChild(makeEl("span", "", pair[1]));
        legend.appendChild(item);
      });
      right.appendChild(legend);
    }
    if (state.showSafeArea) {
      right.appendChild(makeEl("span", "meta-chip", "▢ 安全区"));
    }
    stageMetaEl.appendChild(right);
  }

  function appendGridLayer(art) {
    const layer = makeEl("div", "overlay-layer grid-layer");
    for (let i = 1; i <= 2; i += 1) {
      const v = makeEl("div", "grid-line grid-v");
      v.style.left = (i / 3 * 100).toFixed(4) + "%";
      layer.appendChild(v);
      const h = makeEl("div", "grid-line grid-h");
      h.style.top = (i / 3 * 100).toFixed(4) + "%";
      layer.appendChild(h);
    }
    return layer;
  }

  function appendSafeAreaLayer(art) {
    const layer = makeEl("div", "overlay-layer safe-area-layer");
    const sa = art.safe_area_px;
    if (!sa) {
      return layer;
    }
    const box = makeEl("div", "safe-area-box");
    applyPercentRect(box, sa, art);
    box.appendChild(makeEl("span", "safe-area-tag", "安全区 Safe Area"));
    layer.appendChild(box);

    const leftPx = sa.x;
    const topPx = sa.y;
    const rightPx = art.width - (sa.x + sa.width);
    const bottomPx = art.height - (sa.y + sa.height);
    const centerXRatio = (sa.x + sa.width / 2) / art.width;
    const centerYRatio = (sa.y + sa.height / 2) / art.height;

    const specs = [
      { cls: "margin-top", text: "上 " + topPx + "px", title: "顶部边距 top = " + topPx + " px", xr: centerXRatio, yr: sa.y / art.height },
      { cls: "margin-bottom", text: "下 " + bottomPx + "px", title: "底部边距 bottom = " + bottomPx + " px", xr: centerXRatio, yr: (sa.y + sa.height) / art.height },
      { cls: "margin-left", text: "左 " + leftPx + "px", title: "左侧边距 left = " + leftPx + " px", xr: sa.x / art.width, yr: centerYRatio },
      { cls: "margin-right", text: "右 " + rightPx + "px", title: "右侧边距 right = " + rightPx + " px", xr: (sa.x + sa.width) / art.width, yr: centerYRatio }
    ];
    specs.forEach(function (spec) {
      const label = makeEl("span", "safe-margin-label " + spec.cls, spec.text);
      label.title = spec.title;
      positionPercent(label, spec.xr, spec.yr);
      layer.appendChild(label);
    });
    return layer;
  }

  function boxStatusClass(box) {
    if (box.fit_status === "overflow" || Number(box.overflow_px) > 0) {
      return { cls: "tb-overflow", z: 4 };
    }
    if (!box.within_safe_area) {
      return { cls: "tb-safe", z: 3 };
    }
    if (!box.wcag_pass) {
      return { cls: "tb-contrast", z: 2 };
    }
    return { cls: "tb-ok", z: 1 };
  }

  function appendTextBoxesLayer(art) {
    const layer = makeEl("div", "overlay-layer text-box-layer");
    const boxes = Array.isArray(art.text_boxes) ? art.text_boxes : [];
    boxes.forEach(function (box) {
      if (!box || !box.box) {
        return;
      }
      const status = boxStatusClass(box);
      const node = makeEl("div", "text-box-overlay " + status.cls);
      applyPercentRect(node, box.box, art);
      node.setAttribute("data-el-id", String(box.element_id));
      node.setAttribute("role", "button");
      node.tabIndex = 0;
      node.style.zIndex = String(status.z);
      node.title = [
        String(box.element_id),
        String(box.fit_status),
        String(box.overflow_px) + " px",
        String(box.contrast_ratio),
        String(box.font_size_px) + "px",
        "wcag_pass=" + String(box.wcag_pass),
        "within_safe_area=" + String(box.within_safe_area)
      ].join(" / ");
      if (state.selectedElementId !== null && String(box.element_id) === String(state.selectedElementId)) {
        node.classList.add("box-selected");
        node.style.zIndex = "20";
      }

      node.appendChild(makeEl("span", "text-box-label", box.role));

      node.addEventListener("click", function (event) {
        event.stopPropagation();
        state.selectedElementId = String(box.element_id);
        renderStage();
      });
      node.addEventListener("keydown", function (event) {
        const key = String(event.key || "").toLowerCase();
        if (key === "enter" || key === " " || key === "spacebar") {
          event.preventDefault();
          event.stopPropagation();
          state.selectedElementId = String(box.element_id);
          renderStage();
        }
      });
      layer.appendChild(node);
    });
    return layer;
  }

  function renderBoxInspector(art) {
    boxInspectorEl.replaceChildren();
    if (!art || state.selectedElementId === null) {
      boxInspectorEl.hidden = true;
      return;
    }
    const boxes = Array.isArray(art.text_boxes) ? art.text_boxes : [];
    let found = null;
    for (let i = 0; i < boxes.length; i += 1) {
      if (String(boxes[i].element_id) === String(state.selectedElementId)) {
        found = boxes[i];
        break;
      }
    }
    if (!found) {
      boxInspectorEl.hidden = true;
      return;
    }

    boxInspectorEl.hidden = false;
    const head = makeEl("div", "inspector-head");
    head.appendChild(makeEl("span", "", "文本框详情 · " + String(found.element_id) + "（role: " + String(found.role) + "）"));
    const closeBtn = makeEl("button", "seg-btn", "关闭");
    closeBtn.type = "button";
    closeBtn.addEventListener("click", function () {
      state.selectedElementId = null;
      renderStage();
    });
    head.appendChild(closeBtn);
    boxInspectorEl.appendChild(head);

    const status = boxStatusClass(found).cls;
    const statusLabel = {
      "tb-overflow": "文本溢出 Overflow",
      "tb-safe": "超出安全区 Safe area",
      "tb-contrast": "对比度不足 Contrast",
      "tb-ok": "状态正常 OK"
    }[status];

    const grid = makeEl("div", "inspector-grid");
    [
      ["状态判定", statusLabel],
      ["fit_status", String(found.fit_status)],
      ["overflow_px", String(found.overflow_px) + " px"],
      ["contrast_ratio", String(found.contrast_ratio) + "（wcag_pass=" + String(found.wcag_pass) + "）"],
      ["font_size_px", String(found.font_size_px) + " px（行高 " + String(found.line_height_px) + "）"],
      ["within_safe_area", yesNo(found.within_safe_area)],
      ["颜色 fg / bg", String(found.fg_hex) + " / " + String(found.bg_hex)],
      ["box (x, y, w, h)", [found.box.x, found.box.y, found.box.width, found.box.height].join(", ")]
    ].forEach(function (pair) {
      const item = makeEl("div", "inspector-item");
      item.appendChild(makeEl("span", "inspector-label", pair[0]));
      item.appendChild(makeEl("span", "inspector-value", pair[1]));
      grid.appendChild(item);
    });
    boxInspectorEl.appendChild(grid);

    const textBlock = makeEl("div", "inspector-text");
    textBlock.textContent = String(found.text) + "\n分行 lines: " + (Array.isArray(found.lines) ? found.lines.join(" | ") : "");
    boxInspectorEl.appendChild(textBlock);
  }

  let lastStageViewKey = null;

  function renderStage() {
    const art = findArtifact(state.kind, state.ratio);
    renderStageMeta(art);
    stageInner.replaceChildren();
    const viewKey = (art ? String(art.artifact_id) : "empty:" + state.kind + ":" + state.ratio) + "|" + (state.fullPixel ? "px" : "fit");
    if (viewKey !== lastStageViewKey) {
      stageViewport.scrollTop = 0;
      stageViewport.scrollLeft = 0;
      lastStageViewKey = viewKey;
    }

    if (!art) {
      stageInner.style.width = "100%";
      stageInner.style.background = "transparent";
      stageInner.style.boxShadow = "none";
      const empty = makeEl("div", "stage-empty");
      empty.appendChild(makeEl("div", "empty-icon", "▦"));
      empty.appendChild(makeEl("div", "empty-title", "当前品类与画幅组合未生成"));
      empty.appendChild(
        makeEl(
          "div",
          "empty-desc",
          "未找到 kind=" + state.kind + "、ratio=" + state.ratio + " 的图片。请切换其他品类 Tab 或上方可用的画幅按钮。"
        )
      );
      stageInner.appendChild(empty);
      renderBoxInspector(null);
      return;
    }

    stageInner.style.background = "";
    stageInner.style.boxShadow = "";
    const asset = assetMap.get(String(art.artifact_id));
    if (!asset) {
      stageInner.style.width = "100%";
      stageInner.style.background = "transparent";
      stageInner.style.boxShadow = "none";
      const missing = makeEl("div", "stage-empty");
      missing.appendChild(makeEl("div", "empty-title", "内嵌图像数据缺失"));
      missing.appendChild(makeEl("div", "empty-desc", String(art.artifact_id)));
      stageInner.appendChild(missing);
      renderBoxInspector(null);
      return;
    }

    stageInner.style.width = state.fullPixel ? art.width + "px" : "100%";
    const img = makeEl("img", "card-image");
    img.alt = String(art.artifact_id);
    img.src = PNG_DATA_PREFIX + String(asset.data_base64);
    img.style.width = state.fullPixel ? art.width + "px" : "100%";
    img.style.height = "auto";
    stageInner.appendChild(img);

    if (state.showGrid) {
      stageInner.appendChild(appendGridLayer(art));
    }
    if (state.showSafeArea) {
      stageInner.appendChild(appendSafeAreaLayer(art));
    }
    if (state.showTextBoxes) {
      stageInner.appendChild(appendTextBoxesLayer(art));
    }
    renderBoxInspector(art);
  }

  function renderFooter() {
    const art = findArtifact(state.kind, state.ratio);
    footerPathEl.textContent = art
      ? (String(art.png_rel_path) + " · " + String(art.artifact_id) + " · " + String(art.ratio))
      : (state.kind + " / " + state.ratio + "（无对应文件）");
    footerPathEl.title = art ? String(art.png_rel_path) : "";
  }

  function makeSectionCard(titleText, subText) {
    const card = makeEl("section", "panel-card");
    const head = makeEl("div", "panel-head");
    const wrap = makeEl("div");
    wrap.appendChild(makeEl("h2", "panel-title", titleText));
    if (subText) {
      wrap.appendChild(makeEl("p", "panel-sub", subText));
    }
    head.appendChild(wrap);
    card.appendChild(head);
    return { card: card, head: head };
  }

  function makeFactRow(label, valueNode) {
    const row = makeEl("div", "fact-row");
    row.appendChild(makeEl("span", "fact-label", label));
    if (typeof valueNode === "string") {
      row.appendChild(makeEl("span", "fact-value", valueNode));
    } else {
      const holder = makeEl("span", "fact-value");
      holder.appendChild(valueNode);
      row.appendChild(holder);
    }
    return row;
  }

  function localPill(ok, okText, badText) {
    return makeEl("span", "local-pill " + (ok ? "ok" : "bad"), ok ? okText : badText);
  }

  function renderScoreCard(stack, rep) {
    const section = makeSectionCard("合规总览 Score", "阈值 " + String(rep.pass_threshold) + " · " + String(rep.rule_pack_id) + " v" + String(rep.rule_pack_version));
    const box = makeEl("div", "score-summary");
    const bigWrap = makeEl("div", "score-big-wrap");
    bigWrap.appendChild(makeEl("div", "score-big", rep.score));
    bigWrap.appendChild(makeEl("div", "score-caption", "GRADE " + String(rep.grade)));
    box.appendChild(bigWrap);

    const facts = makeEl("div", "score-facts");
    const gradeEl = makeEl("span", "grade-inline grade-" + safeGrade(rep.grade), rep.grade);
    facts.appendChild(makeFactRow("等级 grade", gradeEl));
    facts.appendChild(makeFactRow("passed 状态", localPill(rep.passed, "通过 Passed", "未通过 Failed")));
    facts.appendChild(makeFactRow("平台 platform", String(rep.platform)));
    facts.appendChild(makeFactRow("问题数 issues", String(Array.isArray(rep.issues) ? rep.issues.length : 0)));
    box.appendChild(facts);
    section.card.appendChild(box);
    stack.appendChild(section.card);
  }

  function renderTitleCheckCard(stack, rep) {
    const tc = rep.title_check || {};
    const metrics = tc.metrics || {};
    const section = makeSectionCard("标题体检摘要 Title Check", "字符、UTF-16、字节与字数锁指标");

    const wrap = makeEl("div", "table-wrap");
    const table = makeEl("table", "metric-table");
    const tbody = makeEl("tbody");

    function addRow(label, value, okFlag) {
      const tr = makeEl("tr");
      const th = makeEl("th", "", label);
      th.setAttribute("scope", "row");
      const td = makeEl("td", okFlag === undefined ? "" : (okFlag ? "ok-text" : "bad-text"), value);
      tr.appendChild(th);
      tr.appendChild(td);
      tbody.appendChild(tr);
    }

    const byteText = String(metrics.byte_count) +
      " B (" + String(metrics.byte_encoding) + ") / " +
      (tc.max_bytes === null || tc.max_bytes === undefined ? "无上限" : "上限 " + String(tc.max_bytes) + " B");
    addRow("Codepoint 数", String(metrics.codepoint_count));
    addRow("UTF-16 码元", String(metrics.utf16_units));
    addRow("比较计数 (" + String(metrics.count_mode) + ")", String(metrics.comparable_count));
    addRow("字节数 / 编码 / 上限", byteText, tc.byte_ok);
    addRow("字符范围 " + String(tc.min_chars) + "–" + String(tc.max_chars), tc.char_ok ? "范围内 ✓" : "超出范围 !", tc.char_ok);
    const lockLabel = tc.lock_length === null || tc.lock_length === undefined ? "未设置" : String(tc.lock_length);
    addRow("字数锁目标 lock_length", lockLabel + " · " + (tc.lock_ok ? "符合" : "不符"), tc.lock_ok);
    addRow("passed 状态", String(tc.passed) + "（" + (tc.passed ? "通过" : "未通过") + "）", Boolean(tc.passed));

    table.appendChild(tbody);
    wrap.appendChild(table);
    section.card.appendChild(wrap);
    stack.appendChild(section.card);
  }

  function renderKeywordCard(stack, rep) {
    const kw = rep.keyword_report || {};
    const section = makeSectionCard("关键词摘要 Keywords", "覆盖率和密度评分概览");

    const stats = makeEl("div", "keyword-stats");
    [
      [(Number(kw.coverage_ratio) * 100).toFixed(1) + "%", "覆盖率 coverage"],
      [String(kw.keyword_score), "keyword_score"],
      [String(kw.total_keywords), "关键词总数"]
    ].forEach(function (pair) {
      const box = makeEl("div", "stat-box");
      box.appendChild(makeEl("div", "stat-num", pair[0]));
      box.appendChild(makeEl("div", "stat-label", pair[1]));
      stats.appendChild(box);
    });
    section.card.appendChild(stats);

    const missing = Array.isArray(kw.missing_keywords) ? kw.missing_keywords : [];
    section.card.appendChild(makeEl("div", "chips-label", "缺失关键词 missing_keywords（" + String(missing.length) + "）"));
    const missingWrap = makeEl("div", "chips");
    if (missing.length === 0) {
      missingWrap.appendChild(makeEl("span", "chip chip-covered", "全部覆盖 · 无缺失"));
    } else {
      missing.forEach(function (word) {
        missingWrap.appendChild(makeEl("span", "chip chip-missing", word));
      });
    }
    section.card.appendChild(missingWrap);

    const covered = Array.isArray(kw.covered_keywords) ? kw.covered_keywords : [];
    if (covered.length > 0) {
      section.card.appendChild(makeEl("div", "chips-label", "已覆盖关键词（" + String(covered.length) + "）"));
      const coveredWrap = makeEl("div", "chips");
      covered.forEach(function (word) {
        coveredWrap.appendChild(makeEl("span", "chip chip-covered", word));
      });
      section.card.appendChild(coveredWrap);
    }
    stack.appendChild(section.card);
  }

  function findCommonDiff(originalText, suggestedText) {
    const a = Array.from(originalText);
    const b = Array.from(suggestedText);
    let prefix = 0;
    while (prefix < a.length && prefix < b.length && a[prefix] === b[prefix]) {
      prefix += 1;
    }
    let aEnd = a.length;
    let bEnd = b.length;
    while (aEnd > prefix && bEnd > prefix && a[aEnd - 1] === b[bEnd - 1]) {
      aEnd -= 1;
      bEnd -= 1;
    }
    return {
      prefix: prefix,
      originalSpans: aEnd > prefix ? [[prefix, aEnd]] : [],
      suggestedSpans: bEnd > prefix ? [[prefix, bEnd]] : [],
      originalLen: a.length,
      suggestedLen: b.length
    };
  }

  function renderReplacementCard(stack, rep, originalInfo, highlightSpans) {
    const section = makeSectionCard("一键替换预览 Title Suggestion", "本地只读对照，不修改已渲染图片");
    section.card.appendChild(makeEl("p", "preview-caption", "原文高亮预览（合并重叠/相邻区间，共 " + String(mergeSpans(highlightSpans, Array.from(originalInfo.text).length).length) + " 段）"));
    const previewBox = makeEl("div", "preview-box");
    previewBox.appendChild(buildHighlightedText(originalInfo.text, highlightSpans));
    section.card.appendChild(previewBox);

    if (originalInfo.approximate) {
      section.card.appendChild(
        makeEl("p", "preview-caption", "提示：报告未单独保存原标题字符串且 manifest 无 title 文本框，以上以建议稿文本承载高亮位置。")
      );
    }

    section.card.appendChild(makeEl("div", "chips-label", "suggested_title 建议标题"));
    const suggestionBox = makeEl("div", "preview-box");
    suggestionBox.textContent = String(rep.suggested_title);
    section.card.appendChild(suggestionBox);

    const row = makeEl("div", "compare-toggle-row");
    const toggleBtn = makeEl("button", "btn-primary");
    toggleBtn.type = "button";
    row.appendChild(toggleBtn);
    row.appendChild(makeEl("span", "diff-note", "纯页面内对照 · 可直接选中复制"));
    section.card.appendChild(row);

    const textarea = makeEl("textarea", "replacement-textarea");
    textarea.readOnly = true;
    textarea.setAttribute("readonly", "readonly");
    textarea.setAttribute("aria-label", "建议标题只读文本");
    textarea.value = String(rep.suggested_title);
    section.card.appendChild(textarea);

    const compareHost = makeEl("div", "compare-host");
    section.card.appendChild(compareHost);

    function drawCompare() {
      toggleBtn.textContent = state.showCompare ? "收起替换对比" : "对比替换建议";
      toggleBtn.setAttribute("aria-expanded", state.showCompare ? "true" : "false");
      compareHost.replaceChildren();
      if (!state.showCompare) {
        return;
      }
      const diff = findCommonDiff(originalInfo.text, rep.suggested_title);
      const compareGrid = makeEl("div", "compare-grid");
      const origPane = makeEl("div", "compare-pane");
      origPane.appendChild(makeEl("div", "compare-label", "原文 Original（" + String(diff.originalLen) + " 字符）"));
      const origBody = makeEl("div", "preview-box");
      origBody.appendChild(buildHighlightedText(originalInfo.text, diff.originalSpans));
      origPane.appendChild(origBody);

      const sugPane = makeEl("div", "compare-pane suggested-pane");
      sugPane.appendChild(makeEl("div", "compare-label", "建议标题 Suggested（" + String(diff.suggestedLen) + " 字符）"));
      const sugBody = makeEl("div", "preview-box");
      sugBody.appendChild(buildHighlightedText(rep.suggested_title, diff.suggestedSpans));
      sugPane.appendChild(sugBody);

      compareGrid.appendChild(origPane);
      compareGrid.appendChild(sugPane);
      compareHost.appendChild(compareGrid);
    }

    toggleBtn.addEventListener("click", function () {
      state.showCompare = !state.showCompare;
      drawCompare();
    });
    drawCompare();
    stack.appendChild(section.card);
  }

  function renderIssues(stack, rep, originalInfo) {
    const issues = Array.isArray(rep.issues) ? rep.issues : [];
    const section = makeSectionCard("问题列表 Issues", "按报告原始顺序渲染（共 " + String(issues.length) + " 条）");

    const summary = makeEl("div", "issue-summary-chips");
    SEVERITIES.forEach(function (sev) {
      const count = issues.filter(function (issue) {
        return safeSeverity(issue.severity) === sev;
      }).length;
      summary.appendChild(makeEl("span", "severity-badge sev-" + sev, sev + " " + String(count)));
    });
    section.head.appendChild(summary);

    if (issues.length === 0) {
      const clean = makeEl("div", "no-issues");
      clean.appendChild(makeEl("div", "no-issues-title", "✓ 未发现合规问题"));
      clean.appendChild(makeEl("div", "no-issues-sub", "No compliance issues in report"));
      section.card.appendChild(clean);
    } else {
      const list = makeEl("div", "issues-list");
      issues.forEach(function (issue) {
        if (!issue) {
          return;
        }
        const sev = safeSeverity(issue.severity);
        const hasArtifactLink = nonEmptyString(issue.related_artifact_id);
        const hasElementLink = nonEmptyString(issue.related_element_id);
        const card = makeEl("article", "issue-card issue-" + sev + (hasArtifactLink ? " issue-clickable" : ""));

        const top = makeEl("div", "issue-top");
        top.appendChild(makeEl("span", "severity-badge sev-" + sev, issue.severity));
        top.appendChild(makeEl("code", "issue-code", issue.code));
        top.appendChild(makeEl("span", "issue-tag", issue.category));
        top.appendChild(makeEl("span", "issue-tag", "field: " + String(issue.field)));
        const deduction = Number(issue.deduction) || 0;
        top.appendChild(
          makeEl("span", "deduction-badge" + (deduction === 0 ? " ded-zero" : ""), deduction === 0 ? "提示" : ("-" + String(deduction)))
        );
        card.appendChild(top);

        card.appendChild(makeEl("p", "issue-message", issue.message_zh));

        if (Array.isArray(issue.spans) && issue.spans.length > 0 && issue.field === "title") {
          const snippet = makeEl("div", "issue-span-preview");
          snippet.appendChild(buildHighlightedText(textForField(issue.field, originalInfo.text), issue.spans));
          card.appendChild(snippet);
        }

        if (Array.isArray(issue.suggestions) && issue.suggestions.length > 0) {
          const sugRow = makeEl("div", "suggestions-row");
          sugRow.appendChild(makeEl("span", "suggestions-label", "建议替换："));
          issue.suggestions.forEach(function (suggestion) {
            sugRow.appendChild(makeEl("span", "suggestion-chip", suggestion));
          });
          card.appendChild(sugRow);
        }

        if (hasArtifactLink || hasElementLink) {
          const links = makeEl("div", "issue-links");
          if (hasArtifactLink) {
            links.appendChild(makeEl("span", "link-chip", "artifact: " + String(issue.related_artifact_id)));
          }
          if (hasElementLink) {
            links.appendChild(makeEl("span", "link-chip", "element: " + String(issue.related_element_id)));
          }
          if (hasArtifactLink) {
            links.appendChild(makeEl("span", "issue-jump-hint", "点击定位画面 ↗"));
          }
          card.appendChild(links);
        }

        if (hasArtifactLink) {
          card.tabIndex = 0;
          card.setAttribute("role", "button");
          card.title = "点击切换到关联图片" + (hasElementLink ? "并高亮对应文本框" : "");
          card.addEventListener("click", function () {
            focusRelatedIssue(issue, card);
          });
          card.addEventListener("keydown", function (event) {
            const key = String(event.key || "").toLowerCase();
            if (key === "enter") {
              event.preventDefault();
              event.stopPropagation();
              focusRelatedIssue(issue, card);
            } else if (key === " " || key === "spacebar") {
              event.preventDefault();
              event.stopPropagation();
              focusRelatedIssue(issue, card);
            }
          });
        }
        list.appendChild(card);
      });
      section.card.appendChild(list);
    }
    stack.appendChild(section.card);
  }

  function focusRelatedIssue(issue, card) {
    const targetArt = findArtifactById(issue.related_artifact_id);
    if (!targetArt) {
      return;
    }
    state.kind = targetArt.kind;
    state.ratio = targetArt.ratio;
    const hasElement = nonEmptyString(issue.related_element_id);
    if (hasElement) {
      state.showTextBoxes = true;
      state.selectedElementId = String(issue.related_element_id);
    } else {
      state.selectedElementId = null;
    }

    renderControls();
    renderStage();
    renderFooter();

    const activeCards = compliancePanelEl.querySelectorAll(".issue-card");
    activeCards.forEach(function (node) {
      node.classList.remove("issue-active");
    });
    if (card) {
      card.classList.add("issue-active");
    }

    if (hasElement) {
      const wanted = String(issue.related_element_id);
      const overlayNodes = stageInner.querySelectorAll("[data-el-id]");
      let targetBox = null;
      overlayNodes.forEach(function (node) {
        if (node.getAttribute("data-el-id") === wanted) {
          targetBox = node;
        }
      });
      if (targetBox) {
        targetBox.classList.add("box-flash");
        try {
          targetBox.scrollIntoView({ behavior: "smooth", block: "center" });
        } catch (_err) {
          targetBox.scrollIntoView();
        }
      }
    }
  }

  function renderManifestMetaCard(stack) {
    const section = makeSectionCard("Manifest 信息", "内嵌清单摘要");
    const box = makeEl("div", "score-facts");
    box.appendChild(makeFactRow("platform", String(manifest.platform)));
    box.appendChild(makeFactRow("product_id", String(manifest.product_id)));
    box.appendChild(makeFactRow("rule_pack", String(manifest.rule_pack_id) + " v" + String(manifest.rule_pack_version)));
    box.appendChild(makeFactRow("seed", String(manifest.seed)));
    box.appendChild(makeFactRow("artifacts", String(artifacts.length)));
    box.appendChild(makeFactRow("内嵌 PNG", String(assets.length)));
    section.card.appendChild(box);
    stack.appendChild(section.card);
  }

  function renderNoReport(stack) {
    const card = makeEl("section", "panel-card");
    const banner = makeEl("div", "empty-report-banner");
    banner.appendChild(makeEl("div", "empty-report-title", "未附加合规报告 / No compliance report attached"));
    banner.appendChild(
      makeEl(
        "div",
        "empty-report-desc",
        "当前审图台仅加载了 manifest 与 PNG 图像，仍可正常使用品类/画幅切换、安全区、三分网格与文本框叠加。若需查看标题体检、关键词、替换建议与可点击问题列表，请在生成时提供 report.json 后重新导出 preview.html。"
      )
    );
    card.appendChild(banner);
    stack.appendChild(card);
  }

  function renderCompliance() {
    compliancePanelEl.replaceChildren();
    const stack = makeEl("div", "panel-stack");
    if (!report) {
      renderNoReport(stack);
      renderManifestMetaCard(stack);
      compliancePanelEl.appendChild(stack);
      return;
    }

    const originalInfo = resolveOriginalTitle(report);
    const issues = Array.isArray(report.issues) ? report.issues : [];
    const highlightSpans = [];
    issues.forEach(function (issue) {
      if (issue && (issue.field === "title" || (Array.isArray(issue.spans) && issue.spans.length > 0))) {
        if (Array.isArray(issue.spans) && issue.spans.length > 0) {
          issue.spans.forEach(function (span) {
            highlightSpans.push(span);
          });
        }
      }
    });

    renderScoreCard(stack, report);
    renderTitleCheckCard(stack, report);
    renderKeywordCard(stack, report);
    renderReplacementCard(stack, report, originalInfo, highlightSpans);
    renderIssues(stack, report, originalInfo);
    compliancePanelEl.appendChild(stack);
  }

  function isEditableTarget(target) {
    if (!target) {
      return false;
    }
    const tag = String(target.tagName || "").toUpperCase();
    return tag === "INPUT" || tag === "TEXTAREA" || Boolean(target.isContentEditable);
  }

  document.addEventListener("keydown", function (event) {
    if (event.ctrlKey || event.metaKey || event.altKey) {
      return;
    }
    if (isEditableTarget(event.target)) {
      return;
    }
    const key = typeof event.key === "string" ? event.key.toLowerCase() : "";
    switch (key) {
      case "1":
        event.preventDefault();
        selectKind("selling_point");
        break;
      case "2":
        event.preventDefault();
        selectKind("color_matrix");
        break;
      case "3":
        event.preventDefault();
        selectKind("sku_compare");
        break;
      case "4":
        event.preventDefault();
        selectKind("geometric_demo");
        break;
      case "g":
        event.preventDefault();
        state.showGrid = !state.showGrid;
        renderControls();
        renderStage();
        break;
      case "s":
        event.preventDefault();
        state.showSafeArea = !state.showSafeArea;
        renderControls();
        renderStage();
        break;
      case "b":
        event.preventDefault();
        state.showTextBoxes = !state.showTextBoxes;
        renderControls();
        renderStage();
        break;
      default:
        break;
    }
  });

  renderHeader();
  renderWarnings();
  renderControls();
  renderStage();
  renderFooter();
  renderCompliance();
})();

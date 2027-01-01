"""Static HTML shell assembly for the self-contained offline review workbench."""

from __future__ import annotations

from pathlib import Path

from src.contracts import PreviewBundle
from src.viewer.escape import escape_json_for_html

ASSETS_DIR = Path(__file__).resolve().parent / "assets"

CSP_CONTENT = (
    "default-src 'none'; img-src data:; style-src 'unsafe-inline'; "
    "script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
)

_STATIC_BODY = """<body>
<header class="app-header">
  <div class="brand-block">
    <div class="brand-mark" aria-hidden="true">▦</div>
    <div class="brand-copy">
      <h1 id="page-title"></h1>
      <p class="brand-subtitle">离线自包含审图工作台 · Offline Review Workbench</p>
    </div>
  </div>
  <div id="header-badges" class="header-badges" aria-label="评分与平台概览"></div>
</header>
<main class="app-shell">
  <section id="warnings-region" class="warnings-region" aria-live="polite"></section>
  <div class="workspace-grid">
    <section class="workbench-column" aria-label="图像审图工作台">
      <div class="card toolbar-card">
        <div class="toolbar-row toolbar-primary">
          <div id="kind-tabs" class="kind-tabs" role="tablist" aria-label="图片品类"></div>
          <div id="ratio-switch" class="segmented-control" role="group" aria-label="画幅比例"></div>
        </div>
        <div class="toolbar-row toolbar-secondary">
          <div id="overlay-controls" class="toggle-group" role="group" aria-label="叠加层开关"></div>
          <div id="zoom-controls" class="segmented-control" role="group" aria-label="缩放模式"></div>
        </div>
        <div class="shortcut-strip">
          <span><kbd>1</kbd>–<kbd>4</kbd> 切换品类</span>
          <span><kbd>S</kbd> 安全区</span>
          <span><kbd>G</kbd> 三分网格</span>
          <span><kbd>B</kbd> 文本框</span>
          <span>点击右侧关联问题可定位对应图片与文本框</span>
        </div>
      </div>
      <div class="card stage-card">
        <div id="stage-meta" class="stage-meta"></div>
        <div id="stage-viewport" class="stage-viewport">
          <div id="stage-inner" class="stage-inner"></div>
        </div>
        <div id="box-inspector" class="box-inspector" hidden></div>
      </div>
    </section>
    <aside id="compliance-panel" class="compliance-panel" aria-label="合规体检面板"></aside>
  </div>
</main>
<footer class="app-footer">
  <span class="footer-brand">shopcard-forge offline review</span>
  <span id="footer-path" class="footer-path"></span>
</footer>"""


def _read_asset(filename: str) -> str:
    raw = (ASSETS_DIR / filename).read_bytes().decode("utf-8")
    return raw.replace("\r\n", "\n").replace("\r", "\n").strip("\n")


def build_workbench_document(bundle: PreviewBundle) -> str:
    """Return a deterministic, LF-only HTML document embedding ``bundle``."""
    css = _read_asset("workbench.css")
    script = _read_asset("workbench.js")
    payload = escape_json_for_html(bundle.to_dict())
    parts = [
        "<!DOCTYPE html>",
        '<html lang="zh-CN">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f'<meta http-equiv="Content-Security-Policy" content="{CSP_CONTENT}">',
        "<title>shopcard-forge</title>",
        "<style>",
        css,
        "</style>",
        "</head>",
        _STATIC_BODY,
        f'<script id="scf-data" type="application/json">{payload}</script>',
        "<script>",
        script,
        "</script>",
        "</body>",
        "</html>",
    ]
    html = "\n".join(parts)
    html = html.replace("\r\n", "\n").replace("\r", "\n")
    return html.rstrip("\n") + "\n"

#!/usr/bin/env python3
"""基于 Python AST 自动扫描仓库源码，生成单文件交互式架构与调用链图谱（docs/code-map.html）。"""

from __future__ import annotations

import argparse
import ast
from datetime import datetime
import json
from pathlib import Path
from typing import Any

# 分层架构展示顺序与中文标签
LAYER_META: dict[str, dict[str, Any]] = {
    "entry": {"title": "入口与脚本层 (CLI / Scripts)", "order": 0, "color": "#60a5fa"},
    "spec": {"title": "曲风契约层 (spec)", "order": 1, "color": "#c084fc"},
    "music": {"title": "确定性编曲算子层 (music)", "order": 2, "color": "#34d399"},
    "bridge": {"title": "DAW 桥接与渲染层 (bridge)", "order": 3, "color": "#fbbf24"},
    "audio_flip": {"title": "音频 Flip 管线层 (audio_flip)", "order": 4, "color": "#f472b6"},
    "verify": {"title": "听觉体检闭环层 (verify)", "order": 5, "color": "#fb7185"},
}


def _first_line(doc: str | None) -> str:
    """提取 docstring 首行作为简明中文说明。"""
    if not doc:
        return "（暂无说明）"
    return doc.strip().splitlines()[0].strip()


def _format_arg(arg: ast.arg) -> str:
    """将 AST 参数节点格式化为可读签名片段。"""
    if arg.annotation is None:
        return arg.arg
    return f"{arg.arg}: {ast.unparse(arg.annotation)}"


def _format_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """构建函数或方法的精简签名字符串。"""
    parts = [_format_arg(a) for a in node.args.args if a.arg != "self"]
    if node.args.kwonlyargs:
        parts.append("*")
        parts.extend(_format_arg(a) for a in node.args.kwonlyargs)
    ret = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    return f"({', '.join(parts)}){ret}"


def _extract_calls(node: ast.AST) -> list[str]:
    """提取函数体内直接调用的函数/方法名（去重保序）。"""
    seen: list[str] = []
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        func = child.func
        if isinstance(func, ast.Name):
            name = func.id
        elif isinstance(func, ast.Attribute):
            name = func.attr
        else:
            continue
        if name not in seen and not name.startswith("__"):
            seen.append(name)
    return seen


def _classify_layer(rel_path: str) -> str:
    """根据相对路径归属到架构分层。"""
    if rel_path.startswith("scripts/") or rel_path in ("src/sonaloom/cli.py", "src/sonaloom/__init__.py"):
        return "entry"
    parts = Path(rel_path).parts
    if len(parts) >= 3 and parts[0] == "src" and parts[1] == "sonaloom":
        sub = parts[2]
        if sub in LAYER_META:
            return sub
    return "entry"


def _module_name_from_path(rel_path: str) -> str:
    """将仓库相对路径转换为 Python 模块名。"""
    path = Path(rel_path)
    if path.parts[0] == "src":
        path = Path(*path.parts[1:])
    if path.name == "__init__.py":
        return ".".join(path.parts[:-1])
    return ".".join(path.with_suffix("").parts)


def parse_python_file(file_path: Path, repo_root: Path) -> dict[str, Any]:
    """使用 AST 解析单个 Python 文件的模块说明、依赖、类与函数结构。"""
    source = file_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(file_path))
    rel_path = file_path.relative_to(repo_root).as_posix()
    module_name = _module_name_from_path(rel_path)

    internal_imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("sonaloom"):
            if node.module not in internal_imports:
                internal_imports.append(node.module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("sonaloom") and alias.name not in internal_imports:
                    internal_imports.append(alias.name)

    classes: list[dict[str, Any]] = []
    functions: list[dict[str, Any]] = []

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            fields: list[str] = []
            methods: list[dict[str, Any]] = []
            for item in node.body:
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    fields.append(f"{item.target.id}: {ast.unparse(item.annotation)}")
                elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    methods.append(
                        {
                            "name": item.name,
                            "line": item.lineno,
                            "signature": _format_signature(item),
                            "doc": _first_line(ast.get_docstring(item)),
                            "calls": _extract_calls(item),
                        }
                    )
            classes.append(
                {
                    "name": node.name,
                    "line": node.lineno,
                    "bases": [ast.unparse(b) for b in node.bases],
                    "doc": _first_line(ast.get_docstring(node)),
                    "fields": fields,
                    "methods": methods,
                }
            )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(
                {
                    "name": node.name,
                    "line": node.lineno,
                    "signature": _format_signature(node),
                    "doc": _first_line(ast.get_docstring(node)),
                    "calls": _extract_calls(node),
                }
            )

    return {
        "rel_path": rel_path,
        "abs_path": str(file_path.resolve()),
        "module": module_name,
        "layer": _classify_layer(rel_path),
        "lines": len(source.splitlines()),
        "doc": _first_line(ast.get_docstring(tree)),
        "imports": internal_imports,
        "classes": classes,
        "functions": functions,
    }


def _resolve_flow_steps(
    flows_raw: list[dict[str, Any]],
    files_by_rel: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """把 flows.json 中的业务步骤与 AST 扫描出的真实符号、行号与中文说明绑定。"""
    resolved_flows: list[dict[str, Any]] = []
    for flow in flows_raw:
        steps: list[dict[str, Any]] = []
        for step in flow["steps"]:
            file_info = files_by_rel.get(step["file"])
            symbol_name = step["symbol"]
            line = 1
            signature = ""
            doc = ""
            resolved = False

            if file_info:
                if "." in symbol_name:
                    cls_name, method_name = symbol_name.split(".", 1)
                    for cls in file_info["classes"]:
                        if cls["name"] == cls_name:
                            for m in cls["methods"]:
                                if m["name"] == method_name:
                                    line = m["line"]
                                    signature = m["signature"]
                                    doc = m["doc"]
                                    resolved = True
                else:
                    for fn in file_info["functions"]:
                        if fn["name"] == symbol_name:
                            line = fn["line"]
                            signature = fn["signature"]
                            doc = fn["doc"]
                            resolved = True

            steps.append(
                {
                    "stage": step["stage"],
                    "file": step["file"],
                    "abs_path": file_info["abs_path"] if file_info else "",
                    "symbol": symbol_name,
                    "line": line,
                    "signature": signature,
                    "doc": doc,
                    "io": step["io"],
                    "resolved": resolved,
                }
            )

        resolved_flows.append(
            {
                "id": flow["id"],
                "name": flow["name"],
                "summary": flow["summary"],
                "trigger": flow["trigger"],
                "steps": steps,
            }
        )
    return resolved_flows


def build_code_map_data(repo_root: Path, flows_path: Path | None = None) -> dict[str, Any]:
    """扫描仓库源码与业务链路配置，输出完整的代码地图 JSON 数据。"""
    targets: list[Path] = []
    for base in (repo_root / "src" / "sonaloom", repo_root / "scripts"):
        if base.exists():
            targets.extend(sorted(p for p in base.rglob("*.py") if p.name != "generate_code_map.py"))

    files = [parse_python_file(p, repo_root) for p in targets]
    files_by_rel = {f["rel_path"]: f for f in files}
    module_to_rel = {f["module"]: f["rel_path"] for f in files}

    # 计算文件级内部依赖边 (source_rel -> target_rel)
    edges: list[dict[str, str]] = []
    for f in files:
        for imp in f["imports"]:
            target_rel = module_to_rel.get(imp)
            if target_rel and target_rel != f["rel_path"]:
                edges.append({"source": f["rel_path"], "target": target_rel})

    flows_raw: list[dict[str, Any]] = []
    if flows_path and flows_path.exists():
        flows_raw = json.loads(flows_path.read_text(encoding="utf-8")).get("flows", [])

    total_classes = sum(len(f["classes"]) for f in files)
    total_methods = sum(
        len(f["functions"]) + sum(len(c["methods"]) for c in f["classes"]) for f in files
    )

    return {
        "project": repo_root.name,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "stats": {
            "files": len(files),
            "classes": total_classes,
            "functions_and_methods": total_methods,
            "edges": len(edges),
        },
        "layers": LAYER_META,
        "files": files,
        "edges": edges,
        "flows": _resolve_flow_steps(flows_raw, files_by_rel),
    }


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>SonaLoom 交互式架构与调用链图谱</title>
<style>
  :root {
    --bg: #0f172a;
    --panel: #1e293b;
    --panel-soft: #162033;
    --border: #334155;
    --text: #e2e8f0;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --ok: #34d399;
    --warn: #fbbf24;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "SF Pro Text", "Segoe UI", sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.55;
  }
  header {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 16px 24px;
    border-bottom: 1px solid var(--border);
    background: #0b1220;
    position: sticky;
    top: 0;
    z-index: 20;
  }
  .brand h1 { margin: 0; font-size: 18px; letter-spacing: 0.3px; }
  .brand .sub { font-size: 12px; color: var(--muted); margin-top: 2px; }
  .tabs { display: flex; gap: 8px; }
  .tab-btn {
    border: 1px solid var(--border);
    background: var(--panel);
    color: var(--text);
    padding: 7px 14px;
    border-radius: 8px;
    cursor: pointer;
    font-size: 13px;
    font-weight: 500;
  }
  .tab-btn.active {
    background: var(--accent);
    color: #082f49;
    border-color: var(--accent);
  }
  .stats { display: flex; gap: 10px; font-size: 12px; color: var(--muted); }
  .stat-pill {
    background: var(--panel);
    border: 1px solid var(--border);
    padding: 4px 10px;
    border-radius: 999px;
  }
  .main { display: grid; grid-template-columns: 1fr 420px; min-height: calc(100vh - 70px); }
  .main.full { grid-template-columns: 1fr; }
  .canvas-area { padding: 20px 24px; overflow: auto; }
  .detail-pane {
    border-left: 1px solid var(--border);
    background: var(--panel-soft);
    padding: 18px 20px;
    overflow-y: auto;
    max-height: calc(100vh - 70px);
    position: sticky;
    top: 70px;
  }
  .search-bar {
    width: 100%;
    padding: 10px 14px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: var(--panel);
    color: var(--text);
    font-size: 14px;
    margin-bottom: 16px;
  }
  .layer-group {
    margin-bottom: 18px;
    border: 1px solid var(--border);
    border-radius: 12px;
    background: rgba(30, 41, 59, 0.45);
    padding: 14px 16px;
  }
  .layer-title {
    font-size: 13px;
    font-weight: 700;
    margin-bottom: 10px;
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }
  .file-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
    gap: 10px;
  }
  .file-card {
    border: 1px solid var(--border);
    background: var(--panel);
    border-radius: 10px;
    padding: 11px 13px;
    cursor: pointer;
    transition: transform 0.12s, border-color 0.12s, background 0.12s;
  }
  .file-card:hover { transform: translateY(-1px); border-color: var(--accent); }
  .file-card.selected { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
  .file-card.upstream { border-color: var(--ok); background: rgba(52, 211, 153, 0.10); }
  .file-card.downstream { border-color: var(--warn); background: rgba(251, 191, 36, 0.10); }
  .file-name { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13px; font-weight: 600; color: #f8fafc; }
  .file-doc { font-size: 12px; color: var(--muted); margin-top: 4px; }
  .file-meta { font-size: 11px; color: #64748b; margin-top: 6px; display: flex; gap: 10px; }
  .legend { font-size: 12px; color: var(--muted); margin-bottom: 14px; display: flex; gap: 16px; flex-wrap: wrap; }
  .legend span { display: inline-flex; align-items: center; gap: 6px; }
  .badge {
    display: inline-block;
    font-size: 11px;
    padding: 2px 7px;
    border-radius: 6px;
    background: #0f172a;
    border: 1px solid var(--border);
    color: var(--muted);
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  }
  .btn-row { display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap; }
  .mini-btn {
    font-size: 11px;
    padding: 3px 8px;
    border-radius: 6px;
    border: 1px solid var(--border);
    background: var(--panel);
    color: var(--accent);
    text-decoration: none;
    cursor: pointer;
  }
  .mini-btn:hover { border-color: var(--accent); }
  .section-h { font-size: 12px; text-transform: uppercase; letter-spacing: 0.6px; color: var(--muted); margin: 16px 0 8px; }
  .symbol-card {
    border: 1px solid var(--border);
    background: var(--panel);
    border-radius: 8px;
    padding: 10px 12px;
    margin-bottom: 8px;
  }
  .sym-title { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 13px; color: #f8fafc; word-break: break-all; }
  .sym-sig { color: var(--accent); font-weight: 400; }
  .sym-doc { font-size: 12px; color: #cbd5e1; margin-top: 4px; }
  .calls-row { margin-top: 6px; display: flex; flex-wrap: wrap; gap: 4px; }
  .flow-layout { display: grid; grid-template-columns: 300px 1fr; gap: 20px; }
  .flow-item {
    border: 1px solid var(--border);
    background: var(--panel);
    border-radius: 10px;
    padding: 12px;
    margin-bottom: 10px;
    cursor: pointer;
  }
  .flow-item.active { border-color: var(--accent); background: rgba(56, 189, 248, 0.12); }
  .flow-step {
    border: 1px solid var(--border);
    background: var(--panel);
    border-radius: 10px;
    padding: 13px 16px;
    position: relative;
  }
  .flow-arrow { text-align: center; color: var(--accent); font-size: 18px; margin: 4px 0; }
  .io-box {
    margin-top: 6px;
    padding: 6px 10px;
    background: #0f172a;
    border-left: 3px solid var(--ok);
    border-radius: 4px;
    font-size: 12px;
    color: #cbd5e1;
  }
  .hidden { display: none !important; }
  .toast {
    position: fixed;
    bottom: 20px;
    right: 20px;
    background: var(--ok);
    color: #052e16;
    padding: 8px 14px;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 600;
    opacity: 0;
    transition: opacity 0.2s;
    pointer-events: none;
  }
  .toast.show { opacity: 1; }
  @media (max-width: 980px) {
    .main, .flow-layout { grid-template-columns: 1fr; }
    .detail-pane { position: static; max-height: none; border-left: none; border-top: 1px solid var(--border); }
  }
</style>
</head>
<body>
<header>
  <div class="brand">
    <h1>SonaLoom 交互式架构与调用链图谱</h1>
    <div class="sub" id="genMeta"></div>
  </div>
  <div class="tabs">
    <button class="tab-btn active" data-tab="arch">1. 分层架构与依赖</button>
    <button class="tab-btn" data-tab="flows">2. 业务功能链路</button>
    <button class="tab-btn" data-tab="catalog">3. 全量类/方法检索</button>
  </div>
  <div class="stats" id="statsBar"></div>
</header>

<div class="main" id="mainLayout">
  <div class="canvas-area">
    <div id="view-arch">
      <div class="legend">
        <span><i class="dot" style="background:var(--accent)"></i> 当前选中文件</span>
        <span><i class="dot" style="background:var(--ok)"></i> 上游调用方（谁导入了它）</span>
        <span><i class="dot" style="background:var(--warn)"></i> 下游依赖方（它导入了谁）</span>
        <span>点击任意文件卡片，在右侧查看全部类、方法与内部调用关系</span>
      </div>
      <div id="archLayers"></div>
    </div>

    <div id="view-flows" class="hidden">
      <div class="flow-layout">
        <div id="flowList"></div>
        <div id="flowDetail"></div>
      </div>
    </div>

    <div id="view-catalog" class="hidden">
      <input class="search-bar" id="searchInput" placeholder="按中文说明、文件名、类名或方法名搜索（如：滑音 / BeatSpec / AbletonMcpAdapter / set_tempo）..." />
      <div id="catalogList"></div>
    </div>
  </div>

  <aside class="detail-pane" id="detailPane"></aside>
</div>

<div class="toast" id="toast">已复制到剪贴板</div>

<script id="code-map-data" type="application/json">__CODE_MAP_JSON__</script>
<script>
const DATA = JSON.parse(document.getElementById("code-map-data").textContent);
const fileMap = Object.fromEntries(DATA.files.map(f => [f.rel_path, f]));
let selectedFile = DATA.files.find(f => f.rel_path === "src/sonaloom/cli.py")?.rel_path || DATA.files[0]?.rel_path;
let activeFlowId = DATA.flows[0]?.id || null;

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]));
}

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 1600);
}

function copyLoc(relPath, line) {
  const text = `${relPath}:${line}`;
  navigator.clipboard?.writeText(text).then(() => showToast(`已复制 ${text}`));
}

function ideaUrl(absPath, line) {
  return `idea://open?file=${encodeURIComponent(absPath)}&line=${line}`;
}

function renderHeader() {
  document.getElementById("genMeta").textContent = `由 Python AST 自动扫描生成 · 更新时间：${DATA.generated_at}`;
  const s = DATA.stats;
  document.getElementById("statsBar").innerHTML = `
    <span class="stat-pill">文件 ${s.files}</span>
    <span class="stat-pill">类 ${s.classes}</span>
    <span class="stat-pill">函数/方法 ${s.functions_and_methods}</span>
    <span class="stat-pill">内部依赖 ${s.edges}</span>
  `;
}

function getRelations(relPath) {
  const upstream = new Set(DATA.edges.filter(e => e.target === relPath).map(e => e.source));
  const downstream = new Set(DATA.edges.filter(e => e.source === relPath).map(e => e.target));
  return { upstream, downstream };
}

function renderArch() {
  const container = document.getElementById("archLayers");
  const { upstream, downstream } = getRelations(selectedFile);
  const layers = Object.entries(DATA.layers).sort((a, b) => a[1].order - b[1].order);

  container.innerHTML = layers.map(([layerKey, meta]) => {
    const layerFiles = DATA.files.filter(f => f.layer === layerKey);
    if (!layerFiles.length) return "";
    const cards = layerFiles.map(f => {
      const cls = [
        "file-card",
        f.rel_path === selectedFile ? "selected" : "",
        upstream.has(f.rel_path) ? "upstream" : "",
        downstream.has(f.rel_path) ? "downstream" : "",
      ].filter(Boolean).join(" ");
      const fnCount = f.functions.length + f.classes.reduce((acc, c) => acc + c.methods.length, 0);
      return `
        <div class="${cls}" onclick="selectFile('${esc(f.rel_path)}')">
          <div class="file-name">${esc(f.rel_path)}</div>
          <div class="file-doc">${esc(f.doc)}</div>
          <div class="file-meta">
            <span>类 ${f.classes.length}</span>
            <span>方法/函数 ${fnCount}</span>
            <span>${f.lines} 行</span>
          </div>
        </div>
      `;
    }).join("");
    return `
      <div class="layer-group">
        <div class="layer-title"><i class="dot" style="background:${meta.color}"></i>${esc(meta.title)}</div>
        <div class="file-grid">${cards}</div>
      </div>
    `;
  }).join("");
}

function renderDetail(relPath) {
  const pane = document.getElementById("detailPane");
  const f = fileMap[relPath];
  if (!f) { pane.innerHTML = ""; return; }
  const { upstream, downstream } = getRelations(relPath);

  const relButtons = (set, emptyText) => {
    if (!set.size) return `<span class="badge">${emptyText}</span>`;
    return [...set].map(p => `<button class="mini-btn" onclick="selectFile('${esc(p)}')">${esc(p)}</button>`).join(" ");
  };

  const classesHtml = f.classes.map(c => {
    const fields = c.fields.length ? `<div class="calls-row">${c.fields.map(fd => `<span class="badge">${esc(fd)}</span>`).join("")}</div>` : "";
    const methods = c.methods.map(m => `
      <div style="margin-top:8px; padding-top:8px; border-top:1px dashed var(--border);">
        <div class="sym-title">def ${esc(m.name)}<span class="sym-sig">${esc(m.signature)}</span></div>
        <div class="sym-doc">${esc(m.doc)}</div>
        <div class="btn-row">
          <a class="mini-btn" href="${ideaUrl(f.abs_path, m.line)}">IDEA 第 ${m.line} 行</a>
          <button class="mini-btn" onclick="copyLoc('${esc(f.rel_path)}', ${m.line})">复制位置</button>
        </div>
        ${m.calls.length ? `<div class="calls-row">${m.calls.slice(0, 8).map(cl => `<span class="badge">→ ${esc(cl)}()</span>`).join("")}</div>` : ""}
      </div>
    `).join("");
    return `
      <div class="symbol-card">
        <div class="sym-title">class ${esc(c.name)}${c.bases.length ? `<span class="sym-sig">(${esc(c.bases.join(", "))})</span>` : ""}</div>
        <div class="sym-doc">${esc(c.doc)}</div>
        <div class="btn-row">
          <a class="mini-btn" href="${ideaUrl(f.abs_path, c.line)}">IDEA 第 ${c.line} 行</a>
          <button class="mini-btn" onclick="copyLoc('${esc(f.rel_path)}', ${c.line})">复制位置</button>
        </div>
        ${fields}
        ${methods}
      </div>
    `;
  }).join("");

  const funcsHtml = f.functions.map(fn => `
    <div class="symbol-card">
      <div class="sym-title">def ${esc(fn.name)}<span class="sym-sig">${esc(fn.signature)}</span></div>
      <div class="sym-doc">${esc(fn.doc)}</div>
      <div class="btn-row">
        <a class="mini-btn" href="${ideaUrl(f.abs_path, fn.line)}">IDEA 第 ${fn.line} 行</a>
        <button class="mini-btn" onclick="copyLoc('${esc(f.rel_path)}', ${fn.line})">复制位置</button>
      </div>
      ${fn.calls.length ? `<div class="calls-row">${fn.calls.slice(0, 8).map(cl => `<span class="badge">→ ${esc(cl)}()</span>`).join("")}</div>` : ""}
    </div>
  `).join("");

  pane.innerHTML = `
    <div class="sym-title" style="font-size:15px;">${esc(f.rel_path)}</div>
    <div class="sym-doc" style="margin-top:6px;">${esc(f.doc)}</div>
    <div class="btn-row">
      <a class="mini-btn" href="${ideaUrl(f.abs_path, 1)}">在 IDEA 中打开文件</a>
      <button class="mini-btn" onclick="copyLoc('${esc(f.rel_path)}', 1)">复制路径</button>
      <span class="badge">${esc(f.module)}</span>
    </div>

    <div class="section-h">上游调用方（被谁依赖）</div>
    <div class="btn-row">${relButtons(upstream, "无（顶层入口）")}</div>

    <div class="section-h">下游依赖方（依赖谁）</div>
    <div class="btn-row">${relButtons(downstream, "无内部模块依赖")}</div>

    ${f.classes.length ? `<div class="section-h">类定义 (${f.classes.length})</div>${classesHtml}` : ""}
    ${f.functions.length ? `<div class="section-h">顶层函数 (${f.functions.length})</div>${funcsHtml}` : ""}
  `;
}

function selectFile(relPath) {
  selectedFile = relPath;
  renderArch();
  renderDetail(relPath);
}

function renderFlows() {
  const listEl = document.getElementById("flowList");
  const detailEl = document.getElementById("flowDetail");

  listEl.innerHTML = DATA.flows.map(fl => `
    <div class="flow-item ${fl.id === activeFlowId ? "active" : ""}" onclick="selectFlow('${esc(fl.id)}')">
      <div style="font-weight:600; font-size:14px;">${esc(fl.name)}</div>
      <div class="file-doc">${esc(fl.summary)}</div>
      <div style="margin-top:6px;"><span class="badge">${fl.steps.length} 个关键节点</span></div>
    </div>
  `).join("");

  const flow = DATA.flows.find(f => f.id === activeFlowId);
  if (!flow) { detailEl.innerHTML = ""; return; }

  const stepsHtml = flow.steps.map((st, idx) => `
    ${idx > 0 ? `<div class="flow-arrow">↓</div>` : ""}
    <div class="flow-step">
      <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
        <strong>${esc(st.stage)}</strong>
        <span class="badge">${st.resolved ? "AST 已对齐" : "待对齐"} · ${esc(st.file)}:${st.line}</span>
      </div>
      <div class="sym-title" style="margin-top:6px;">${esc(st.symbol)}<span class="sym-sig">${esc(st.signature)}</span></div>
      <div class="sym-doc">${esc(st.doc)}</div>
      <div class="io-box">数据流转：${esc(st.io)}</div>
      <div class="btn-row">
        <a class="mini-btn" href="${ideaUrl(st.abs_path, st.line)}">IDEA 第 ${st.line} 行</a>
        <button class="mini-btn" onclick="copyLoc('${esc(st.file)}', ${st.line})">复制位置</button>
        <button class="mini-btn" onclick="jumpToArchFile('${esc(st.file)}')">在架构图中定位</button>
      </div>
    </div>
  `).join("");

  detailEl.innerHTML = `
    <div style="margin-bottom:14px;">
      <h2 style="margin:0 0 6px; font-size:17px;">${esc(flow.name)}</h2>
      <div class="file-doc" style="font-size:13px;">${esc(flow.summary)}</div>
      <div style="margin-top:8px;"><span class="badge">触发方式：${esc(flow.trigger)}</span></div>
    </div>
    ${stepsHtml}
  `;
}

function selectFlow(id) {
  activeFlowId = id;
  renderFlows();
}

function jumpToArchFile(relPath) {
  switchTab("arch");
  selectFile(relPath);
}

function renderCatalog(query = "") {
  const q = query.trim().toLowerCase();
  const rows = [];
  for (const f of DATA.files) {
    const items = [];
    for (const c of f.classes) {
      if (!q || `${f.rel_path} ${c.name} ${c.doc}`.toLowerCase().includes(q)) {
        items.push({ kind: "class", name: c.name, sig: "", line: c.line, doc: c.doc });
      }
      for (const m of c.methods) {
        if (!q || `${f.rel_path} ${c.name}.${m.name} ${m.doc}`.toLowerCase().includes(q)) {
          items.push({ kind: "method", name: `${c.name}.${m.name}`, sig: m.signature, line: m.line, doc: m.doc });
        }
      }
    }
    for (const fn of f.functions) {
      if (!q || `${f.rel_path} ${fn.name} ${fn.doc}`.toLowerCase().includes(q)) {
        items.push({ kind: "func", name: fn.name, sig: fn.signature, line: fn.line, doc: fn.doc });
      }
    }
    if (items.length) {
      rows.push(`
        <div class="layer-group">
          <div class="layer-title">
            <span class="file-name">${esc(f.rel_path)}</span>
            <span class="file-doc" style="margin:0;">— ${esc(f.doc)}</span>
          </div>
          ${items.map(it => `
            <div class="symbol-card">
              <div class="sym-title"><span class="badge">${it.kind}</span> ${esc(it.name)}<span class="sym-sig">${esc(it.sig)}</span></div>
              <div class="sym-doc">${esc(it.doc)}</div>
              <div class="btn-row">
                <a class="mini-btn" href="${ideaUrl(f.abs_path, it.line)}">IDEA 第 ${it.line} 行</a>
                <button class="mini-btn" onclick="copyLoc('${esc(f.rel_path)}', ${it.line})">复制位置</button>
              </div>
            </div>
          `).join("")}
        </div>
      `);
    }
  }
  document.getElementById("catalogList").innerHTML = rows.join("") || `<div class="file-doc">没有匹配的结果。</div>`;
}

function switchTab(tab) {
  document.querySelectorAll(".tab-btn").forEach(b => b.classList.toggle("active", b.dataset.tab === tab));
  document.getElementById("view-arch").classList.toggle("hidden", tab !== "arch");
  document.getElementById("view-flows").classList.toggle("hidden", tab !== "flows");
  document.getElementById("view-catalog").classList.toggle("hidden", tab !== "catalog");
  const showDetail = tab === "arch";
  document.getElementById("detailPane").classList.toggle("hidden", !showDetail);
  document.getElementById("mainLayout").classList.toggle("full", !showDetail);
}

document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});
document.getElementById("searchInput").addEventListener("input", e => renderCatalog(e.target.value));

renderHeader();
renderArch();
renderDetail(selectedFile);
renderFlows();
renderCatalog();
</script>
</body>
</html>
"""


def generate_html(data: dict[str, Any]) -> str:
    """将代码地图 JSON 注入单文件 HTML 模板。"""
    payload = json.dumps(data, ensure_ascii=False).replace("</script>", "<\\/script>")
    return HTML_TEMPLATE.replace("__CODE_MAP_JSON__", payload)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="扫描仓库 AST 并生成交互式架构图谱 HTML")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]), help="仓库根目录")
    parser.add_argument("--flows", default="docs/flows.json", help="业务链路配置文件相对路径")
    parser.add_argument("--out", default="docs/code-map.html", help="输出 HTML 相对路径")
    args = parser.parse_args(argv)

    repo_root = Path(args.root).resolve()
    flows_path = repo_root / args.flows
    out_path = repo_root / args.out

    data = build_code_map_data(repo_root, flows_path=flows_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(generate_html(data), encoding="utf-8")

    print(
        json.dumps(
            {
                "output": str(out_path),
                "stats": data["stats"],
                "flows": len(data["flows"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

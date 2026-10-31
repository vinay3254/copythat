import{i as e,n as t,r as n,t as r}from"./index-BVOr1Si3.js";var i=e(n(),1),a=`<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CopyThat Pipeline with MCP</title>
<style>
/* Same palette and typography as the workspace; parent supplies active theme. */
:root {
  --chrome: #F8F0E1;
  --side: #fffaf0;
  --side-line: #c9bda8;
  --side-text: #041B4A;
  --canvas: #F8F0E1;
  --card: #fffaf0;
  --ink: #041B4A;
  --muted: #47546b;
  --line: #c9bda8;
  --wire: #8a806b;
  --blue: #041B4A;
  --on-primary: #F8F0E1;
  --head-grey: #eee4d1;
  --head-blue: #e7dcc8;
  --head-pink: #e7dcc8;
  --head-teal: #eee4d1;
  --teal: #216044;
  --pink-ink: #041B4A;
  --ok: #216044;
  --info: #245783;
  --warn: #795006;
  --bad: #9b3030;
  --font-display: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
  --font-body: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
  --font-mono: ui-monospace, "SF Mono", Menlo, monospace;
  color-scheme: light;
}
* { box-sizing: border-box; }
html, body { height: 100%; margin: 0; }
body { background: var(--chrome); color: var(--ink); font: 14px/1.45 var(--font-body); -webkit-font-smoothing: antialiased; }
button { font: inherit; color: inherit; background: none; border: 0; cursor: pointer; }
:focus-visible { outline: 2px solid var(--blue); outline-offset: 2px; }
code, .mono { font-family: var(--font-mono); font-size: 12px; }

.app { height: 100%; display: grid; grid-template-rows: 52px minmax(0, 1fr); grid-template-columns: 236px minmax(0, 1fr) 320px; }

/* top bar */
.top { border-bottom: 1px solid var(--line); grid-column: 1 / -1; display: flex; align-items: center; gap: 6px; padding: 0 10px 0 0; background: var(--chrome); color: var(--ink); }
.brand { width: 236px; height: 100%; display: flex; align-items: center; gap: 10px; padding: 0 18px; background: var(--side); font-weight: 600; letter-spacing: -.01em; }
.brand-logo { width: 30px; height: 30px; border-radius: 8px; object-fit: cover; }
.crumbs { display: flex; align-items: center; gap: 8px; padding-left: 18px; font-size: 13.5px; color: var(--muted); min-width: 0; }
.crumbs b { color: var(--ink); font-weight: 600; white-space: nowrap; }
.spacer { flex: 1; }
.top .chip-dark { display: inline-flex; align-items: center; gap: 8px; height: 34px; padding: 0 14px; border-radius: 9px; background: var(--head-grey); font-size: 13px; color: var(--ink); white-space: nowrap; }
.top .run { background: var(--blue); color: var(--on-primary); font-weight: 600; }
.top .run:disabled { opacity: .5; cursor: default; }
.node.not-observed { opacity: .48; }
.ins-sec, .kv dd { overflow-wrap: anywhere; }
.top .run:hover { background: var(--ink); }
.top .run[aria-pressed="true"] { background: var(--ink); }

/* sidebar */
.side { border-right: 1px solid var(--line); background: var(--side); color: var(--side-text); overflow-y: auto; padding: 18px 14px; display: flex; flex-direction: column; gap: 22px; }
.side h2 { margin: 0 0 8px 6px; font-size: 12.5px; font-weight: 500; color: var(--muted); }
.side-list { display: flex; flex-direction: column; gap: 2px; }
.side-item { display: flex; align-items: center; gap: 10px; padding: 7px 10px; border-radius: 8px; font-size: 13.5px; text-align: left; width: 100%; }
.side-item:hover { background: var(--head-grey); }
.side-item.active { background: var(--head-blue); color: var(--ink); }
.side-item .count { margin-left: auto; font: 11.5px var(--font-mono); color: var(--muted); }
.src { display: flex; align-items: center; gap: 9px; padding: 5px 10px; font-size: 13px; border-radius: 8px; }
.src .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--ok); flex-shrink: 0; }
.src.off .dot { background: var(--muted); }
.src.off { color: var(--muted); }
.src .state { margin-left: auto; font: 11px var(--font-mono); color: var(--muted); }
.src.mcp .name::after { content: "MCP"; margin-left: 7px; padding: 1px 5px; border-radius: 4px; font: 500 9.5px var(--font-mono); color: var(--teal); background: var(--head-teal); vertical-align: 1px; }
.side-note { font-size: 12px; color: var(--muted); padding: 0 10px; }

/* canvas */
.canvas { position: relative; background: var(--canvas); overflow: auto; }
.world { position: relative; width: 1300px; height: 800px; margin-left: 84px; transform-origin: 0 0; }
.palette { position: sticky; top: 14px; left: 14px; float: left; z-index: 5; display: flex; flex-direction: column; gap: 4px; padding: 8px 6px; margin: 14px 0 0 14px; background: var(--card); border-radius: 12px; box-shadow: 0 1px 2px rgba(0,0,0,.05); }
.palette div { width: 58px; display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 7px 0; font-size: 11px; color: var(--muted); }
.palette svg { color: var(--ink); }
.dock { position: sticky; left: 14px; bottom: 14px; z-index: 5; display: inline-flex; align-items: center; gap: 4px; padding: 6px; margin: 0 0 14px 14px; background: var(--card); border-radius: 12px; box-shadow: 0 1px 2px rgba(0,0,0,.05); }
.dock button { height: 32px; min-width: 32px; padding: 0 8px; border-radius: 8px; display: inline-flex; align-items: center; justify-content: center; gap: 6px; font-size: 12.5px; color: var(--muted); }
.dock button:hover { background: var(--canvas); color: var(--ink); }
.dock .zoom { font: 12px var(--font-mono); color: var(--muted); min-width: 44px; text-align: center; }
.dock .legend { display: inline-flex; align-items: center; gap: 12px; padding: 0 10px; font-size: 12px; color: var(--muted); border-left: 1px solid var(--line); margin-left: 4px; }
.dock .legend i { display: inline-block; width: 18px; height: 0; border-top: 2px solid var(--wire); vertical-align: middle; margin-right: 6px; }
.dock .legend i.m { border-color: var(--teal); }
.dock .legend i.d { border-top-style: dashed; }

svg.wires { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; pointer-events: none; }
.wire { fill: none; stroke: var(--wire); stroke-width: 1.4; }
.wire.mcp { stroke: var(--teal); stroke-width: 1.8; }
.wire.live { stroke: var(--blue); stroke-width: 2.2; }

/* nodes */
.node { position: absolute; border-radius: 14px; background: var(--head); padding: 0 3px 3px; box-shadow: 0 1px 2px rgba(20,30,40,.06); text-align: left; }
.node.selected { box-shadow: 0 0 0 2px var(--blue), 0 8px 22px -14px rgba(20,40,90,.45); }
.node.live { box-shadow: 0 0 0 2px var(--blue), 0 0 0 6px color-mix(in srgb, var(--blue) 15%, transparent); }
.node.dim { opacity: .55; }
.node[data-tone="grey"] { --head: var(--head-grey); --head-ink: var(--ink); }
.node[data-tone="blue"] { --head: var(--head-blue); --head-ink: var(--ink); }
.node[data-tone="pink"] { --head: var(--head-pink); --head-ink: var(--pink-ink); }
.node[data-tone="teal"] { --head: var(--head-teal); --head-ink: var(--teal); }
.node-head { display: flex; align-items: center; gap: 8px; padding: 10px 12px 9px; font-size: 13.5px; font-weight: 600; color: var(--head-ink); cursor: pointer; width: 100%; }
.node-head .meta { margin-left: auto; font: 500 11px var(--font-mono); opacity: .8; }
.node-body { background: var(--card); border-radius: 11px; }
.sec { padding: 11px 13px; border-top: 1px solid var(--line); display: flex; flex-direction: column; gap: 7px; }
.sec:first-child { border-top: 0; }
.sec p { margin: 0; font-size: 13px; color: var(--ink); }
.sec .lbl { font-size: 11px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); }
.chips { display: flex; flex-wrap: wrap; gap: 5px; }
.chip { display: inline-flex; align-items: center; height: 22px; padding: 0 8px; border-radius: 6px; background: var(--head-grey); font: 11.5px var(--font-mono); color: var(--ink); }
.chip.mcp { background: var(--head-teal); color: var(--teal); }
.chip.var { background: none; padding: 0 2px; color: var(--pink-ink); }
.row { position: relative; display: flex; align-items: center; gap: 8px; min-height: 26px; font-size: 13px; }
.row .jump { margin-left: auto; display: inline-flex; align-items: center; gap: 4px; height: 22px; padding: 0 7px; border-radius: 6px; border: 1px dashed var(--line); font-size: 11.5px; color: var(--muted); white-space: nowrap; }
.row .jump.ok { color: var(--ok); }
.row .jump.warn { color: var(--warn); }
.row .jump.bad { color: var(--bad); }
.port { position: absolute; top: 50%; width: 11px; height: 11px; margin-top: -5.5px; border-radius: 50%; background: var(--card); border: 2px solid var(--wire); }
.side-r .row .port { right: -21px; }
.side-l .row .port { left: -21px; }
.row.live { color: var(--blue); font-weight: 600; }
.row.live .port { border-color: var(--blue); background: var(--blue); }
.in-port { position: absolute; width: 11px; height: 11px; border-radius: 50%; background: var(--card); border: 2px solid var(--wire); top: 15px; }
.side-r > .in-port { left: -6px; }
.side-l > .in-port { right: -6px; }
.outcome .row .o { width: 9px; height: 9px; border-radius: 50%; background: var(--c); }
.outcome .row { color: var(--c); font-weight: 600; }
.outcome .row.live { box-shadow: inset 0 0 0 1.5px var(--c); border-radius: 7px; margin: 0 -6px; padding: 0 6px; }
.pill { position: absolute; display: inline-flex; align-items: center; gap: 10px; height: 44px; padding: 0 16px 0 18px; border-radius: 999px; background: var(--blue); color: var(--on-primary); font-weight: 600; cursor: pointer; box-shadow: 0 6px 16px -8px rgba(0,0,0,.5); }
.pill .port { position: static; margin: 0; border-color: var(--on-primary); background: var(--blue); }
.pill.selected, .pill.live { box-shadow: 0 0 0 2px var(--blue), 0 6px 16px -8px rgba(0,0,0,.5); }

/* inspector */
.inspector { border-left: 1px solid var(--line); background: var(--card); overflow-y: auto; display: flex; flex-direction: column; }
.ins-head { display: flex; align-items: center; gap: 10px; padding: 18px 20px; border-bottom: 1px solid var(--line); }
.ins-head h1 { margin: 0; font: 600 17px/1.25 var(--font-display); letter-spacing: -.01em; text-wrap: balance; }
.ins-head .swatch { width: 12px; height: 12px; border-radius: 4px; background: var(--sw, var(--head-grey)); flex-shrink: 0; box-shadow: inset 0 0 0 1px rgba(0,0,0,.08); }
.ins-sec { padding: 16px 20px; border-bottom: 1px solid var(--line); display: flex; flex-direction: column; gap: 9px; }
.ins-sec h2 { margin: 0; font-size: 13.5px; font-weight: 600; }
.ins-sec p { margin: 0; font-size: 13.5px; color: var(--muted); max-width: 60ch; }
.kv { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 7px 14px; font-size: 13px; }
.kv dt { color: var(--muted); }
.kv dd { margin: 0; font: 12.5px var(--font-mono); text-align: right; font-variant-numeric: tabular-nums; }
.run-box { border-radius: 10px; background: var(--head-grey); border: 1px solid var(--line); padding: 11px 13px; font-size: 13px; color: var(--ink); display: flex; flex-direction: column; gap: 6px; }
.rank { display: grid; grid-template-columns: 96px minmax(0, 1fr) 36px; align-items: center; gap: 8px; font-size: 12.5px; }
.rank .track { height: 6px; border-radius: 6px; background: var(--head-grey); overflow: hidden; }
.rank .fill { display: block; height: 100%; border-radius: 6px; background: var(--ink); }
.rank.mcp .fill { background: var(--teal); }
.rank.skip { color: var(--muted); }
.rank.skip .fill { opacity: .3; }
.rank .p { font: 11.5px var(--font-mono); text-align: right; }
.toggle { display: flex; align-items: center; justify-content: space-between; font-size: 13px; }
.toggle span:last-child { width: 26px; height: 15px; border-radius: 999px; background: var(--line); position: relative; }
.toggle span:last-child::after { content: ""; position: absolute; top: 2px; left: 2px; width: 11px; height: 11px; border-radius: 50%; background: var(--on-primary); }
.toggle.on span:last-child { background: var(--blue); }
.toggle.on span:last-child::after { left: 13px; }
.ins-foot { padding: 14px 20px 20px; font-size: 12px; color: var(--muted); margin-top: auto; }

.side { grid-column: 1; grid-row: 2; }
.canvas { grid-column: 2; grid-row: 2; }
.inspector { grid-column: 3; grid-row: 2; }
@media (max-width: 1500px) {
  .app { grid-template-columns: 0 minmax(0, 1fr) 300px; }
  .side, .brand { display: none; }
}
@media (max-width: 760px) {
  .app { grid-template-columns: minmax(0, 1fr); grid-template-rows: 52px 60vh auto; height: auto; }
  .canvas { grid-column: 1; grid-row: 2; }
  .inspector { grid-column: 1; grid-row: 3; }
  .crumbs span { display: none; }
  .top .share { display: none; }
}
@media (prefers-reduced-motion: reduce) {
  * { transition: none !important; animation: none !important; }
}
</style>
</head>
<body>
<div class="app">
  <header class="top">
    <div class="brand"><img class="brand-logo" src="/brand-logo.jpeg" alt="">CopyThat</div>
    <div class="crumbs"><span>Pipelines /</span><b>Ask a question</b></div>
    <div class="spacer"></div>
    <span class="chip-dark share">No answer selected</span>
    <button class="chip-dark run" id="replay" aria-pressed="false" disabled>
      <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 4.5v15l13-7.5z"/></svg>
      <span>Replay unavailable</span>
    </button>
  </header>

  <nav class="side" aria-label="Pipeline and sources">
    <div>
      <h2>Pipelines</h2>
      <div class="side-list">
        <button class="side-item active" data-select="question">Ask a question <span class="count">10 steps</span></button>
        <button class="side-item" data-select="mcp">MCP source call <span class="count">5 steps</span></button>
        <button class="side-item" data-select="server">CopyThat as MCP server <span class="count">4 tools</span></button>
      </div>
    </div>
    <div>
      <h2>Dataset sources</h2>
      <div class="side-list">
        <div class="src"><span class="dot"></span><span class="name">docs</span></div>
        <div class="src"><span class="dot"></span><span class="name">conversations</span></div>
        <div class="src"><span class="dot"></span><span class="name">tickets</span></div>
        <div class="src"><span class="dot"></span><span class="name">people</span></div>
        <div class="src"><span class="dot"></span><span class="name">projects</span></div>
        <div class="src"><span class="dot"></span><span class="name">uploads</span><span class="state">G1.pdf</span></div>
      </div>
    </div>
    <div>
      <h2>MCP sources</h2>
      <div class="side-list">
        <div class="src mcp"><span class="dot"></span><span class="name">filesystem</span><span class="state">on</span></div>
        <div class="src mcp"><span class="dot"></span><span class="name">git</span><span class="state">on</span></div>
        <div class="src mcp off"><span class="dot"></span><span class="name">github</span><span class="state">needs token</span></div>
        <div class="src mcp off"><span class="dot"></span><span class="name">github-prs</span><span class="state">needs token</span></div>
        <div class="src mcp off"><span class="dot"></span><span class="name">github-code</span><span class="state">needs token</span></div>
        <div class="src mcp off"><span class="dot"></span><span class="name">slack</span><span class="state">off</span></div>
      </div>
      <p class="side-note">Presets ready to add: notion, linear, atlassian, gdrive, fetch.</p>
    </div>
  </nav>

  <main class="canvas" id="canvas" aria-label="Pipeline canvas">
    <div class="palette" aria-hidden="true">
      <div><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M4 12a8 8 0 1 0 3-6.2"/><path d="M4 4v4h4"/></svg>loop</div>
      <div><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M12 3l9 9-9 9-9-9z"/></svg>gateway</div>
      <div><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><rect x="3" y="4" width="7" height="7" rx="2"/><rect x="14" y="13" width="7" height="7" rx="2"/><path d="M10 7.5h4a2 2 0 0 1 2 2V13"/></svg>connect</div>
      <div><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><ellipse cx="12" cy="6" rx="7" ry="3"/><path d="M5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6"/><path d="M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3"/></svg>source</div>
    </div>
    <div class="world" id="world">
      <svg class="wires" id="wires" aria-hidden="true">
        <defs>
          <marker id="ah" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,1 L9,5 L0,9" fill="none" stroke="var(--wire)" stroke-width="1.6"/></marker>
          <marker id="ahm" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,1 L9,5 L0,9" fill="none" stroke="var(--teal)" stroke-width="1.6"/></marker>
          <marker id="ahl" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,1 L9,5 L0,9" fill="none" stroke="var(--blue)" stroke-width="1.8"/></marker>
        </defs>
      </svg>

      <button class="pill" id="question" data-node="question" style="left:24px; top:62px" aria-label="Question node">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/></svg>
        Question<span class="port" data-out="q"></span>
      </button>

      <div class="node side-r" data-node="memory" data-tone="grey" style="left:180px; top:28px; width:228px">
        <span class="in-port" data-in="main"></span>
        <button class="node-head">Memory<span class="meta">opt-in</span></button>
        <div class="node-body">
          <div class="sec"><p>Facts the user asked CopyThat to keep, and answers it already checked.</p></div>
          <div class="sec">
            <div class="row">Saved fact or reused answer <span class="jump ok">→ Answered</span></div>
            <div class="row">Identity memory, p ≥ 0.95</div>
            <div class="row" data-row="miss">No hit, continue<span class="port" data-out="miss"></span></div>
          </div>
        </div>
      </div>

      <div class="node side-r" data-node="routing" data-tone="blue" style="left:452px; top:28px; width:232px">
        <span class="in-port" data-in="main"></span>
        <button class="node-head">Routing<span class="meta">1 call</span></button>
        <div class="node-body">
          <div class="sec"><p>One decision over the question and every source description.</p>
            <div class="chips"><span class="chip">claim focus</span><span class="chip">ambiguity</span><span class="chip">P(useful) × prior</span></div>
          </div>
          <div class="sec">
            <div class="row">Ambiguous ≥ 0.90 <span class="jump warn">→ Clarify</span></div>
            <div class="row" data-row="ranked">Ranked, P ≥ 0.15<span class="port" data-out="ranked"></span></div>
          </div>
        </div>
      </div>

      <div class="node side-r" data-node="retrieval" data-tone="grey" style="left:728px; top:28px; width:252px">
        <span class="in-port" data-in="main"></span>
        <button class="node-head">Budgeted retrieval<span class="meta">6 calls</span></button>
        <div class="node-body">
          <div class="sec"><p>Searches in ranked order, top 4 rows, deeper on each pass.</p></div>
          <div class="sec"><span class="lbl">Dataset</span>
            <div class="chips"><span class="chip">docs</span><span class="chip">conversations</span><span class="chip">tickets</span><span class="chip">people</span><span class="chip">projects</span><span class="chip">uploads</span></div>
          </div>
          <div class="sec" data-in="mcp" style="position:relative"><span class="lbl">MCP</span>
            <div class="chips"><span class="chip mcp">filesystem</span><span class="chip mcp">git</span><span class="chip mcp">github</span><span class="chip mcp">slack</span><span class="chip mcp">notion</span><span class="chip mcp">…</span></div>
          </div>
          <div class="sec">
            <div class="row" data-row="records">New records<span class="port" data-out="records"></span></div>
          </div>
        </div>
      </div>

      <div class="node side-r" data-node="assess" data-tone="pink" style="left:1024px; top:28px; width:252px">
        <span class="in-port" data-in="main"></span>
        <button class="node-head">Evidence assessment<span class="meta">per record</span></button>
        <div class="node-body">
          <div class="sec"><span class="lbl">Score</span>
            <div class="chips"><span class="chip">relevance</span><span class="chip">directness</span><span class="chip">authority</span><span class="chip">freshness 180 d</span></div>
          </div>
          <div class="sec"><p>Supersede stale records. Accept at <span class="chip var">{ p_support }</span> ≥ 0.35</p></div>
          <div class="sec"><p>Conflicts among top 4, settled at margin 0.15</p></div>
          <div class="sec">
            <div class="row" data-row="accepted">Accepted evidence<span class="port" data-out="accepted"></span></div>
          </div>
        </div>
      </div>

      <div class="node side-r" data-node="mcp" data-tone="teal" style="left:452px; top:330px; width:232px">
        <span class="in-port" data-in="main"></span>
        <button class="node-head">MCP adapter<span class="meta">per server</span></button>
        <div class="node-body">
          <div class="sec"><p>Own thread, stdio or HTTP, 10 s per request.</p></div>
          <div class="sec">
            <div class="row">Read-only search tool only</div>
            <div class="row">Query + limit, ≤ 50 rows</div>
            <div class="row">Own env, no CopyThat keys</div>
            <div class="row" data-row="mcprows"><span>Rows → <span class="chip mcp">GH-…</span> records</span><span class="port" data-out="mcprows"></span></div>
          </div>
        </div>
      </div>

      <div class="node side-l" data-node="check" data-tone="blue" style="left:1024px; top:396px; width:252px">
        <span class="in-port" data-in="main"></span>
        <button class="node-head">Sufficiency gateway<span class="meta">≥ 0.60</span></button>
        <div class="node-body">
          <div class="sec"><p>Stop only when sufficient and confirmed by a second source.</p></div>
          <div class="sec">
            <div class="row" data-row="suff">Sufficient, confirmed<span class="port" data-out="suff"></span></div>
            <div class="row">Underspecified ≥ 0.60 <span class="jump warn">→ Clarify</span></div>
            <div class="row" data-row="notyet">Not yet <span class="jump">↺ next source</span><span class="port" data-out="notyet"></span></div>
            <div class="row">Budget spent, none <span class="jump bad">→ Withheld</span></div>
          </div>
        </div>
      </div>

      <div class="node side-l" data-node="answer" data-tone="pink" style="left:728px; top:508px; width:252px">
        <span class="in-port" data-in="main"></span>
        <button class="node-head">Answer writer<span class="meta">cites ids</span></button>
        <div class="node-body">
          <div class="sec"><p>Writes from accepted, unsuperseded records only.</p></div>
          <div class="sec">
            <div class="row" data-row="cited">Cited answer<span class="port" data-out="cited"></span></div>
            <div class="row" data-row="conflict">Unresolved conflict<span class="port" data-out="conflict"></span></div>
            <div class="row" data-row="nocite">No citations or refusal<span class="port" data-out="nocite"></span></div>
          </div>
        </div>
      </div>

      <div class="node side-l outcome" data-node="outcome" data-tone="grey" style="left:180px; top:560px; width:228px">
        <button class="node-head">Outcome<span class="meta">4 endings</span></button>
        <div class="node-body">
          <div class="sec">
            <div class="row" data-in="answered" style="--c: var(--ok)"><span class="o"></span>Answered</div>
            <div class="row" data-in="disagree" style="--c: var(--info)"><span class="o"></span>Sources disagree</div>
            <div class="row" data-in="clarify" style="--c: var(--warn)"><span class="o"></span>Needs clarification</div>
            <div class="row" data-in="withheld" style="--c: var(--bad)"><span class="o"></span>Not enough evidence</div>
          </div>
        </div>
      </div>
    </div>
    <div class="dock">
      <button id="zout" aria-label="Zoom out">−</button>
      <span class="zoom" id="zlabel">100%</span>
      <button id="zin" aria-label="Zoom in">+</button>
      <button id="zfit">Fit</button>
      <span class="legend"><span><i></i>flow</span><span><i class="m"></i>MCP rows</span><span><i class="d"></i>loop</span></span>
    </div>
  </main>

  <aside class="inspector" id="inspector" aria-live="polite"></aside>
</div>

<script>
let RANK = [
  ['uploads', .53, 'searched'], ['filesystem', .36, 'searched', 1], ['tickets', .31, 'searched'], ['docs', .30, 'searched'],
  ['git', .28, 'not needed', 1], ['projects', .24, 'not needed'], ['conversations', .20, 'not needed'], ['people', .17, 'not needed'],
];
const rankHtml = () => RANK.map(([n, p, s, m]) =>
  \`<div class="rank\${m ? ' mcp' : ''}\${s !== 'searched' ? ' skip' : ''}"><span>\${n}\${m ? ' · MCP' : ''}</span><span class="track"><span class="fill" style="width:\${p * 100}%"></span></span><span class="p">\${p.toFixed(2)}</span></div>\`).join('');

const INFO = {
  question: { title: 'Question', sw: 'var(--blue)',
    what: 'Comes from the laptop, a paired phone, or any MCP agent through the answer tool. Every question gets its own trace.',
    rules: [['Retrieval budget', '6 calls'], ['Effort presets', '3 · 6 · 10'], ['Modes', 'CopyThat · compare']],
    code: 'cse/web.py · WebApp.ask',
    run: '“What record types will the organizers provide for the temporal knowledge challenge?” Asked from the laptop, company dataset.' },
  memory: { title: 'Memory', sw: 'var(--head-grey)',
    what: '“Remember …” saves a fact instantly. A checked answer is reused only if its source records have not changed. A memory that uniquely resolves an ambiguous name is added to the question.',
    rules: [['Identity memory used at', 'p ≥ 0.95'], ['Candidates searched', '8'], ['Reuse', 'sources unchanged']],
    code: 'cse/pipeline.py:190',
    run: 'No saved fact or checked answer matched, so the question went on to routing.' },
  routing: { title: 'Routing', sw: 'var(--head-blue)',
    what: 'One decision call scores ambiguity and the chance that each source holds the answer. Enabled MCP servers are in this list, described by their own text, and are ranked against the built-in sources. Feedback votes blend a learned prior into each score.',
    rules: [['Clarify before search', 'ambiguous ≥ 0.90'], ['Skip source', 'P < 0.15'], ['Calls', '1 for all sources']],
    code: 'cse/ranking.py:49 · route_sources',
    run: 'Not ambiguous. All 8 sources cleared the 0.15 floor:', rank: true },
  retrieval: { title: 'Budgeted retrieval', sw: 'var(--head-grey)',
    what: 'Sources are searched in ranked order. Each search costs one call. When a pass finds nothing decisive, the next pass asks every source for more rows (top 4 × pass number). Dataset and MCP sources are treated the same.',
    rules: [['Budget', '6 calls'], ['Rows per call', '4 × pass'], ['Unit', 'calls or tokens']],
    code: 'cse/pipeline.py:246',
    run: 'Searched uploads, filesystem (MCP), tickets and docs: 4 of 6 calls, 9 rows read out of 16,093.' },
  mcp: { title: 'MCP adapter', sw: 'var(--head-teal)',
    what: 'Each enabled server gets one adapter on its own event loop. It picks a search, query, find or list tool and refuses anything that looks like a write. The query goes into the schema’s query field, the limit is clamped, and each returned row becomes a record with a stable id such as GH-github-1234-….',
    rules: [['Write tools', 'never selected'], ['Rows per result', '≤ 50'], ['Characters per result', '≤ 250,000'], ['Request timeout', '10 s'], ['Environment', 'basic vars + its own']],
    code: 'cse/mcp_sources.py:96 · select_tool',
    run: 'filesystem returned rows that joined the evidence pool. git ranked 0.28 but the loop ended before it was needed.', toggles: true },
  assess: { title: 'Evidence assessment', sw: 'var(--head-pink)',
    what: 'Every new record is rated for relevance and directness. Authority comes from the source and the author’s role. Freshness halves every 180 days. A newer, comparably authoritative record supersedes an older one. A calibrated combiner gives one support probability per record, and the top 4 are checked pairwise for contradictions.',
    rules: [['Accept at', 'p_support ≥ 0.35'], ['Supersede penalty', '0.3'], ['Conflict pairs', 'top 4'], ['Settle at margin', '0.15']],
    code: 'cse/scoring.py:52 · cse/conflicts.py',
    run: 'The 9 rows were scored the same way, whatever source they came from.' },
  check: { title: 'Sufficiency gateway', sw: 'var(--head-blue)',
    what: 'Decides whether to stop. Sufficient evidence still needs a second source to confirm nothing newer exists, unless a recent, direct, authoritative record came from the only likely source.',
    rules: [['Sufficient at', '≥ 0.60'], ['Underspecified at', '≥ 0.60'], ['Sources before stop', '2']],
    code: 'cse/pipeline.py:338',
    run: 'The loop ended after 4 of the 6 calls and passed the accepted records to the answer writer.' },
  answer: { title: 'Answer writer', sw: 'var(--head-pink)',
    what: 'Sees only accepted, unsuperseded records and must cite them by id. An answer without citations, or a refusal, is turned into “not enough evidence”. Unresolved contradictions are written up with both sides.',
    rules: [['Max answer tokens', '400'], ['Citations', 'required'], ['Refusal', '→ withheld']],
    code: 'cse/pipeline.py:388',
    run: 'The writer could not support an answer with citations, so CopyThat withheld instead of guessing.' },
  outcome: { title: 'Outcome', sw: 'var(--head-grey)',
    what: 'Four honest endings. Each comes with its citations, an explanation of which sources were searched and skipped, and a full trace.',
    rules: [['Time', '13.8 s'], ['Retrieval calls', '4 / 6'], ['Rows read', '9 of 16,093'], ['Tokens', '11,970']],
    code: 'cse/pipeline.py:353',
    run: '<b>Not enough evidence.</b> “The available evidence does not support an answer.” Long-context could not run at all: 1,192,654 tokens, over its 900,000 limit.' },
  server: { title: 'CopyThat as MCP server', sw: 'var(--head-teal)',
    what: 'The whole pipeline is also an MCP server, so any MCP agent can delegate context selection. Add it with: claude mcp add context-engine -- python -m cse.mcp_server',
    rules: [['answer', 'read-only'], ['compare', 'read-only'], ['get_trace', 'read-only'], ['list_sources', 'read-only']],
    code: 'cse/mcp_server.py' },
};

const EDGES = [
  ['question:q', 'memory:main'],
  ['memory:miss', 'routing:main'],
  ['routing:ranked', 'retrieval:main'],
  ['mcp:mcprows', 'retrieval:mcp', 'mcp'],
  ['retrieval:records', 'assess:main'],
  ['assess:accepted', 'check:main'],
  ['check:notyet', 'retrieval:main', 'loop'],
  ['check:suff', 'answer:main'],
  ['answer:cited', 'outcome:answered'],
  ['answer:conflict', 'outcome:disagree'],
  ['answer:nocite', 'outcome:withheld'],
];
let REPLAY = [
  ['question'], ['memory', 'memory:miss'], ['routing', 'routing:ranked'], ['mcp', 'mcp:mcprows'], ['retrieval', 'retrieval:records'],
  ['assess', 'assess:accepted'], ['check', 'check:suff'], ['answer', 'answer:nocite'], ['outcome', 'outcome:withheld'],
];

const world = document.getElementById('world');
const svg = document.getElementById('wires');
const canvas = document.getElementById('canvas');
const inspector = document.getElementById('inspector');
let scale = 1;

function nodeEl(id) { return world.querySelector(\`[data-node="\${id}"]\`); }
function sideOf(id) { return nodeEl(id).classList.contains('side-l') ? -1 : 1; }
function local(el) {
  const w = world.getBoundingClientRect(), r = el.getBoundingClientRect();
  return { l: (r.left - w.left) / scale, r: (r.right - w.left) / scale, t: (r.top - w.top) / scale, b: (r.bottom - w.top) / scale };
}
function outPoint(ref) {
  const [id, name] = ref.split(':');
  const p = local(nodeEl(id).querySelector(\`[data-out="\${name}"]\`));
  return { x: sideOf(id) > 0 ? p.r : p.l, y: (p.t + p.b) / 2, d: sideOf(id) };
}
function inPoint(ref) {
  const [id, name] = ref.split(':');
  const node = nodeEl(id), d = sideOf(id);
  const box = local(node);
  if (name === 'main') { const p = local(node.querySelector('[data-in="main"]')); return { x: d > 0 ? box.l : box.r, y: (p.t + p.b) / 2, d }; }
  const target = node.querySelector(\`[data-in="\${name}"]\`) || node.querySelector(\`[data-out="\${name}"]\`).closest('.row');
  const p = local(target);
  return { x: d > 0 ? box.l : box.r, y: (p.t + p.b) / 2, d };
}
function route(a, b) {
  if (a.d === b.d && (b.x - a.x) * a.d > 0) {
    const mx = (a.x + b.x) / 2;
    return \`M\${a.x} \${a.y} H\${mx} V\${b.y} H\${b.x - 6 * b.d}\`;
  }
  // Target faces back toward the source: go around on the source's side.
  const vx = Math.max(a.x, b.x) + 22;
  return \`M\${a.x} \${a.y} H\${vx} V\${b.y} H\${b.x + 6}\`;
}
function draw() {
  svg.querySelectorAll('path.wire').forEach(p => p.remove());
  for (const [from, to, kind] of EDGES) {
    const a = outPoint(from), b = inPoint(to);
    const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    let d;
    if (kind === 'loop') {
      // From the gateway back up into the bottom of the retrieval card.
      const r = local(nodeEl('retrieval'));
      d = \`M\${a.x} \${a.y} H\${r.r + 20} V\${r.b + 26} H\${r.r - 46} V\${r.b + 6}\`;
      p.setAttribute('stroke-dasharray', '5 4');
    } else d = route(a, b);
    p.setAttribute('d', d);
    p.setAttribute('class', 'wire' + (kind === 'mcp' ? ' mcp' : ''));
    p.dataset.from = from; p.dataset.to = to;
    p.setAttribute('marker-end', kind === 'mcp' ? 'url(#ahm)' : 'url(#ah)');
    svg.appendChild(p);
  }
}

let runHeading = 'Recorded example';
function show(id) {
  const info = INFO[id];
  world.querySelectorAll('.selected').forEach(n => n.classList.remove('selected'));
  nodeEl(id)?.classList.add('selected');
  document.querySelectorAll('.side-item').forEach(b => b.classList.toggle('active', b.dataset.select === id || (id !== 'mcp' && id !== 'server' && b.dataset.select === 'question')));
  inspector.innerHTML = \`
    <div class="ins-head"><span class="swatch" style="--sw:\${info.sw}"></span><h1>\${info.title}</h1></div>
    <div class="ins-sec"><h2>What it does</h2><p>\${info.what}</p></div>
    <div class="ins-sec"><h2>Rules</h2><dl class="kv">\${info.rules.map(([k, v]) => \`<dt>\${k}</dt><dd>\${v}</dd>\`).join('')}</dl></div>
    \${info.toggles ? \`<div class="ins-sec"><h2>Configured servers</h2>
      <div class="toggle on"><span>filesystem</span><span></span></div>
      <div class="toggle on"><span>git</span><span></span></div>
      <div class="toggle"><span>github · needs token</span><span></span></div>
      <div class="toggle"><span>slack</span><span></span></div></div>\` : ''}
    \${info.run ? \`<div class="ins-sec"><h2>\${runHeading}</h2><div class="run-box">\${info.run}\${info.rank ? rankHtml() : ''}</div></div>\` : ''}
    <div class="ins-foot"><code>\${info.code}</code></div>\`;
}

let timers = [];
function clearLive() {
  timers.forEach(clearTimeout); timers = [];
  world.querySelectorAll('.live').forEach(n => n.classList.remove('live'));
  svg.querySelectorAll('path.live').forEach(p => { p.classList.remove('live'); p.setAttribute('marker-end', p.classList.contains('mcp') ? 'url(#ahm)' : 'url(#ah)'); });
}
function light(step) {
  const [id, port] = step;
  nodeEl(id)?.classList.add('live');
  if (port) {
    const [nid, name] = port.split(':');
    const el = nodeEl(nid).querySelector(\`[data-out="\${name}"], [data-in="\${name}"]\`);
    (el.closest('.row') || el).classList.add('live');
    svg.querySelectorAll(\`path[data-from="\${port}"]\`).forEach(p => { p.classList.add('live'); p.setAttribute('marker-end', 'url(#ahl)'); });
  }
  show(id);
}
let replayLabel = 'Replay recorded example';
const replay = document.getElementById('replay');
replay.addEventListener('click', () => {
  if (replay.disabled) return;
  const running = replay.getAttribute('aria-pressed') === 'true';
  clearLive();
  if (running) { replay.setAttribute('aria-pressed', 'false'); replay.lastElementChild.textContent = replayLabel; return; }
  replay.setAttribute('aria-pressed', 'true'); replay.lastElementChild.textContent = 'Stop replay';
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  REPLAY.forEach((step, i) => timers.push(setTimeout(() => {
    light(step);
    if (i === REPLAY.length - 1) { replay.setAttribute('aria-pressed', 'false'); replay.lastElementChild.textContent = replayLabel; }
  }, reduce ? 0 : i * 1100)));
});

world.addEventListener('click', e => {
  const n = e.target.closest('[data-node]');
  if (n) show(n.dataset.node);
});
document.querySelectorAll('.side-item').forEach(b => b.addEventListener('click', () => show(b.dataset.select)));

function setScale(s) {
  scale = Math.min(1.4, Math.max(.5, s));
  world.style.transform = \`scale(\${scale})\`;
  world.style.marginBottom = \`\${800 * (scale - 1)}px\`;
  world.style.marginRight = \`\${1300 * (scale - 1)}px\`;
  document.getElementById('zlabel').textContent = Math.round(scale * 100) + '%';
}
function fit() { setScale((canvas.clientWidth - 112) / 1300); }
document.getElementById('zin').onclick = () => setScale(scale + .1);
document.getElementById('zout').onclick = () => setScale(scale - .1);
document.getElementById('zfit').onclick = fit;


// Parent sends only the selected answer. The frame has no access to app cookies or APIs.
const escapeText = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

function sourceList(index, names, empty) {
  const list = document.querySelectorAll('.side-list')[index];
  list.replaceChildren(...(names.length ? names : [empty]).map(name => {
    const row = document.createElement('div'); row.className = 'src'; row.textContent = name; return row;
  }));
}
function resetOverview() {
  clearLive(); RANK = []; REPLAY = [];
  runHeading = 'No answer selected';
  replay.disabled = true; replayLabel = 'Replay unavailable';
  replay.setAttribute('aria-pressed', 'false');
  replay.lastElementChild.textContent = replayLabel;
  document.querySelector('.share').textContent = 'No answer selected';
  for (const info of Object.values(INFO)) {
    info.run = 'Ask a question to see recorded execution details here.';
    info.rank = false; info.toggles = false; info.rules = [['Status', 'Not run']];
  }
  INFO.memory.what = 'Memory stage from the reference diagram. It is active only when the current run records memory events.';
  for (const node of world.querySelectorAll('.node')) {
    node.classList.add('not-observed');
    const meta = node.querySelector('.meta'); if (meta) meta.textContent = 'not run';
  }
  sourceList(1, [], 'No run selected'); sourceList(2, [], 'No MCP calls recorded');
  document.querySelector('.side-note').textContent = 'Servers appear here when called in a run.';
  for (const chips of nodeEl('retrieval').querySelectorAll('.chips')) chips.replaceChildren();
}
function stageFor(step) {
  if (/SQL|database query/i.test(step.name)) return 'retrieval';
  if (/Ranking|question/i.test(step.name)) return 'routing';
  if (/Searching|Preparing all records/i.test(step.name)) return 'retrieval';
  if (/Scoring/i.test(step.name)) return 'assess';
  if (/Checking evidence|sufficien|context limit/i.test(step.name)) return 'check';
  if (/answer|supplied context|Clarifying/i.test(step.name)) return 'answer';
  if (/memory/i.test(step.name)) return 'memory';
  return null;
}
function showLive(run) {
  if (!Array.isArray(run?.steps)) return;
  resetOverview(); runHeading = 'Live run';
  document.querySelector('.share').textContent = 'Live run · ' + (run.steps.at(-1)?.name || 'Starting');
  document.querySelector('.crumbs b').textContent = run.mode === 'long_context' ? 'Long context' : 'Ask a question';
  INFO.question.run = escapeText(run.question || 'Current question');
  nodeEl('question').classList.add('live');
  const groups = {};
  for (const step of run.steps) {
    const id = stageFor(step); if (!id) continue;
    (groups[id] ||= []).push(step);
    nodeEl(id)?.classList.remove('not-observed');
    if (step.status === 'running') nodeEl(id)?.classList.add('live');
  }
  for (const [id, steps] of Object.entries(groups)) {
    INFO[id].run = steps.map(step => \`<b>\${escapeText(step.name)}</b> · \${escapeText(step.status)}<br>\${escapeText(step.detail || 'Operation in progress.')}\`).join('<br><br>');
    const status = steps.at(-1).status;
    INFO[id].rules = [['Status', escapeText(status)]];
    const meta = nodeEl(id)?.querySelector('.meta'); if (meta) meta.textContent = status;
  }
  INFO.outcome.run = 'Waiting for the current run to finish.';
  const searched = [...new Set(run.steps.filter(step => step.name.startsWith('Searching ')).map(step => step.name.slice(10)))];
  sourceList(1, searched, 'Waiting for searches');
  const id = stageFor(run.steps.at(-1) || {name:''}) || 'question';
  show(id); draw();
}
addEventListener('message', event => {
  if (event.source !== parent) return;
  if (event.data?.type === 'copythat:theme') {
    for (const [name, value] of Object.entries(event.data.tokens || {})) {
      if (/^--[a-z-]+$/.test(name) && typeof value === 'string') document.documentElement.style.setProperty(name, value);
    }
    document.documentElement.style.colorScheme = event.data.dark ? 'dark' : 'light';
    return;
  }
  if (event.data?.type === 'copythat:live-pipeline') { showLive(event.data.live); return; }
  if (event.data?.type !== 'copythat:pipeline') return;
  const data = event.data.response;
  if (!data?.result || !Array.isArray(data.trace)) return;
  resetOverview();
  replay.disabled = false;
  replay.setAttribute('aria-pressed', 'false');
  replayLabel = 'Replay selected answer';
  replay.lastElementChild.textContent = replayLabel;
  runHeading = 'Selected answer';
  document.querySelector('.share').textContent = 'Selected answer · ' + data.result.trace_id;
  document.querySelector('.crumbs b').textContent = data.mode === 'engine' ? 'Ask a question' : data.mode === 'llm_sql' ? 'Standard LLM' : 'Long context';
  for (const info of Object.values(INFO)) { info.run = 'No event for this stage in the selected trace.'; info.rank = false; info.toggles = false; }
  INFO.question.run = escapeText(data.result.question);
  INFO.question.rules = [['Retrieval budget', String(data.result.budget) + ' calls'], ['Mode', escapeText(data.mode)]];
  INFO.routing.run = data.ambiguity == null ? 'No ambiguity score recorded.' : 'Ambiguity score: ' + Number(data.ambiguity).toFixed(2);
  INFO.routing.rank = data.ranking.length > 0;
  const mcpCalls = data.trace.filter(e => e.type === 'mcp_call');
  const mcpNames = new Set(mcpCalls.map(e => e.server));
  RANK = data.ranking.map(r => [escapeText(r.source), Math.max(0, Math.min(1, Number(r.p_useful) || 0)), r.searched ? 'searched' : 'not needed', mcpNames.has(r.source)]);
  INFO.retrieval.run = \`\${Number(data.result.calls_used)} of \${Number(data.result.budget)} calls; \${Number(data.rows_read)} rows read.\`;
  INFO.retrieval.rules = [['Budget', String(data.result.budget) + ' calls'], ['Calls used', String(data.result.calls_used)]];
  nodeEl('retrieval').querySelector('.meta').textContent = \`\${data.result.calls_used}/\${data.result.budget} calls\`;
  INFO.mcp.run = mcpCalls.length ? mcpCalls.map(e => \`\${escapeText(e.server)} · \${escapeText(e.tool)} · \${escapeText(e.rows)} rows\${e.error ? ' · ' + escapeText(e.error) : ''}\`).join('<br>') : 'No MCP calls in this trace.';
  INFO.assess.run = \`\${data.evidence.length} evidence records; \${data.conflicts.length} conflicts. Citations: \${data.result.citations.map(escapeText).join(', ') || 'none'}.\`;
  INFO.check.run = data.rounds.length ? data.rounds.map(r => \`\${escapeText(r.source)}: \${escapeText(r.decision)}\${r.p_sufficient == null ? '' : ' · sufficiency ' + Number(r.p_sufficient).toFixed(2)}\`).join('<br>') : 'No retrieval rounds recorded.';
  INFO.answer.run = escapeText(data.result.answer);
  INFO.outcome.run = \`<b>\${escapeText(data.result.action)}</b><br>\${escapeText(data.result.explanation)}\`;
  INFO.outcome.rules = [['Time', Number(data.result.latency_s).toFixed(2) + ' s'], ['Retrieval calls', \`\${data.result.calls_used} / \${data.result.budget}\`], ['Rows read', String(data.rows_read)], ['Tokens', String(data.result.usage.total_tokens)]];
  const datasetList = document.querySelector('.side-list').parentElement.nextElementSibling.querySelector('.side-list');
  datasetList.replaceChildren(...data.ranking.map(r => { const div = document.createElement('div'); div.className = 'src'; div.textContent = r.source; return div; }));
  const mcpSection = datasetList.parentElement.nextElementSibling;
  mcpSection.querySelector('.side-list').replaceChildren(...mcpCalls.map(e => { const div = document.createElement('div'); div.className = 'src mcp'; div.textContent = \`\${e.server} · \${e.tool}\`; return div; }));
  mcpSection.querySelector('.side-note').textContent = mcpCalls.length ? 'MCP calls recorded in selected trace.' : 'No MCP calls in selected trace.';
  // Replay only observed stages, in trace order. No inferred answer or MCP stages.
  const stage = { ambiguity: 'routing', rank: 'routing', routing: 'routing', retrieve: 'retrieval', mcp_call: 'mcp', score: 'assess', scores: 'assess', conflict: 'assess', sufficiency: 'check', round: 'check', answer: 'answer', memory_hit: 'memory', memory_miss: 'memory' };
  REPLAY = [['question']];
  for (const e of data.trace) {
    const id = stage[e.type];
    if (id && REPLAY.at(-1)[0] !== id) REPLAY.push([id]);
  }
  const outcome = { answered: 'answered', answered_with_conflict: 'disagree', clarify: 'clarify', withheld: 'withheld' }[data.result.action];
  REPLAY.push(['outcome', 'outcome:' + outcome]);
  const seen = new Set(REPLAY.map(step => step[0]));
  for (const node of world.querySelectorAll('.node')) {
    const observed = seen.has(node.dataset.node);
    node.classList.toggle('not-observed', !observed);
    const meta = node.querySelector('.meta');
    if (meta && !['retrieval'].includes(node.dataset.node)) meta.textContent = observed ? 'recorded' : 'not observed';
    if (!['retrieval', 'outcome', 'question'].includes(node.dataset.node)) INFO[node.dataset.node].rules = [['Status', observed ? 'Recorded' : 'Not observed']];
  }
  const chips = nodeEl('retrieval').querySelector('.chips');
  chips.replaceChildren(...data.ranking.map(row => { const chip = document.createElement('span'); chip.className = 'chip'; chip.textContent = row.source; return chip; }));
  show('outcome');
  draw();
});

resetOverview();
fit();
draw();
show('retrieval');
(document.fonts?.ready || Promise.resolve()).then(draw);
addEventListener('resize', () => { fit(); });
<\/script>
</body>
</html>
`,o=r(),s={"--chrome":`--background`,"--side":`--card`,"--side-line":`--border`,"--side-text":`--foreground`,"--canvas":`--background`,"--card":`--card`,"--ink":`--foreground`,"--muted":`--muted-foreground`,"--line":`--border`,"--wire":`--muted-foreground`,"--blue":`--primary`,"--on-primary":`--primary-foreground`,"--head-grey":`--muted`,"--head-blue":`--accent`,"--head-pink":`--brand-tint`,"--head-teal":`--muted`,"--teal":`--ok`,"--pink-ink":`--foreground`,"--ok":`--ok`,"--info":`--info`,"--warn":`--warn`,"--bad":`--bad`,"--font-body":`--font-sans`,"--font-display":`--font-sans`,"--font-mono":`--font-mono`};function c({data:e,live:n,onClose:r}){let c=(0,i.useRef)(null),l=(0,i.useRef)(null),u=()=>{let e=getComputedStyle(document.documentElement);l.current?.contentWindow?.postMessage({type:`copythat:theme`,dark:document.documentElement.classList.contains(`dark`),tokens:Object.fromEntries(Object.entries(s).map(([t,n])=>[t,e.getPropertyValue(n).trim()]))},`*`)},d=()=>{u(),n?l.current?.contentWindow?.postMessage({type:`copythat:live-pipeline`,live:n},`*`):e&&l.current?.contentWindow?.postMessage({type:`copythat:pipeline`,response:e},`*`)};return(0,i.useEffect)(()=>{let e=document.activeElement,t=c.current;return t?.showModal(),()=>{t?.close(),e?.focus()}},[]),(0,i.useEffect)(d,[e?.result.trace_id,n]),(0,i.useEffect)(()=>{let e=new MutationObserver(u);return e.observe(document.documentElement,{attributes:!0,attributeFilter:[`class`]}),()=>e.disconnect()},[]),(0,o.jsxs)(`dialog`,{ref:c,className:`pipeline-dialog`,"aria-labelledby":`pipeline-title`,onCancel:r,children:[(0,o.jsxs)(`header`,{className:`pipeline-toolbar`,children:[(0,o.jsxs)(`div`,{children:[(0,o.jsx)(`strong`,{id:`pipeline-title`,children:`Pipeline visualizer`}),(0,o.jsx)(`span`,{children:n?`Live execution · stages update as operations run`:e?`Selected answer · click stages to inspect`:`No answer selected · ask a question to inspect actual execution`})]}),(0,o.jsx)(`button`,{className:`icon-button`,"aria-label":`Close pipeline visualizer`,onClick:r,autoFocus:!0,children:(0,o.jsx)(t,{size:20})})]}),(0,o.jsx)(`iframe`,{ref:l,title:`CopyThat pipeline`,srcDoc:a,sandbox:`allow-scripts`,onLoad:d})]})}export{c as PipelineVisualizer};
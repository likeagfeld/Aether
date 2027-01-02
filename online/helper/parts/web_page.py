COMPANION_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>@@TITLE@@</title>
<style>
:root{--bg:#10131c;--card:#1b2030;--line:#2c3348;--fg:#e8ecf5;--dim:#8b93a8;--acc:#3d7eff;--ok:#2fb36b;--warn:#e0a526;--bad:#e0524c;
--hi:var(--acc);--grad:none;--pad-top:12px;--pad-right:12px;--pad-left:12px;--h1-spacing:.04em;--h1-height:1.35}
*{box-sizing:border-box}
body{margin:0;background:var(--grad) fixed,var(--bg);color:var(--fg);font:17px/1.35 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:760px;margin:0 auto;padding:var(--pad-top) var(--pad-right) 40px var(--pad-left)}
header{display:flex;align-items:flex-start;justify-content:space-between;gap:8px;margin:4px 0 12px}
header>div:first-child{flex:1 1 0;min-width:0}.me{flex:none;max-width:45%}
h1{font-size:22px;margin:0;letter-spacing:var(--h1-spacing);line-height:var(--h1-height)}
h1 small{display:block;font-size:12px;letter-spacing:.32em;color:var(--hi)}
h2{font-size:15px;text-transform:uppercase;letter-spacing:.08em;color:var(--dim);margin:0 0 10px}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin:0 0 12px}
.me{text-align:right}.me b{font-size:19px}
.chip{display:inline-block;font-size:12px;font-weight:600;letter-spacing:.04em;padding:3px 8px;border-radius:99px;background:#2a3147;color:#c9d0e3;margin:2px 4px 2px 0;white-space:nowrap}
.chip.ok{background:#173d2a;color:#7fe0a8}.chip.warn{background:#463710;color:#f3cd6c}.chip.bad{background:#4a1d1c;color:#f39a95}.chip.acc{background:#1c3166;color:#a9c4ff}
.row{display:flex;align-items:center;gap:10px;padding:10px 0;border-top:1px solid var(--line);min-height:64px;flex-wrap:wrap}
.row:first-of-type{border-top:0}
.row .main{flex:1 1 140px;min-width:0}.row .name{font-weight:600;font-size:18px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.row .sub{color:var(--dim);font-size:14px}
.seat{width:46px;height:46px;flex:none;border-radius:10px;background:#252c40;display:flex;align-items:center;justify-content:center;font-weight:700}
.row.sel{background:#1c3166;border-radius:10px;margin:0 -8px;padding:10px 8px}
.row.target{cursor:pointer}.row.target .seat{background:var(--acc);color:#fff}
.btns{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end;margin-left:auto}
.chip{max-width:100%;overflow:hidden;text-overflow:ellipsis;vertical-align:middle}
.news{background:#1c3166;border:1px solid var(--acc);border-radius:12px;padding:12px 14px;margin:0 0 12px;font-weight:600}
.where{color:var(--dim);font-size:14px;margin-top:2px}
details summary{cursor:pointer;color:var(--dim);margin-top:8px;min-height:32px}
button{font:inherit;font-weight:600;min-height:48px;min-width:48px;padding:0 16px;border-radius:10px;border:1px solid #3a4360;background:#262d42;color:var(--fg);cursor:pointer;touch-action:manipulation}
button:active{transform:translateY(1px)}
button.pri{background:var(--acc);border-color:var(--acc);color:#fff}
button.go{background:var(--ok);border-color:var(--ok);color:#06210f;font-size:20px;width:100%;min-height:60px}
button.no{background:transparent}
button:disabled{opacity:.45;cursor:default}
button.go:disabled{background:#262d42;border-color:#3a4360;color:var(--dim);opacity:1}
.big{width:100%;margin-top:8px}
.bar{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.bar button{flex:1}
.bar.delays{display:grid;grid-template-columns:1fr 1fr}.delays button.dflt::after{content:"default";display:block;font-size:12px;font-weight:400;opacity:.75}
.bar button.fit{flex:0 0 auto;white-space:nowrap}.bar .sub{flex:1 1 160px;align-self:center}
button.seat{padding:0;min-width:46px;min-height:46px;border:0;color:var(--fg)}
.prompt{background:#463710;border-color:var(--warn);color:#f3cd6c}
.hint{background:#1c3166;border-radius:10px;padding:10px 12px;margin:8px 0;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.hint span{flex:1;min-width:160px}
.empty{color:var(--dim);padding:6px 0}
.toast{position:sticky;top:0;z-index:5;background:var(--bad);color:#fff;border-radius:10px;padding:12px;margin-bottom:10px;font-weight:600}
.games button{display:block;width:100%;text-align:left;margin-top:8px;min-height:56px}
.games .sub{display:block;font-weight:400;font-size:13px;color:var(--dim)}
table{width:100%;border-collapse:collapse;font-size:15px}td,th{padding:8px 4px;text-align:left;border-top:1px solid var(--line)}th{color:var(--dim);font-weight:600;font-size:13px}
.meter{height:8px;background:#252c40;border-radius:4px;overflow:hidden;min-width:60px}.meter i{display:block;height:100%;background:var(--warn)}
footer{color:var(--dim);font-size:13px;margin-top:16px}
.off{opacity:.55}
#notes form{display:flex;gap:8px;margin-top:10px}#notes input{flex:1;min-width:0;font:inherit;padding:0 10px;border-radius:10px;border:1px solid #3a4360;background:#10131c;color:var(--fg)}
</style>@@THEME@@</head>
<body><main>
<header><div><h1>@@HEADER@@</h1><div class="where" id="where"></div></div><div class="me" id="me"></div></header>
<div id="toast" class="toast" hidden></div>
<div id="app"><section><div class="empty">Connecting to your helper...</div></section></div>
<section id="notes"><h2>Notes</h2><div id="notelist" class="sub"></div><form id="noteform"><input id="notetext" maxlength="80" placeholder="A note to your room, or the lobby" autocomplete="off"><button>Send</button></form></section>
<footer>This page comes from your own Saturn's helper and acts as you. Anyone on your home network can open it; it is not reachable from the internet.</footer>
</main>
<script>
"use strict";
let S = null, V = "", sel = null, picking = false, busy = false, toastT = 0, ask = null, showOpen = false, advanced = false;
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const chip = (t, k) => `<span class="chip ${k || ""}">${esc(t)}</span>`;

function statusChip(s) {
  if (!s) return "";
  const k = /^(playing|watching)/i.test(s) ? "ok" : /^(loading|picked|returning)/i.test(s) ? "acc" : /^(idle|off|joining)/i.test(s) ? "" : /^(lost|gone)/i.test(s) ? "bad" : /^(left|game over)/i.test(s) ? "warn" : "ok";
  return chip(s, k);
}
function toast(msg) {
  const t = $("toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toastT); toastT = setTimeout(() => { t.hidden = true; }, 4000);
}
async function act(body) {
  if (busy) return;
  busy = true;
  try {
    const r = await fetch("/api/do", {method: "POST", headers: {"Content-Type": "application/json", "X-Switchboard": "1"}, body: JSON.stringify(body)});
    const j = await r.json();
    if (!j.ok) toast(j.error || "Refused.");
  } catch (e) { toast("Your helper did not answer."); }
  busy = false;
  sel = null; picking = false; ask = null;
  poll(true);
}
function confirmBtn(label, question, body, cls) {
  return `<button class="${cls || ""}" data-ask='${esc(JSON.stringify({q: question, yes: label, body: body}))}'>${esc(label)}</button>`;
}
function askBar() {
  if (!ask) return "";
  return `<div class="hint"><span>${esc(ask.q)}</span>` + btn(ask.yes, ask.body, "pri") + `<button data-ui="noask" class="no">Cancel</button></div>`;
}
function btn(label, body, cls) {
  return `<button class="${cls || ""}" data-act='${esc(JSON.stringify(body))}'>${esc(label)}</button>`;
}

function backHint() {
  return S.mister ? "To come back to this room: OSD > Reset on the MiSTer." : "To come back to this room: press Reset on the Saturn (on a MiSTer: OSD > Reset).";
}
function tags(x) {
  return x.tags.map((t) => chip(t, t === "HOST" || t === "READY" || t === "NEXT HOST" ? "acc" : "warn")).join("") + (x.disc ? `<div>${esc(x.disc)}</div>` : "");
}
function movable(r) { return r.phase === "idle" || r.live; }
function seatRow(r, s, host) {
  const me = S.me.id, mine = s.id === me, filled = !!s.id, out = s.seat > r.used || s.port === "out";
  let cls = "row", attrs = "";
  const target = host && sel && movable(r) && s.id !== sel && s.port !== "off";
  if (target) {
    cls += " target";
    const body = {op: "seat", player: sel, seat: s.seat};
    attrs = sel === me && out ? ` data-ask='${esc(JSON.stringify({q: "P" + s.seat + " sits out of " + (r.title || "this game") + ". Move there?", yes: "Move here", body: body}))}'`
                              : ` data-act='${esc(JSON.stringify(body))}'`;
  }
  if (sel && s.id === sel) cls += " sel";
  let label = "";
  if (target) label = attrs;
  else if (movable(r) && host && filled) label = ` data-sel="${esc(s.id)}"`;
  else if (r.phase === "idle" && !host && !filled) label = ` data-ask='${esc(JSON.stringify({q: "Take P" + s.seat + (out ? " (it sits out of " + (r.title || "this game") + ")" : "") + "?", yes: "Take", body: {op: "seat", player: me, seat: s.seat}}))}'`;
  let h = `<div class="${cls}">` + (label ? `<button class="seat"${label} aria-label="P${s.seat}">P${s.seat}</button>` : `<div class="seat">P${s.seat}</div>`) + `<div class="main">`;
  if (filled) {
    const t = s.tags.includes("NO GAME") ? "" : out ? chip("SITS OUT") : s.port === "off" ? chip("NO PAD") : "";
    h += `<div class="name">${esc(s.name)}${mine ? " (you)" : ""}</div><div class="sub">${statusChip(s.status)}${tags(s)}${t}${s.wants ? chip("ASKS FOR P" + s.wants, "acc") : ""}</div>`;
  } else h += `<div class="name off">${s.port === "off" ? "No pad (COM or OFF)" : "Open"}${out ? " (sits out)" : ""}</div>`;
  h += `</div><div class="btns">`;
  if (target) h += `<button class="pri"${attrs}>Here</button>`;
  else if (r.live && host && filled && !sel) h += `<button data-sel="${esc(s.id)}">Move</button>`;
  else if (r.can_ask && r.phase !== "idle" && !mine) {
    if (r.my_request === s.seat) h += btn("Withdraw ask", {op: "request", seat: null}, "no");
    else if (s.port !== "off" && !out) h += btn("Ask for P" + s.seat, {op: "request", seat: s.seat});
  }
  else if (r.phase === "idle" && !(sel && host)) {
    if (host && filled) h += `<button data-sel="${esc(s.id)}">Move</button>`;
    else if (host) h += "";
    else if (mine) h += btn("Watch", {op: "seat", player: me, seat: null}, "no");
    else if (!filled) h += confirmBtn("Take", "Take P" + s.seat + (out ? " (it sits out of " + (r.title || "this game") + ")" : "") + "?", {op: "seat", player: me, seat: s.seat}, "pri");
    else if (r.my_request === s.seat) h += btn("Withdraw ask", {op: "request", seat: null}, "no");
    else h += btn("Ask for P" + s.seat, {op: "request", seat: s.seat});
  }
  return h + `</div></div>`;
}

function renderSwitch(r) {
  if (r.switching) return `<div class="hint"><span>Every console is leaving <b>${esc(r.title)}</b> together...</span></div>`;
  const all = r.games.filter((g) => g.all && g.id !== r.game);
  let h = `<div class="row"><div class="main"><div class="sub">Switch everyone to</div></div></div><div class="games">`;
  h += all.length ? all.map((g) => confirmBtn(g.title, "Switch everyone in the room from " + r.title + " to " + g.title + "? Every console leaves " + r.title + " now.", {op: "switch", game: g.id})).join("")
    : `<div class="empty">No other game that everyone in the room has.</div>`;
  h += `</div><div class="bar">` + confirmBtn("Restart " + r.title, "Restart " + r.title + " for everyone? Every console goes back to its start.", {op: "restart"}, "no") + `</div>`;
  return h;
}

const DELAY_NAME = {adaptive: "Adaptive", fixed: "Fixed", breaks: "At breaks", edge: "Per player"};
const DELAY_HELP = {
  adaptive: "The delay goes up when the line slows down and comes back down after.",
  fixed: "Measured in the first minute of the game, then kept: on a slow line the game slows down instead.",
  breaks: "Like Adaptive, but it only changes in a pause: no pad changes for a second, or a loading wait.",
  edge: "Each player's own delay, from their own line, from the next game's start."};

function renderRoom(r) {
  const me = S.me.id, host = r.i_host, counting = r.phase === "idle" && r.secs != null;
  let h = `<section><h2>Your room</h2>` + askBar();
  h += `<div class="row"><div class="main"><div class="name">${esc(r.host.name)}'s room</div><div class="sub">`;
  h += chip(r.private ? "PRIVATE" : "PUBLIC") + (r.phase === "playing" ? chip("PLAYING", "ok") : r.playing || counting ? chip("STARTING", "acc") : "") + (host ? chip("YOU ARE THE HOST", "acc") : "");
  h += `</div></div></div>`;
  if (counting) {
    h += `<div class="hint"><span>Starting <b>${esc(r.title)}</b> in ${r.secs} s.</span></div>`;
    if (host) h += `<div class="bar">` + btn("Cancel the start", {op: "decide", what: "cancel"}, "no") + `</div>`;
  }
  if (r.phase === "loading" || r.phase === "waiting") {
    const n = r.not_loaded.length, secs = r.secs === null ? "" : ` (${r.secs} s)`;
    h += `<div class="hint"><span>Starting <b>${esc(r.title)}</b>${n ? `: waiting for ${n} to load: ${esc(r.not_loaded.join(", "))}` : ": everyone is in"}${secs}. ${backHint()}</span></div>`;
    if (host) h += `<div class="bar">` + (r.phase === "waiting" ? btn("Start without them", {op: "decide", what: "go"}, "go") + btn("Wait", {op: "decide", what: "wait"}) : "") + btn("Cancel the start", {op: "decide", what: "cancel"}, "no") + `</div>`;
  }
  if (r.phase === "playing") {
    const away = r.seats.filter((s) => s.id && /^Playing/.test(s.status || "")).map((s) => s.name).filter((n) => n !== S.me.name);
    const meIn = /^Playing/.test(S.me.status || "");
    h += `<div class="hint"><span>Playing <b>${esc(r.title)}</b>.${!meIn && away.length ? " Waiting for " + esc(away.join(", ")) + " to come back" + (r.secs != null ? ` (${r.secs} s)` : "") + "." : " " + backHint()}${r.live ? " Move a player to change ports now." : ""}</span></div>`;
    if (host) h += `<div class="bar">` + confirmBtn("End game - back to room", "End " + (r.title || "the game") + " for everyone and go back to the room?", {op: "end"}, "go") + `</div>`;
  }
  if (host && r.title && r.phase !== "idle") h += renderSwitch(r);
  h += `<div class="row"><div class="main"><div class="sub">Game</div><div class="name">${esc(r.title || "No game picked yet")}</div></div>`;
  if (host && !r.playing) h += `<div class="btns"><button data-ui="pick">${picking ? "Close" : "Pick a game"}</button></div>`;
  h += `</div>`;
  if (host && picking) {
    h += `<div class="games">` + (r.games.length ? r.games.map((g) => `<button data-act='${esc(JSON.stringify({op: "game", game: g.id}))}' class="${g.id === r.game ? "pri" : ""}">${esc(g.title)}<span class="sub">${g.all ? "Everyone in the room has it" : "Not on: " + esc(g.without.join(", "))}</span></button>`).join("") : `<div class="empty">${esc(r.no_games)}.</div>`) + `</div>`;
  }
  if (sel) {
    const who = [...r.seats, ...r.watching].find((x) => x.id === sel);
    const now = r.live ? " (it takes effect now, on every console)" : "";
    h += `<div class="hint"><span>Move <b>${esc(who ? who.name : "?")}</b>: tap a seat${r.watching.length ? " or a watcher to swap" : ""}${now}, or</span>` + btn("Watch", {op: "seat", player: sel, seat: null}) +
      (sel !== me && !r.live ? confirmBtn("Remove", "Remove " + (who ? who.name : "them") + " from the room?", {op: "kick", player: sel}, "no") : "") +
      `<button data-ui="cancel" class="no">Cancel</button></div>`;
  }
  const taken = r.seats.filter((s) => s.id).length;
  h += `<h2 style="margin-top:14px">Seats ${taken}/${r.seats.length}</h2>`;
  const expand = showOpen || (host && sel);
  let open = 0;
  for (const s of r.seats) {
    if (s.id || expand || (r.can_ask && r.phase !== "idle" && s.port === "now")) h += seatRow(r, s, host);
    else if (s.seat <= r.used) open++;
  }
  if (!expand && open) h += `<div class="bar"><button data-ui="open">+ ${open} open seat${open === 1 ? "" : "s"}</button></div>`;
  else if (showOpen) h += `<div class="bar"><button data-ui="open" class="no">Fewer rows</button></div>`;
  if (r.used < r.seats.length) h += `<div class="sub" style="margin-top:6px">P${r.used + 1}-P${r.seats.length} sit out in ${esc(r.title || "this game")}.</div>`;
  h += `<h2 style="margin-top:14px">Watching (${r.watching.length})</h2>`;
  if (!r.watching.length) h += `<div class="empty">Nobody. A player who watches sees the game but holds no seat.</div>`;
  const selSeat = sel ? r.seats.find((x) => x.id === sel) : null;
  for (const w of r.watching) {
    const mine = w.id === me;
    const swap = host && movable(r) && selSeat && (!r.live || r.in_game.includes(w.id));
    const body = swap ? {op: "seat", player: w.id, seat: selSeat.seat} : null;
    h += `<div class="row${sel === w.id ? " sel" : ""}${swap ? " target" : ""}"><div class="seat">&mdash;</div><div class="main"><div class="name">${esc(w.name)}${mine ? " (you)" : ""}</div><div class="sub">${statusChip(w.status)}${tags(w)}${w.wants ? chip("ASKS FOR P" + w.wants, "acc") : ""}</div></div><div class="btns">`;
    if (swap) h += btn("In for " + selSeat.name, body, "pri");
    else if (host && movable(r) && !sel) h += `<button data-sel="${esc(w.id)}">Move</button>`;
    h += `</div></div>`;
  }
  if (r.requests.length) {
    h += `<h2 style="margin-top:14px">Requests</h2>`;
    for (const q of r.requests) {
      h += `<div class="row"><div class="main"><div class="name">${esc(q.name)}</div><div class="sub">asks for P${q.seat}</div></div><div class="btns">`;
      if (host) h += btn("Give P" + q.seat, {op: "grant", player: q.id, yes: true}, "pri") + btn("Ignore", {op: "grant", player: q.id, yes: false}, "no");
      else if (q.me) h += btn("Withdraw", {op: "request", seat: null}, "no");
      h += `</div></div>`;
    }
  }
  if (r.invited.length) h += `<div class="sub" style="margin-top:8px">Invited: ${r.invited.map((x) => esc(x.name)).join(", ")}</div>`;
  if (r.delay_mode) {
    h += `<div class="row"><div class="main"><div class="sub">Input delay</div><div class="name">${DELAY_NAME[r.delay_mode]} ${r.delay_fix || ""}</div><div class="sub">${DELAY_HELP[r.delay_mode]}</div></div></div>`;
    if (host) h += `<div class="bar delays">` + ["adaptive", "fixed", "breaks", "edge"].map((m) => btn(DELAY_NAME[m], {op: "delay", mode: m}, (m === r.delay_mode ? "pri" : "") + (m === r.delay_default ? " dflt" : ""))).join("") + `</div>`;
  }
  if (host && !r.playing) {
    h += `<div class="bar">` + btn(r.private ? "Make it public" : "Make it private", {op: "private", private: !r.private}, "fit") + `<span class="sub">${r.private ? "Private: only players you invite can join." : "Public: anyone in the lobby can join."}</span></div>`;
    if (!counting) h += `<div class="bar">` + (r.title ? btn("Start " + r.title, {op: "start"}, "go") : `<button class="go" disabled>Start</button><span class="sub">Pick a game first.</span>`) + `</div>`;
  }
  h += `<div class="bar">` + (host && r.seats.concat(r.watching).filter((x) => x.id).length > 1 ?
    confirmBtn("Leave the room", "Leave your room? The next player becomes the host.", {op: "leave"}, "no") : btn("Leave the room", {op: "leave"}, "no")) + `</div></section>`;
  return h;
}

function renderHealth(x, live) {
  if (!x) return "";
  let h = `<section><h2>Connection</h2>`;
  if (x.kind === "relay") {
    h += `<div class="sub">${esc(x.title)} with ${esc(x.partner)}, through the relay (no input delay: the game paces itself).</div>`;
    h += `<details><summary>Details</summary><table><tr><th>Sent</th><th>Received</th><th>Lost payloads</th><th>Heard</th></tr><tr><td>${x.sent} B</td><td>${x.received} B</td><td>${x.lost}</td><td>${live.age == null ? "-" : live.age + " s ago"}</td></tr></table></details>`;
    return h + `</section>`;
  }
  h += `<div class="sub">${esc(x.title)}: ${x.seats} seats, input delay ${x.delay} frames, host ${esc(x.host)}${x.you_host ? " (you)" : ""}. You: ${x.you.seat ? "P" + x.you.seat : "watching"}.</div>`;
  const m = x.method;
  if (m) {
    const sw = m.switches && m.switches.length ? m.switches[m.switches.length - 1] : null;
    h += `<div class="sub" style="margin:6px 0">Method: <b>${esc(DELAY_NAME[m.mode] || m.mode)}${m.mode === "fixed" && m.n != null ? " " + m.n : ""}</b>, delay per seat ${(m.seat_delays || []).map((d) => d == null ? "-" : d).join(" / ")}${sw ? ", last switch " + esc(sw.when) + " at frame " + sw.frame : ""}.</div>`;
    const cur = (k, n) => m.mode === k && (n == null || m.n === n) ? "pri fit" : "fit";
    if (m.mode === "edge") h += `<div class="sub">Per player can't be switched while it plays: pick the room's Input delay for the next game.</div>`;
    else if (m.game_fixed != null) h += `<div class="sub">This game keeps its own delay.</div>`;
    else h += `<div class="bar">` + btn("Adaptive", {op: "method", mode: "adaptive"}, cur("adaptive")) + [6, 8, 10, 12, 14, 16, 20].map((n) => btn("Fixed " + n, {op: "method", mode: "fixed", n: n}, cur("fixed", n))).join("") + `</div>`;
  }
  if (x.checks) h += `<div class="sub" style="margin:6px 0">Game checks: ${esc(x.checks)}.</div>`;
  const rep = x.report;
  if (!rep) return h + `<div class="empty">No report from the host yet.</div></section>`;
  const tot = rep.rows.reduce((a, r) => a + (r.held || 0), 0) || 1;
  h += `<div class="sub" style="margin:6px 0">Frame ${rep.frame}, ${rep.fps == null ? "?" : rep.fps} frames/s. ${rep.waits_on ? "The host waits most on <b>" + esc(rep.waits_on) + "</b>." : ""} Report ${live.age == null ? "" : live.age + " s old"}.</div>`;
  h += `<details><summary>Details</summary><table><tr><th>Seat</th><th>Player</th><th>Waited on</th><th>Late</th></tr>`;
  for (const r of rep.rows) {
    const share = Math.round(100 * (r.held || 0) / tot);
    h += `<tr class="${r.gone ? "off" : ""}"><td>P${r.seat}</td><td>${r.name ? esc(r.name) + (r.gone ? " (gone)" : "") : "empty"}</td><td><div class="meter"><i style="width:${share}%"></i></div>${share}%</td><td>${r.late == null ? "?" : r.late + " ms"}</td></tr>`;
  }
  h += `</table><div class="sub" style="margin-top:6px">"Waited on": the share of frames the host held for that seat's pad last. "Late": how long after a frame's first pad that seat's pad came in, on the host's clock.</div></details>`;
  return h + `</section>`;
}

function ltRow(label, key, opts, cur) {
  return `<div class="bar"><span class="sub fit" style="flex:0 0 96px">${esc(label)}</span>` + opts.map((t, i) => {
    const v = Array.isArray(t) ? t[1] : i, name = Array.isArray(t) ? t[0] : t;
    return btn(name, {op: "lt_set", [key]: v}, (v === cur ? "pri " : "") + "fit");
  }).join("") + `</div>`;
}
const unk = (v, unit) => v == null ? "unknown" : (typeof v === "number" ? Math.round(v * 10) / 10 : v) + (unit || "");
function renderLinkTest(x) {
  if (!x) return "";
  const c = x.cfg, o = x.options, s = x.saturn, h = x.helper;
  let t = `<section><h2>Link test ${x.active ? "- on your Saturn now" : "- ended"}</h2>`;
  t += `<div class="sub">CONNECT <b>${esc(x.connect || "unknown")}</b> &middot; dial ${esc(x.dial || "unknown")} &middot; ${x.seconds} s &middot; ${esc(c.text)}</div>`;
  if (x.active) {
    t += `<div class="bar">` + btn(c.run ? "Stop traffic" : "Start traffic", {op: "lt_set", run: c.run ? 0 : 1}, c.run ? "no" : "pri") +
      btn("Sweep", {op: "lt_set", action: "sweep"}) + btn("Stop sweep", {op: "lt_set", action: "stop_sweep"}, "no") + `</div>`;
    t += ltRow("Size (B)", "size", o.sizes.map((v) => [String(v), v]), c.size);
    t += ltRow("Rate", "rate", o.rates, c.rate) + ltRow("Direction", "dir", o.dirs, c.dir) + ltRow("Mode", "mode", o.modes, c.mode);
    t += `<div class="bar"><span class="sub fit" style="flex:0 0 96px">Players</span>` + (x.players.length ? x.players.map((p) =>
      btn(p.name + (p.kind ? " (" + p.kind + ")" : "") + (p.linked ? "" : " lost"), {op: "lt_set", toggle: p.id}, (p.selected ? "pri " : "") + "fit")).join("") : `<span class="sub">Nobody linked.</span>`) + `</div>`;
    t += `<details><summary>Modem (applied by redialling)</summary>` + ltRow("Error corr.", "ec", o.ec, c.ec) + ltRow("Compression", "comp", o.comp, c.comp) +
      ltRow("Modulation", "mod", o.mod, c.mod) + ltRow("Report", "rep", o.rep, c.rep) + `<div class="bar">` + btn("Redial now", {op: "lt_set", action: "redial"}, "fit") +
      btn("Redial with the defaults", {op: "lt_set", action: "redial_defaults"}, "fit") + `</div></details>`;
  }
  const f = s ? s.ms_per_field : 16.7;
  const ms = (v) => v == null ? "" : " (" + Math.round(v * f) + " ms)";
  t += `<table><tr><th></th><th>Saturn</th><th>Helper</th></tr>`;
  if (s) {
    t += `<tr><td>Round trip</td><td>min ${unk(s.rtt_min)} / med ${unk(s.rtt_med)}${ms(s.rtt_med)} / p90 ${unk(s.rtt_p90)} fields, n ${s.rtt_n}</td><td>${h ? `min ${unk(h.rtt_min)} / med ${unk(h.rtt_med)} / p90 ${unk(h.rtt_p90)} ms, n ${h.rtt_n}` : "unknown"}</td></tr>`;
    t += `<tr><td>Up</td><td>${s.up_Bps} B/s, ${s.up_pps}/s</td><td>${h ? unk(h.up_Bps) + " B/s" : "unknown"}</td></tr>`;
    t += `<tr><td>Down</td><td>${s.down_Bps} B/s, ${s.down_pps}/s</td><td>${h ? unk(h.down_Bps) + " B/s" : "unknown"}</td></tr>`;
    t += `<tr><td>Loss</td><td>bad ${s.bad}, lost ${s.gaps}, resent ${s.resends}, not sent ${s.skipped}</td><td>${h ? `bad ${h.bad}, lost ${h.gaps}, resent ${h.resends}, not sent (line full) ${h.dropped}` : ""}</td></tr>`;
    t += `<tr><td>UART</td><td>overruns ${s.overruns}, framing ${s.framing}, CTS low ${unk(s.cts_low)} fields</td><td>Saturn fields/s ${unk(h && h.saturn_fps)}</td></tr>`;
    t += `<tr><td>Lockstep</td><td>${s.steps_per_s == null ? "free running" : s.steps_per_s + " steps/s, stalled " + s.stall_fields + " fields"}</td><td></td></tr>`;
    t += `<tr><td>Test's cost</td><td>UART unserviced up to ${unk(s.svc_gap_max_us, " us")}, drawing ${unk(s.draw_us_per_s, " us/s")}, control ${s.ctl_up_Bps}/${s.ctl_down_Bps} B/s</td><td>${h ? "control " + unk(h.ctl_up_Bps) + "/" + unk(h.ctl_down_Bps) + " B/s" : ""}</td></tr>`;
    t += `</table>`;
    if (s.peers.length) {
      t += `<table><tr><th>Player</th><th>Kind</th><th>Round trip</th><th>Offset (med/min)</th><th>Drift</th><th>Lost</th></tr>`;
      for (const r of s.peers) t += `<tr><td>${esc(r.name || "#" + r.idx)}</td><td>${["no packets yet", "Saturn", "helper echo"][r.kind] || "?"}</td><td>${r.rtt == null ? "unknown" : r.rtt + " fields" + ms(r.rtt)}</td><td>${unk(r.off_med)} / ${unk(r.off_min)}</td><td>${r.drift == null ? "unknown" : r.drift + " fields/min"}</td><td>${r.gaps}</td></tr>`;
      t += `</table>`;
    }
    t += `<div class="sub" style="margin-top:6px">Saturn: counted on the Saturn in video fields (${f} ms), report ${s.age} s old. Helper: its own clock; its round trip is echo sent to the Saturn's next packet, less the fields the Saturn held it. Log: ${esc(x.log || "none")}</div>`;
  } else t += `<tr><td colspan="3" class="empty">No report from the Saturn yet.</td></tr></table>`;
  if (x.sweep.length) {
    t += `<h2 style="margin-top:14px">Sweep</h2><table><tr><th>Step</th><th>Size</th><th>Players</th><th>Round trip med/p90</th><th>Up/Down B/s</th><th>Lost</th><th>Result</th></tr>`;
    for (const r of x.sweep) t += `<tr class="${r.verdict === "ok" ? "" : "off"}"><td>${esc(r.phase)}</td><td>${r.size}</td><td>${r.players}</td><td>${unk(r.rtt_med)} / ${unk(r.rtt_p90)}</td><td>${r.up_Bps}/${r.down_Bps}</td><td>${r.gaps}${r.skipped ? " +" + r.skipped + " unsent" : ""}</td><td>${esc(r.verdict)}</td></tr>`;
    t += `</table>`;
  }
  return t + `</section>`;
}

function outOfDate(st) { return (st.out_of_date || []).map((t) => `<div class="news prompt">${esc(t)}</div>`).join(""); }
function renderAdvanced(x) {
  const row = [["Automatic", "auto"], ["Internet only", "internet"], ["Home network only", "home"]];
  return `<section><details ontoggle="advanced=this.open"${advanced ? " open" : ""}><summary>Advanced</summary><div class="sub">Saturns in this house link over${x.forced ? " (set by --lan-addr)" : ""}</div>` +
    (x.forced ? "" : `<div class="bar">` + row.map(([t, v]) => btn(t, {op: "house", value: v}, (v === x.mode ? "pri " : "") + "fit")).join("") + `</div>`) + `</details></section>`;
}
function render(live) {
  const st = S;
  renderNotes(st);
  $("me").innerHTML = `<b>${esc(st.me.name || "PLAYER")}</b><br>${statusChip(st.me.status)}`;
  $("where").textContent = st.where || "";
  let h = "";
  if (st.prompt) h += `<div class="news prompt">${esc(st.prompt)}</div>`;
  if (st.news) h += `<div class="news">${esc(st.news)}</div>`;
  h += outOfDate(st);
  if (st.todo) h += `<div class="news prompt">${esc(st.todo)}</div>`;
  if (st.note) h += `<section style="border-color:var(--warn)">${esc(st.note)}</section>`;
  const inv = st.rooms.filter((r) => r.invited);
  for (const r of inv) {
    h += `<section style="border-color:var(--acc)"><div class="name">${esc(r.host.name)} invites you${r.title ? " to " + esc(r.title) : ""}</div>${st.room ? `<div class="sub">You'll leave ${esc(st.room.host.name)}'s room.</div>` : ""}<div class="bar">${btn("Accept", {op: "answer", room: r.id, yes: true}, "pri")}${btn("Decline", {op: "answer", room: r.id, yes: false}, "no")}</div></section>`;
  }
  h += renderLinkTest(st.linktest);
  if (st.room) h += renderRoom(st.room);
  h += renderHealth(st.health, live);
  if (st.lobby === 4) {
    $("app").innerHTML = h + `<section><div class="empty">You are offline. Choose Go online on your Saturn to see the players and rooms.</div></section>`;
    return;
  }
  h += `<section><h2>Rooms (${st.rooms.length})</h2>`;
  if (!st.rooms.length) h += `<div class="empty">No other rooms.</div>`;
  for (const r of st.rooms) {
    h += `<div class="row"><div class="main"><div class="name">${esc(r.host.name)}'s room</div><div class="sub">${esc(r.title || "no game yet")} &middot; ${r.taken}/${r.seats} seats ${r.private ? chip("PRIVATE") : ""}${r.playing ? chip("PLAYING", "ok") : ""}</div><div class="sub">${esc(r.who.join(", "))}</div></div><div class="btns">`;
    if (r.can_join) h += btn("Join", {op: "join", room: r.id}, "pri") + btn("Watch", {op: "join", room: r.id, watch: true});
    h += `</div></div>`;
  }
  if (!st.room) h += `<div class="bar">${btn("Create a room", {op: "create"}, "pri fit")}${btn("Private room", {op: "create", private: true}, "fit")}</div><div class="sub" style="margin-top:6px">A private room: only players you invite can join.</div>`;
  const others = st.players.length - 1;
  h += `</section><section><h2>Players here: ${others ? "you + " + others : "just you"}</h2>`;
  for (const p of st.players) {
    h += `<div class="row"><div class="main"><div class="name">${esc(p.name)}${p.me ? " (you)" : ""}</div><div class="sub">${statusChip(p.status)}${p.invited ? chip("INVITED", "acc") : ""}</div></div><div class="btns">${p.invite ? btn("Invite", {op: "invite", player: p.id}) : ""}</div></div>`;
  }
  h += `</section>` + renderAdvanced(st.house);
  $("app").innerHTML = h;
}

document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-act],[data-sel],[data-ui],[data-ask]");
  if (!b || (b.disabled)) return;
  if (b.dataset.ask) { ask = JSON.parse(b.dataset.ask); render(lastLive); window.scrollTo({top: 0}); return; }
  if (b.dataset.act) { act(JSON.parse(b.dataset.act)); return; }
  if (b.dataset.ui === "noask") { ask = null; render(lastLive); return; }
  if (b.dataset.ui === "open") { showOpen = !showOpen; render(lastLive); return; }
  if (b.dataset.sel) { sel = b.dataset.sel; picking = false; render(lastLive); return; }
  if (b.dataset.ui === "cancel") { sel = null; render(lastLive); }
  if (b.dataset.ui === "pick") { picking = !picking; render(lastLive); }
});

function renderNotes(st) {
  const n = st.notes || [];
  $("notelist").innerHTML = n.length ? n.slice().reverse().map((x) => `<div><b>${esc(x.me ? "You" : x.from)}</b>${x.room ? "" : " (lobby)"}: ${esc(x.text)}</div>`).join("") : `<div class="empty">No notes yet.</div>`;
}
$("noteform").addEventListener("submit", async (e) => {
  e.preventDefault();
  const t = $("notetext"), text = t.value.trim();
  if (!text) return;
  try {
    const r = await fetch("/api/do", {method: "POST", headers: {"Content-Type": "application/json", "X-Switchboard": "1"}, body: JSON.stringify({op: "note", text: text})});
    const j = await r.json();
    if (j.ok) t.value = ""; else toast(j.error || "Refused.");
  } catch (err) { toast("Your helper did not answer."); }
  poll(true);
});

let lastLive = {}, polling = 0, ctl = null;
async function poll(now) {
  const mine = ++polling;
  if (ctl) ctl.abort();
  ctl = new AbortController();
  try {
    const r = await fetch("/api/state" + (now || !V ? "" : "?v=" + V), {cache: "no-store", signal: ctl.signal});
    if (mine !== polling) return;
    if (r.ok) {
      const j = await r.json();
      if (mine !== polling) return;
      V = j.v; S = j.state; lastLive = j.live;
      if (sel && S.room && ![...S.room.seats, ...S.room.watching].some((x) => x.id === sel)) sel = null;
      render(j.live);
    }
  } catch (e) {
    if (mine !== polling) return;
    $("app").innerHTML = `<section><div class="empty">Your helper is not answering. Trying again...</div></section>`;
    await new Promise((res) => setTimeout(res, 3000));
  }
  if (mine === polling) setTimeout(poll, 50);
}
poll(true);
</script></body></html>
"""


THEME_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
THEME_VAR_RE = re.compile(r"^[a-z][a-z0-9-]{0,31}$")
THEME_VALUE_RE = re.compile(r"^[^<>{};\\\"]{1,200}$")  # one CSS value: it cannot leave its declaration or the <style>
THEME_TEXT_MAX = 40


def theme_name(title):
    """The theme a program's title names: AETHER -> aether, SATIATOR MENU -> satiator-menu; None when it names none."""
    name = re.sub(r"[^a-z0-9_-]+", "-", title.strip().lower()).strip("-")
    return name if THEME_NAME_RE.match(name) else None


def load_theme(name, folder=THEMES_DIR):
    """(theme, None) from folder/NAME.json, or (None, why). A theme is only a look: {"title": the tab's title,
    "header": [the header's line, an optional small second line], "color": the browser's theme-color, "vars": {a CSS
    variable of the page, without its --: one value}}; every key is optional. Nothing in it can stop the helper."""
    if not isinstance(name, str) or not THEME_NAME_RE.match(name):
        return None, "not a theme name"
    try:
        with open(os.path.join(folder, name + ".json"), encoding="utf-8") as f:
            raw = json.load(f)
    except FileNotFoundError:
        return None, "no %s.json in %s" % (name, folder)
    except (OSError, ValueError) as e:
        return None, "unreadable: %s" % e
    if not isinstance(raw, dict):
        return None, "not a JSON object"
    title, header, color, cvars = raw.get("title"), raw.get("header", []), raw.get("color"), raw.get("vars", {})
    if isinstance(header, str):
        header = [header]
    if not (isinstance(header, list) and len(header) <= 2 and
            all(isinstance(x, str) and 0 < len(x) <= THEME_TEXT_MAX for x in header)):
        return None, "header: one or two short lines"
    if title is not None and not (isinstance(title, str) and 0 < len(title) <= THEME_TEXT_MAX):
        return None, "title: one short line"
    if color is not None and not (isinstance(color, str) and THEME_VALUE_RE.match(color)):
        return None, "color: one CSS colour"
    if not isinstance(cvars, dict):
        return None, "vars: an object"
    for k, v in cvars.items():
        if not (THEME_VAR_RE.match(k) and isinstance(v, str) and THEME_VALUE_RE.match(v)):
            return None, "vars: %r is not a variable name with one CSS value" % (k,)
    return {"title": title, "header": header, "color": color, "vars": dict(cvars)}, None


def _html_text(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def companion_html(theme=None):
    """The page in a theme's look (load_theme), or switchboard's own (None)."""
    theme = theme or {}
    head, header = "", theme.get("header") or ["SATURN ONLINE"]
    if theme.get("color"):
        head += '\n<meta name="theme-color" content="%s">' % _html_text(theme["color"])
    if theme.get("vars"):
        head += "\n<style>:root{%s}</style>" % ";".join("--%s:%s" % kv for kv in sorted(theme["vars"].items()))
    h1 = _html_text(header[0]) + ("<small>%s</small>" % _html_text(header[1]) if len(header) > 1 else "")
    fill = {"TITLE": _html_text(theme.get("title") or "Saturn Online"), "THEME": head, "HEADER": h1}
    return re.sub(r"@@(TITLE|THEME|HEADER)@@", lambda m: fill[m.group(1)], COMPANION_PAGE)    # one pass: text stays text


COMPANION_HTML = companion_html()


LTC_PAD = 0x13              # PAD's body in the link test stream: an LT_CTRL (linktest/lt.h)
PAD_BITS = collections.OrderedDict((("B", 0x0001), ("C", 0x0002), ("A", 0x0004), ("START", 0x0008), ("UP", 0x0010),
                                    ("DOWN", 0x0020), ("LEFT", 0x0040), ("RIGHT", 0x0080), ("L", 0x0800), ("Z", 0x1000),
                                    ("Y", 0x2000), ("X", 0x4000), ("R", 0x8000)))     # smpcpad.h PAD_*: 1 = held
PAD_ABCS = 0x000F
PAD_FIELDS = 6              # a pad command's hold when it names none
PAD_COMBO_FIELDS = 20       # menu: A+B+C+Start held past the discs' PAD_COMBO_FRAMES (8)
CTL_SOCK = "sbhelper_ctl.sock"
CTL_WAIT_S = 15.0           # a pad or load not delivered by then is answered as failed
CTL_GAP_S = 0.1             # after a pad's hold (counted at 50 fields/s) before the next pad goes
CTL_DISCS = {"SBLINK": LT_MATCH}    # disc names whose title is not their name
CTL_LINE_MAX = 4096         # a ctl command line: a note's text and its UTF-8



/* Live arena. The browser only OBSERVES: the server runs the debate (services/runner.py) and the
   countdown is computed from a database deadline, so refresh / navigation never changes it. */
const $ = id => document.getElementById(id);
const pref = k => localStorage.getItem(k) !== '0';
const esc = s => { const d = document.createElement('div'); d.textContent = s ?? ''; return d.innerHTML; };
const RING = 2 * Math.PI * 54;
let S = null, prev = null, offset = 0, after = 0, cur = null, busy = false, shown = false, lastRem = null;
const TURN = () => (S ? S.turn_seconds : 60);
const clock = s => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
const done = () => S && S.status === 'completed';

function remaining() {                       // seconds left for the current speaker, or null
  if (!S) return null;
  if (done()) return 0;
  if (S.run_state === 'running' && S.deadline != null) return Math.max(0, (S.deadline - (Date.now() + offset)) / 1000);
  if (S.run_state === 'paused' && S.paused_remaining != null) return S.paused_remaining;
  return null;
}

function addMessage(m) {
  if (cur) cur.p.textContent = cur.text;
  const el = document.createElement('article');
  el.className = 'msg ' + m.role.toLowerCase();
  el.innerHTML = `<header>${Avatar.svg(m.agent, 28)}<b>${esc(m.agent)}</b><span class="chip ${m.role.toLowerCase()}">${esc(m.role)}</span><span class="ph">${esc(m.phase)}</span></header><p></p>`;
  const p = el.querySelector('p'); p.textContent = m.content;
  $('log').append(el);
  cur = m.phase === 'AI Judge Verdict' ? null : { p, text: m.content, words: m.content.split(/\s+/).length };
  if (shown && pref('pref_autoscroll')) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
}

/* ---- sounds, driven only by real backend transitions seen live on this page ---- */
function windowEnded(idx) {                  // the current speaker's server deadline just passed
  if (idx >= 0 && SEQ[idx] !== SEQ[idx + 1]) Sound.once(`snd:${ID}:phase${idx}`, 'round');  // last speech of its phase
}

function tick() {
  if (!S) return;
  const rem = remaining(), T = TURN();
  if (S.run_state === 'running' && rem != null && lastRem != null && lastRem > 0 && rem <= 0) windowEnded(S.n_msgs - 1);
  lastRem = rem;
  $('clock').textContent = S.scoring ? '…' : clock(rem == null ? (done() ? 0 : T) : rem);
  $('clockNote').textContent = done() ? 'finished' : S.scoring ? 'judge is scoring' : rem == null ? (S.run_state === 'idle' ? 'one minute per turn' : 'preparing') : S.run_state === 'paused' ? 'paused' : 'time left';
  const frac = done() || rem == null ? (done() ? 0 : 1) : rem / T;
  const ring = $('ringP'); ring.style.strokeDashoffset = RING * (1 - frac);
  ring.dataset.low = !done() && rem != null && rem <= 10 ? '1' : '0';
  if (cur && rem != null && !done()) {
    const secs = Math.max(2, Math.min(T, cur.words / 150 * 60)), f = Math.min(1, (T - rem) / secs), w = cur.text.split(' ');
    cur.p.textContent = f >= 1 ? cur.text : w.slice(0, Math.max(1, Math.ceil(w.length * f))).join(' ');
  } else if (cur) cur.p.textContent = cur.text;
  const n = S.n_msgs, pct = done() ? 1 : (rem != null && n > 0 ? n - 1 + (T - rem) / T : n) / S.total;
  $('bar').style.width = Math.min(100, pct * 100) + '%';
  $('soundHint').hidden = !Sound.needsGesture();
  $('miniClock').textContent = $('clock').textContent; $('miniPhase').textContent = $('phase').textContent; $('mini').dataset.on = done() ? '0' : '1';
}

function render() {
  const b = $('badge'); b.textContent = S.label; b.className = 'badge ' + S.label.toLowerCase().replace(' ', '-');
  $('stage').dataset.state = S.label.toLowerCase().replace(' ', '-');
  $('phase').textContent = done() ? 'Finished' : S.run_state === 'idle' ? 'Ready to begin' : S.scoring ? 'AI Judge Verdict' : (S.phase || 'Starting');
  const rem = remaining();
  const who = done() || S.run_state === 'idle' ? '' : S.scoring ? 'Judge is scoring both speakers' : S.run_state === 'paused' ? 'Debate paused' : S.speaker ? `${S.speaker} (${S.role}) ${rem == null ? 'is preparing…' : 'has the floor'}` : '';
  $('speakerLine').textContent = who;
  for (const [role, id] of [['PRO', 'sidePro'], ['CON', 'sideCon'], ['JUDGE', 'sideJudge']]) {
    const el = $(id), mine = S.run_state === 'running' && S.role === role && !done();
    el.classList.toggle('speaking', mine && (rem != null || S.scoring));
    el.classList.toggle('preparing', mine && rem == null && !S.scoring);
    el.querySelector('.sp').textContent = mine ? (S.scoring ? 'Scoring…' : rem == null ? 'Preparing…' : 'Speaking') : '';
  }
  $('stepTxt').textContent = done() ? 'Debate complete' : `Turn ${Math.min(S.n_msgs, S.total - 1)} of ${S.total - 1}`;
  document.querySelectorAll('.pills span').forEach(x => x.classList.toggle('on', x.dataset.p === (done() || S.scoring ? 'AI Judge Verdict' : S.phase)));
  $('pills').hidden = !pref('pref_pills');
  const go = $('go'), act = { idle: ['start', 'Begin debate', 'play'], running: ['pause', 'Pause debate', 'pause'], paused: ['resume', 'Resume debate', 'play'] }[S.run_state];
  go.hidden = done() || S.scoring || !act;
  if (act) { go.dataset.action = act[0]; go.innerHTML = `<svg class="ic"><use href="#i-${act[2]}"/></svg>${act[1]}`; go.classList.toggle('ghost', act[0] === 'pause'); }
  $('err').textContent = S.error ? `The debate paused because of an error: ${S.error}. Press Resume to try again.` : '';
  if (done() && S.result && !$('result').firstChild) showResult(S.result);
}

function apply(state) {
  offset = state.server_now - Date.now();
  prev = S; S = state;
  state.messages.forEach(m => { addMessage(m); after = Math.max(after, m.id); });
  if (prev) {                                // transitions observed live (never on first load / refresh)
    if (prev.run_state === 'idle' && state.run_state === 'running') Sound.once(`snd:${ID}:start`, 'start');
    if (prev.status !== 'completed' && state.status === 'completed' && state.result)
      Sound.once(`snd:${ID}:final`, state.result.result_type === 'draw' ? 'draw' : 'win');
  }
  shown = true; render(); tick();
}

async function poll() {
  try { const r = await fetch(`/api/debates/${ID}/state?after=${after}`); if (r.ok) apply(await r.json()); } catch (e) { /* offline: retry */ }
  if (!(done() && $('result').firstChild)) setTimeout(poll, 1500);
}

$('go').onclick = async () => {
  if (busy) return; busy = true; $('go').disabled = true; $('err').textContent = '';
  try {
    const r = await fetch(`/api/debates/${ID}/${$('go').dataset.action}?after=${after}`, { method: 'POST' });
    const d = await r.json(); if (!r.ok) throw new Error(d.error || 'Request failed'); apply(d);
  } catch (e) { $('err').textContent = e.message; }
  busy = false; $('go').disabled = false;
};

/* ---------- winner / draw screen ---------- */
const TROPHY = '<svg class="trophy" viewBox="0 0 64 64"><defs><linearGradient id="tg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fde68a"/><stop offset="1" stop-color="#f59e0b"/></linearGradient></defs><path d="M18 8h28v14a14 14 0 0 1-28 0z" fill="url(#tg)"/><path d="M18 12H8v4a10 10 0 0 0 10 10M46 12h10v4a10 10 0 0 1-10 10" fill="none" stroke="#f59e0b" stroke-width="3"/><rect x="28" y="36" width="8" height="10" fill="#d97706"/><rect x="20" y="46" width="24" height="7" rx="2" fill="url(#tg)"/></svg>';
const SCALES = '<svg class="trophy" viewBox="0 0 64 64" fill="none" stroke="#c4b5fd" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M32 10v40M20 50h24M14 20h36M14 20 8 36a8 6 0 0 0 12 0zM50 20l-6 16a8 6 0 0 0 12 0z"/></svg>';
function scoreRing(v) {
  const C = 2 * Math.PI * 34;
  return `<svg class="sring" viewBox="0 0 80 80"><circle cx="40" cy="40" r="34" class="trk"/><circle cx="40" cy="40" r="34" class="prg" stroke-dasharray="${C}" stroke-dashoffset="${C}" data-to="${C * (1 - v / 100)}"/></svg><b>${esc(v)}</b>`;
}
function showResult(r) {
  const draw = r.result_type === 'draw', hybrid = r.method === 'hybrid_evaluation';
  const win = draw ? null : (r.winner_role === 'PRO' ? r.pro : r.con);
  const card = (s, role) => `<div class="sc ${role.toLowerCase()} ${!draw && r.winner_role === role ? 'win' : ''}"><div class="ringbox">${scoreRing(s.final)}</div>
    <div class="who">${Avatar.svg(s.name, 40)}<div><b>${esc(s.name)}</b><span class="chip ${role.toLowerCase()}">${role}${!draw && r.winner_role === role ? ' · WINNER' : ''}</span></div></div><small class="muted">final score / 100</small></div>`;
  const rows = CRIT.map(([k, label, mx]) => `<div class="crit"><b class="pro">${r.pro.main[k]}</b><div class="b l"><i style="--w:${r.pro.main[k] / mx * 100}%"></i></div><span>${esc(label)}</span><div class="b r"><i style="--w:${r.con.main[k] / mx * 100}%"></i></div><b class="con">${r.con.main[k]}</b></div>`).join('');
  const dots = draw ? '' : '<div class="confetti" aria-hidden="true">' + Array.from({ length: 16 }, (_, i) => `<i style="--i:${i}"></i>`).join('') + '</div>';
  $('result').innerHTML = `<section class="finish ${draw ? 'draw' : 'won'}" id="finish">${dots}
    <div class="ribbon">DEBATE FINISHED</div><span class="badge completed">COMPLETED</span>
    ${draw ? `<div class="duo">${Avatar.svg(r.pro.name, 84)}${SCALES}${Avatar.svg(r.con.name, 84)}</div><h2 class="headline">IT'S A DRAW!</h2><p class="sub">Neither speaker came out ahead.</p>`
      : `<div class="podium">${TROPHY}<div class="halo">${Avatar.svg(win.name, 120)}</div></div><div class="eyebrow">WINNER</div><h2 class="headline">${esc(win.name)}</h2><p class="sub">Winning side: <b class="${r.winner_role.toLowerCase()}">${r.winner_role}</b></p>`}
    <p class="method">Decision method: <b>${hybrid ? 'Hybrid Evaluation' : 'Main Judge'}</b>${hybrid ? ` · judge ${r.pro.main.total}–${r.con.main.total}, rules ${r.pro.rule_total}–${r.con.rule_total}` : ''}</p>
    <div class="scorecards">${card(r.pro, 'PRO')}${card(r.con, 'CON')}</div>
    <h3>Criterion breakdown</h3><div class="crits"><div class="crit head"><b class="pro">${esc(r.pro.name)}</b><span></span><span></span><span></span><b class="con">${esc(r.con.name)}</b></div>${rows}</div>
    <h3>The judge's verdict</h3><p class="pre">${esc(r.verdict)}</p>
    <details><summary>Judge's notes on each speaker</summary><p class="pre"><b class="pro">${esc(r.pro.name)}.</b> ${esc(r.pro.feedback)}</p><p class="pre"><b class="con">${esc(r.con.name)}.</b> ${esc(r.con.feedback)}</p></details>
    <div class="actions"><a class="btn ghost" href="/history">View history</a><a class="btn" href="/new">Start another debate</a></div></section>`;
  requestAnimationFrame(() => requestAnimationFrame(() => document.querySelectorAll('.sring .prg').forEach(c => c.style.strokeDashoffset = c.dataset.to)));
  if (pref('pref_autoscroll') && shown) $('finish').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

document.addEventListener('sound-unlocked', () => { $('soundHint').hidden = true; });
if ('IntersectionObserver' in window) new IntersectionObserver(([e]) => $('mini').classList.toggle('show', !e.isIntersecting)).observe(document.querySelector('.clockwrap'));
setInterval(tick, 250);
poll();
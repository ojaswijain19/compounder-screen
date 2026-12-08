// Compounder Screen service on Cloudflare Workers (free plan):
//   GET  /?s=NVDA,MSFT        live quotes (cached 20s at the edge)
//   POST /link                save a portfolio from the website, returns calendar + Telegram links
//   GET  /cal/<id>.ics        calendar feed for that portfolio (earnings, results, market holidays)
//   POST /tg/<hook>           Telegram bot webhook
//   cron every 5 minutes      price-move alerts, new SEC filings, pre-market and after-close digests
// Bindings: KV namespace DB. Secrets: TG_TOKEN, TG_HOOK, SEC_UA.
const SITE = 'https://ojaswijain19.github.io/compounder-screen/';
const ALLOW = ['https://ojaswijain19.github.io', 'http://localhost:8771'];
const r4 = v => (v == null ? null : Number(Number(v).toPrecision(5)));
const HOL = new Set(['2026-12-25','2027-01-01','2027-01-18','2027-02-15','2027-03-26','2027-05-31','2027-06-18','2027-07-05','2027-09-06','2027-11-25','2027-12-24']);
const EARLY = new Set(['2026-12-24','2027-11-26']);

/* ---------- helpers ---------- */
function etNow(d = new Date()) {
  const o = {}; new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23', weekday: 'short' }).formatToParts(d).forEach(p => o[p.type] = p.value);
  return { date: `${o.year}-${o.month}-${o.day}`, mins: +o.hour * 60 + +o.minute, wd: o.weekday };
}
function sessionNow() {
  const e = etNow(); if (e.wd === 'Sat' || e.wd === 'Sun' || HOL.has(e.date)) return { st: 'closed', ...e };
  const close = EARLY.has(e.date) ? 13 * 60 : 16 * 60, post = EARLY.has(e.date) ? 17 * 60 : 20 * 60;
  const st = e.mins < 240 ? 'closed' : e.mins < 570 ? 'pre' : e.mins < close ? 'open' : e.mins < post ? 'after' : 'closed';
  return { st, close, ...e };
}
const money = v => (v < 0 ? '-' : '') + '$' + Math.abs(v).toLocaleString('en-US', { maximumFractionDigits: Math.abs(v) < 100 ? 2 : 0 });
const pct = v => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v * 100).toFixed(1) + '%';
const esc = s => String(s ?? '').replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
const rid = n => [...crypto.getRandomValues(new Uint8Array(n))].map(b => 'abcdefghijkmnpqrstuvwxyz23456789'[b % 32]).join('');
async function site(path, ttl = 3600) {
  try { const r = await fetch(SITE + path, { cf: { cacheTtl: ttl, cacheEverything: true } }); return r.ok ? await r.json() : null; } catch (e) { return null; }
}
async function fetchQuotes(syms) {
  const out = { t: Math.floor(Date.now() / 1000), s: {}, reg: null };
  const chunks = []; for (let i = 0; i < syms.length; i += 20) chunks.push(syms.slice(i, i + 20));
  await Promise.all(chunks.map(async c => {
    try {
      const r = await fetch('https://query1.finance.yahoo.com/v7/finance/spark?symbols=' + c.join(',') + '&range=1d&interval=5m&includePrePost=true', { headers: { 'User-Agent': 'Mozilla/5.0' } });
      if (!r.ok) return;
      const j = await r.json();
      for (const it of (j.spark && j.spark.result) || []) {
        const resp = it.response && it.response[0]; if (!resp) continue;
        const m = resp.meta || {}, ts = resp.timestamp || [], cl = ((resp.indicators || {}).quote || [{}])[0].close || [];
        const pts = []; ts.forEach((a, i) => { if (cl[i] != null) pts.push([a, cl[i]]); });
        const last = pts.length ? pts[pts.length - 1][1] : m.regularMarketPrice, lts = pts.length ? pts[pts.length - 1][0] : m.regularMarketTime;
        const step = Math.max(1, Math.ceil(pts.length / 40)), spark = pts.filter((_, i) => i % step === 0).map(p => r4(p[1]));
        if (pts.length && spark[spark.length - 1] !== r4(last)) spark.push(r4(last));
        out.s[it.symbol] = [r4(last), r4(m.previousClose ?? m.chartPreviousClose), r4(m.regularMarketPrice), lts, spark, r4(m.regularMarketDayHigh), r4(m.regularMarketDayLow), pts.length ? pts[0][0] : null];
        const ctp = m.currentTradingPeriod && m.currentTradingPeriod.regular;
        if (ctp && !out.reg) out.reg = [ctp.start, ctp.end];
      }
    } catch (e) {}
  }));
  return out;
}
const cleanH = h => (Array.isArray(h) ? h : []).filter(x => x && /^[A-Z0-9.\-]{1,10}$/.test(String(x.t || '').toUpperCase()) && +x.q > 0)
  .slice(0, 100).map(x => ({ t: String(x.t).toUpperCase(), q: +x.q, c: +x.c > 0 ? +x.c : 0 }));
async function tg(env, chat, text) {
  if (!env.TG_TOKEN) { console.log('TG->' + chat + ': ' + text); return; }
  await fetch(`https://api.telegram.org/bot${env.TG_TOKEN}/sendMessage`, { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ chat_id: chat, text, parse_mode: 'HTML', disable_web_page_preview: true }) });
}

/* ---------- portfolio summary text ---------- */
function liveChange(q, st) { // move used for alerts: vs previous close
  if (!q || q[0] == null || !q[1]) return null; return q[0] / q[1] - 1;
}
function portfolioText(h, Q, title) {
  let tv = 0, tc = 0, tcv = 0, td = 0; const lines = [];
  for (const x of h) {
    const q = Q.s[x.t]; if (!q || q[0] == null) { lines.push(`<b>${x.t}</b>  no price`); continue; }
    const v = x.q * q[0], ch = liveChange(q); tv += v; if (q[1]) td += x.q * (q[0] - q[1]);
    if (x.c) { tc += x.q * x.c; tcv += v; }
    lines.push(`<b>${x.t}</b>  $${q[0].toFixed(2)}  ${ch == null ? '' : pct(ch)}  ·  ${money(v)}${x.c ? '  ·  P&L ' + pct(v / (x.q * x.c) - 1) : ''}`);
  }
  lines.sort();
  return `<b>${title}</b>\nValue ${money(tv)}  ·  today ${td >= 0 ? '+' : ''}${money(td)}${tc ? `\nUnrealised P&L ${money(tcv - tc)} (${pct(tcv / tc - 1)})` : ''}\n\n` + lines.join('\n');
}

/* ---------- calendar feed ---------- */
function icsDate(d) { return d.replace(/-/g, ''); }
function fold(line) { const out = []; while (line.length > 74) { out.push(line.slice(0, 74)); line = ' ' + line.slice(74); } out.push(line); return out.join('\r\n'); }
const icsEsc = s => String(s).replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\n/g, '\\n');
async function calendar(id, env) {
  const p = await env.DB.get('p:' + id, 'json'); if (!p) return new Response('Not found', { status: 404 });
  const [ev, dir] = await Promise.all([site('events.json', 3600), site('bot.json', 86400)]);
  const tickers = [...new Set(p.h.map(x => x.t))], now = new Date().toISOString().replace(/[-:]/g, '').slice(0, 15) + 'Z';
  const L = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Compounder Screen//EN', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH', 'X-WR-CALNAME:Compounder · My stocks', 'X-WR-CALDESC:Earnings dates\\, results releases and US market holidays for your holdings', 'REFRESH-INTERVAL;VALUE=DURATION:PT6H', 'X-PUBLISHED-TTL:PT6H'];
  const add = (uid, date, summary, desc, url) => { const d = icsDate(date), n = new Date(Date.UTC(+date.slice(0, 4), +date.slice(5, 7) - 1, +date.slice(8, 10) + 1)).toISOString().slice(0, 10).replace(/-/g, '');
    L.push('BEGIN:VEVENT', 'UID:' + uid + '@compounder-screen', 'DTSTAMP:' + now, 'DTSTART;VALUE=DATE:' + d, 'DTEND;VALUE=DATE:' + n, fold('SUMMARY:' + icsEsc(summary)), fold('DESCRIPTION:' + icsEsc(desc)), ...(url ? [fold('URL:' + url)] : []), 'TRANSP:TRANSPARENT', 'END:VEVENT'); };
  for (const t of tickers) {
    const nm = dir && dir[t] ? dir[t][0] : t, e = ev && ev.earn[t], r = ev && ev.res[t];
    if (e) add(`earn-${t}-${e[0]}`, e[0], `${t} earnings${e[4] ? ' (estimated)' : ''}`, `${nm} reports${e[2] ? ' the quarter ending ' + e[2] : ''} (${e[1]}).${e[3] ? ' Consensus EPS ' + e[3] + '.' : ''}\nDetails: ${SITE}#s-${t}`, SITE + '#s-' + t);
    if (r) add(`res-${t}-${r[0]}`, r[0], `${t} results filed`, `${nm} filed its results release with the SEC.\n${r[1]}`, r[1]);
  }
  for (const [d, n, early] of (ev && ev.hol) || []) add(`hol-${d}`, d, early ? `US market closes early (1 pm ET): ${n}` : `US market closed: ${n}`, 'NYSE and Nasdaq holiday schedule.', null);
  L.push('END:VCALENDAR');
  return new Response(L.join('\r\n') + '\r\n', { headers: { 'content-type': 'text/calendar; charset=utf-8', 'cache-control': 'public, max-age=1800' } });
}

/* ---------- Telegram bot ---------- */
const HELP = `<b>Compounder bot</b>
Add holdings: <code>/add NVDA 10 131.50</code> (ticker, shares, optional average cost in $)
Or just type <code>NVDA 10 131.5</code>
/portfolio  value, today's move and P&L
/remove NVDA
/calendar  link to add earnings dates to your calendar
/moves 5  alert threshold for daily moves (%)
/alerts off  pause alerts · /alerts on
/digest  send the daily summary now

You'll get: moves beyond your threshold (checked every 5 min in US hours), new SEC filings and results for your stocks, a pre-market brief and an after-close recap.`;
async function getUser(env, chat) { return (await env.DB.get('u:' + chat, 'json')) || null; }
async function ensureUser(env, chat) {
  let u = await getUser(env, chat);
  if (!u) { const id = rid(12), key = rid(16); u = { pid: id, alerts: true, th: 5 }; await env.DB.put('p:' + id, JSON.stringify({ h: [], key, chat })); await env.DB.put('u:' + chat, JSON.stringify(u));
    const idx = (await env.DB.get('idx', 'json')) || []; if (!idx.includes(chat)) { idx.push(chat); await env.DB.put('idx', JSON.stringify(idx)); } }
  return u;
}
async function onTelegram(req, env, url) {
  const upd = await req.json(); const m = upd.message || upd.edited_message; if (!m || !m.text) return new Response('ok');
  const chat = String(m.chat.id), text = m.text.trim(), [cmd0, ...args] = text.split(/\s+/), cmd = cmd0.toLowerCase().replace(/@.*/, '');
  const say = t => tg(env, chat, t);
  if (cmd === '/start') {
    const code = args[0];
    if (code && /^[a-z0-9]{12}$/.test(code)) {
      const p = await env.DB.get('p:' + code, 'json');
      if (p) { const old = await getUser(env, chat); const u = { pid: code, alerts: true, th: (old && old.th) || 5 }; p.chat = chat; await env.DB.put('p:' + code, JSON.stringify(p)); await env.DB.put('u:' + chat, JSON.stringify(u));
        const idx = (await env.DB.get('idx', 'json')) || []; if (!idx.includes(chat)) { idx.push(chat); await env.DB.put('idx', JSON.stringify(idx)); }
        await say(`Linked to your Compounder portfolio: ${p.h.length} holdings. I'll alert you on moves beyond 5%, new filings and results, and send a brief before the US open and a recap after the close.\n\n/portfolio to see it now · /help for commands`); return new Response('ok'); }
    }
    await ensureUser(env, chat); await say(HELP); return new Response('ok');
  }
  const u = await ensureUser(env, chat); const p = (await env.DB.get('p:' + u.pid, 'json')) || { h: [] };
  const savep = async () => env.DB.put('p:' + u.pid, JSON.stringify(p));
  const dir = await site('bot.json', 86400) || {};
  let m2;
  if (cmd === '/add' || (m2 = text.toUpperCase().match(/^([A-Z][A-Z0-9.\-]{0,9})\s+([\d.]+)(?:\s+\$?([\d.]+))?$/))) {
    const [t, q, c] = cmd === '/add' ? [String(args[0] || '').toUpperCase(), +args[1], +String(args[2] || '0').replace('$', '')] : [m2[1], +m2[2], +(m2[3] || 0)];
    if (!t || !(q > 0)) { await say('Use: <code>/add NVDA 10 131.50</code>'); return new Response('ok'); }
    const tt = t.replace('.', '-'); if (Object.keys(dir).length && !dir[tt]) await say(`Note: ${esc(tt)} isn't in the Compounder universe, so only its price is tracked.`);
    const ex = p.h.find(x => x.t === tt); if (ex) { const tot = ex.q + q; ex.c = c && ex.c ? (ex.c * ex.q + c * q) / tot : (c || ex.c); ex.q = tot; } else p.h.push({ t: tt, q, c: c || 0 });
    await savep(); await say(`Added ${q} ${esc(tt)}${c ? ' at $' + c : ''}. You now track ${p.h.length} holdings.`); return new Response('ok');
  }
  if (cmd === '/remove') { const t = String(args[0] || '').toUpperCase(); p.h = p.h.filter(x => x.t !== t); await savep(); await say(`Removed ${esc(t)}.`); return new Response('ok'); }
  if (cmd === '/portfolio' || cmd === '/p') {
    if (!p.h.length) { await say('No holdings yet. Add one: <code>/add MSFT 5 420</code>'); return new Response('ok'); }
    const Q = await fetchQuotes(p.h.map(x => x.t)); await say(portfolioText(p.h, Q, 'Your portfolio')); return new Response('ok');
  }
  if (cmd === '/calendar') { await say(`Add your earnings calendar (updates itself):\n\niPhone: open this link and tap Subscribe\nwebcal://${url.host}/cal/${u.pid}.ics\n\nGoogle Calendar: Other calendars → + → From URL, paste\nhttps://${url.host}/cal/${u.pid}.ics`); return new Response('ok'); }
  if (cmd === '/moves') { const th = Math.max(1, Math.min(50, +args[0] || 5)); u.th = th; await env.DB.put('u:' + chat, JSON.stringify(u)); await say(`Daily-move alerts set to ±${th}%.`); return new Response('ok'); }
  if (cmd === '/alerts') { u.alerts = String(args[0] || '').toLowerCase() !== 'off'; await env.DB.put('u:' + chat, JSON.stringify(u)); await say(u.alerts ? 'Alerts on.' : 'Alerts paused. /alerts on to resume.'); return new Response('ok'); }
  if (cmd === '/digest') { await sendDigest(env, chat, p, sessionNow().st === 'pre' ? 'pre' : 'post'); return new Response('ok'); }
  await say(HELP); return new Response('ok');
}

/* ---------- digests and alerts (cron) ---------- */
async function sendDigest(env, chat, p, kind) {
  if (!p.h.length) return;
  const Q = await fetchQuotes(p.h.map(x => x.t)), ev = await site('events.json', 3600), today = etNow().date;
  const soon = p.h.map(x => [x.t, ev && ev.earn[x.t]]).filter(([, e]) => e && e[0] >= today && (new Date(e[0]) - new Date(today)) / 864e5 <= 7).sort((a, b) => a[1][0].localeCompare(b[1][0]));
  const movers = p.h.map(x => [x.t, liveChange(Q.s[x.t])]).filter(([, c]) => c != null).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 5);
  let t = portfolioText(p.h, Q, kind === 'pre' ? 'Pre-market brief' : 'After-close recap');
  if (movers.length) t += '\n\n<b>Biggest moves</b>\n' + movers.map(([k, c]) => `${k} ${pct(c)}`).join('  ·  ');
  if (soon.length) t += '\n\n<b>Earnings this week</b>\n' + soon.map(([k, e]) => `${k}: ${e[0]} ${e[1]}${e[4] ? ' (est.)' : ''}`).join('\n');
  t += `\n\n${SITE}#today`;
  await tg(env, chat, t);
}
async function edgarNew(env, state, dir) {
  const ua = env.SEC_UA || 'CompounderScreen research@example.com', byCik = {};
  for (const [t, v] of Object.entries(dir)) byCik[String(+v[1])] = t;
  const found = [];
  for (const type of ['8-K', '10-Q', '10-K', '4']) {
    try {
      const r = await fetch(`https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=${encodeURIComponent(type)}&company=&dateb=&owner=include&start=0&count=100&output=atom`, { headers: { 'User-Agent': ua } });
      if (!r.ok) continue; const x = await r.text(), last = state.seen[type] || '';
      let newest = last;
      for (const e of x.split('<entry>').slice(1)) {
        const upd = (e.match(/<updated>([^<]+)<\/updated>/) || [])[1] || '', title = (e.match(/<title>([^<]+)<\/title>/) || [])[1] || '', link = (e.match(/href="([^"]+)"/) || [])[1] || '';
        if (upd > newest) newest = upd; if (!last || upd <= last) continue;
        const cik = (title.match(/\((\d{10})\)/) || [])[1]; if (!cik) continue; const t = byCik[String(+cik)]; if (!t) continue;
        if (type === '4' && !/\(Issuer\)/.test(title)) continue;
        const items = [...e.matchAll(/Item (\d\.\d\d):\s*([^&<]+)/g)].map(m => m[1]);
        found.push({ t, type, link, items, upd });
      }
      state.seen[type] = newest;
    } catch (e) {}
  }
  return found;
}
const ITEM = { '2.02': 'reported results', '1.01': 'signed a material agreement', '2.01': 'completed an acquisition or sale', '5.02': 'announced a director or officer change', '8.01': 'announced another material event', '7.01': 'published an investor update', '2.05': 'announced restructuring costs', '2.06': 'took a material impairment', '4.02': 'said past financials should not be relied on', '1.05': 'disclosed a cybersecurity incident', '5.07': 'reported shareholder vote results', '3.01': 'got a listing notice' };
async function cron(env) {
  const s = sessionNow(); if (s.st === 'closed') return;
  const idx = (await env.DB.get('idx', 'json')) || []; if (!idx.length) return;
  let state = (await env.DB.get('state', 'json')) || { seen: {}, sent: {}, day: '' }, changed = false;
  if (state.day !== s.date) { state.sent = {}; state.day = s.date; changed = true; }
  const users = (await Promise.all(idx.map(async c => { const u = await getUser(env, c); if (!u || !u.alerts) return null; const p = await env.DB.get('p:' + u.pid, 'json'); return p && p.h.length ? { chat: c, u, p } : null; }))).filter(Boolean);
  if (!users.length) return;
  const dir = await site('bot.json', 86400) || {};
  const tick = [...new Set(users.flatMap(x => x.p.h.map(h => h.t)))];
  const Q = await fetchQuotes(tick);
  for (const { chat, u, p } of users) {
    const sent = state.sent[chat] = state.sent[chat] || {};
    const msgs = [];
    for (const h of p.h) {
      const c = liveChange(Q.s[h.t]); if (c == null) continue;
      const lvl = Math.floor(Math.abs(c) * 100 / u.th) * u.th; if (lvl < u.th) continue;
      const k = h.t + (c > 0 ? '+' : '-'); if ((sent[k] || 0) >= lvl) continue;
      sent[k] = lvl; changed = true;
      msgs.push(`${c > 0 ? '▲' : '▼'} <b>${h.t}</b> ${pct(c)} ${s.st === 'pre' ? 'in pre-market' : s.st === 'after' ? 'after hours' : 'today'} at $${Q.s[h.t][0].toFixed(2)}  ·  your position ${h.q * Q.s[h.t][0] >= 0 ? money(h.q * Q.s[h.t][0]) : ''}`);
    }
    if (msgs.length) await tg(env, chat, msgs.join('\n') + `\n${SITE}#today`);
    if (s.mins >= 540 && s.mins < 545 && !sent._pre) { sent._pre = 1; changed = true; await sendDigest(env, chat, p, 'pre'); }
    if (s.mins >= s.close + 15 && s.mins < s.close + 20 && !sent._post) { sent._post = 1; changed = true; await sendDigest(env, chat, p, 'post'); }
  }
  const before = JSON.stringify(state.seen); const fil = await edgarNew(env, state, dir); if (JSON.stringify(state.seen) !== before) changed = true;
  if (fil.length) for (const { chat, p } of users) {
    const mine = new Set(p.h.map(h => h.t)), f = fil.filter(x => mine.has(x.t)); if (!f.length) continue;
    await tg(env, chat, f.map(x => x.type === '4' ? `🔔 <b>${x.t}</b> insider trade filed (Form 4)\n${x.link}` : x.type === '8-K' ? `🔔 <b>${x.t}</b> ${x.items.filter(i => i !== '9.01').map(i => ITEM[i] || 'Item ' + i).join(', ') || 'filed an 8-K'}\n${x.link}` : `🔔 <b>${x.t}</b> filed its ${x.type === '10-K' ? 'annual report (10-K)' : 'quarterly report (10-Q)'}\n${x.link}`).join('\n\n'));
  }
  if (changed) await env.DB.put('state', JSON.stringify(state));
}

/* ---------- router ---------- */
export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url), origin = req.headers.get('Origin') || '';
    const cors = { 'Access-Control-Allow-Origin': ALLOW.includes(origin) ? origin : ALLOW[0], 'Vary': 'Origin', 'Access-Control-Allow-Methods': 'GET, POST, OPTIONS', 'Access-Control-Allow-Headers': 'content-type' };
    if (req.method === 'OPTIONS') return new Response(null, { headers: cors });
    const json = (o, extra) => new Response(typeof o === 'string' ? o : JSON.stringify(o), { headers: { ...cors, 'content-type': 'application/json', ...(extra || {}) } });
    if (url.pathname.startsWith('/tg/')) {
      if (!env.TG_HOOK || url.pathname !== '/tg/' + env.TG_HOOK || req.headers.get('X-Telegram-Bot-Api-Secret-Token') !== env.TG_HOOK) return new Response('no', { status: 403 });
      return onTelegram(req, env, url);
    }
    const cm = url.pathname.match(/^\/cal\/([a-z0-9]{12})\.ics$/); if (cm) return calendar(cm[1], env);
    if (url.pathname === '/link' && req.method === 'POST') {
      if (!ALLOW.includes(origin)) return json({ error: 'origin' });
      const b = await req.json().catch(() => ({})), h = cleanH(b.h);
      let id = b.id, p = id && /^[a-z0-9]{12}$/.test(id) ? await env.DB.get('p:' + id, 'json') : null;
      if (p && p.key === b.key) { p.h = h; } else { id = rid(12); p = { h, key: rid(16) }; }
      await env.DB.put('p:' + id, JSON.stringify(p));
      return json({ id, key: p.key, linked: !!p.chat, cal: `https://${url.host}/cal/${id}.ics`, tg: env.TG_BOT ? `https://t.me/${env.TG_BOT}?start=${id}` : null });
    }
    // live quotes
    const syms = [...new Set((url.searchParams.get('s') || '').toUpperCase().split(','))].filter(s => /^[A-Z0-9.\-=]{1,10}$/.test(s)).slice(0, 60).sort();
    if (!syms.length) return json('{"s":{}}');
    const key = new Request('https://cache.local/q?' + syms.join(',')), cache = caches.default, hit = await cache.match(key);
    if (hit) return json(await hit.text(), { 'Cache-Control': 'public, max-age=15', 'x-cache': 'hit' });
    const body = JSON.stringify(await fetchQuotes(syms));
    ctx.waitUntil(cache.put(key, new Response(body, { headers: { 'content-type': 'application/json', 'Cache-Control': 'public, max-age=20' } })));
    return json(body, { 'Cache-Control': 'public, max-age=15', 'x-cache': 'miss' });
  },
  async scheduled(event, env, ctx) { ctx.waitUntil(cron(env)); }
};

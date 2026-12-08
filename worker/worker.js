// Live US quotes for Compounder Screen. Runs on Cloudflare Workers (free plan).
// GET /?s=NVDA,MSFT  ->  {"t":epoch,"reg":[open,close],"s":{"NVDA":[last,prevClose,regular,lastTradeEpoch,[intraday...],dayHigh,dayLow,firstEpoch]}}
// Responses are cached at the edge for 20 seconds, so many visitors share one upstream request.
const ALLOW = ['https://ojaswijain19.github.io', 'http://localhost:8771'];
const r4 = v => (v == null ? null : Number(Number(v).toPrecision(5)));
export default {
  async fetch(req, env, ctx) {
    const origin = req.headers.get('Origin') || '';
    const cors = { 'Access-Control-Allow-Origin': ALLOW.includes(origin) ? origin : ALLOW[0], 'Vary': 'Origin', 'Access-Control-Allow-Methods': 'GET, OPTIONS' };
    if (req.method === 'OPTIONS') return new Response(null, { headers: cors });
    const url = new URL(req.url);
    const syms = [...new Set((url.searchParams.get('s') || '').toUpperCase().split(','))].filter(s => /^[A-Z0-9.\-]{1,10}$/.test(s)).slice(0, 60).sort();
    const json = (body, extra) => new Response(body, { headers: { ...cors, 'content-type': 'application/json', 'Cache-Control': 'public, max-age=15', ...(extra || {}) } });
    if (!syms.length) return json('{"s":{}}');
    const key = new Request('https://cache.local/q?' + syms.join(','));
    const cache = caches.default;
    const hit = await cache.match(key);
    if (hit) return json(await hit.text(), { 'x-cache': 'hit' });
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
    const body = JSON.stringify(out);
    ctx.waitUntil(cache.put(key, new Response(body, { headers: { 'content-type': 'application/json', 'Cache-Control': 'public, max-age=20' } })));
    return json(body, { 'x-cache': 'miss' });
  }
};

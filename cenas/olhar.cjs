// Quadros da cena em segundos, direto no navegador, sem gerar o vídeo.
// uso: node olhar.cjs <puppeteer-core> <navegador> <gsap.min.js> <pasta comp> <pasta de saída> <tempos> <w> <h> <escala>
const http = require("http"), fs = require("fs"), path = require("path");
const [, , pptr, nav, gsapJs, comp, saida, tempos, w, h, escala] = process.argv, pp = require(pptr);
const TIPOS = { ".html": "text/html", ".js": "text/javascript", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".mp4": "video/mp4", ".ttf": "font/ttf" };
(async () => {
  const raiz = path.resolve(comp) + path.sep;
  const s = http.createServer((q, r) => {
    const f = path.resolve(raiz, "." + decodeURIComponent(q.url.split("?")[0]));
    if (!f.startsWith(raiz) || !fs.existsSync(f)) { r.writeHead(404); return r.end(); }
    const tam = fs.statSync(f).size, m = /bytes=(\d+)-(\d*)/.exec(q.headers.range || ""), a = m ? +m[1] : 0, b = m && m[2] ? +m[2] : tam - 1;
    r.writeHead(m ? 206 : 200, Object.assign({ "content-type": TIPOS[path.extname(f).toLowerCase()] || "application/octet-stream", "accept-ranges": "bytes", "content-length": b - a + 1 }, m ? { "content-range": `bytes ${a}-${b}/${tam}` } : {}));
    fs.createReadStream(f, { start: a, end: b }).pipe(r);
  }).listen(0, "127.0.0.1");
  await new Promise((r) => s.on("listening", r));
  const b = await pp.launch({ executablePath: nav, headless: true });
  try {
    const p = await b.newPage(), erros = []; p.on("pageerror", (e) => erros.push(e.message));
    await p.setRequestInterception(true);
    p.on("request", (q) => (/\/gsap(\.min)?\.js$/.test(q.url()) ? q.respond({ contentType: "text/javascript", body: fs.readFileSync(gsapJs) }) : q.continue()));
    await p.setViewport({ width: +w, height: +h, deviceScaleFactor: +escala });
    await p.goto(`http://127.0.0.1:${s.address().port}/index.html`);
    await p.waitForFunction("!!((window.__timelines && window.__timelines.cena) || (window.film && window.film.seek))", { timeout: 20000 }).catch(() => { throw new Error(erros[0] || "a cena não abriu"); });
    await p.evaluate(async () => { if (window.film) { await document.fonts.load("100px Titulo").catch(() => 0); await (window.film.ready || 0); } await document.fonts.ready; return 1; });
    let i = 0;
    for (const t of tempos.split(",")) {
      await p.evaluate(async (t) => {
        if (window.film && !(window.__timelines && window.__timelines.cena)) { window.film.seek(t); return 1; } // estilo de filme
        const l = window.__timelines.cena, v = document.getElementById("v"); l.seek(0); l.seek(t);
        if (v) await new Promise((r) => { const fim = setTimeout(r, 3000); v.onseeked = () => { clearTimeout(fim); requestAnimationFrame(() => requestAnimationFrame(r)); }; v.currentTime = t + 0.001; });
        return 1;
      }, +t);
      await p.screenshot({ path: path.join(saida, `q${String(i++).padStart(3, "0")}.png`) });
    }
  } finally { await b.close(); s.close(); }
})().catch((e) => { console.error(e.message); process.exit(1); });

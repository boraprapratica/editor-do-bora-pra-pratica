// Gera a imagem da cena com vários navegadores ao mesmo tempo, em pedaços. Pedaço pronto não é feito de novo.
// uso: node gerar.cjs config.json   { pptr, nav, gsap, comp, saida, w, h, fps:[n,d], quadros, pedaco, abas, eu }
const http = require("http"), fs = require("fs"), path = require("path"), { spawn } = require("child_process");
const K = JSON.parse(fs.readFileSync(process.argv[2], "utf8")), pp = require(K.pptr), gsap = fs.readFileSync(K.gsap), raiz = path.resolve(K.comp) + path.sep;
const TIPOS = { ".html": "text/html", ".js": "text/javascript", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".ttf": "font/ttf" };
const prazo = (p, ms, o) => { let t; return Promise.race([p, new Promise((_, r) => { t = setTimeout(() => r(new Error("o navegador parou de responder (" + o + ")")), ms); })]).finally(() => clearTimeout(t)); };
const arq = (n) => path.join(K.saida, `p${String(n).padStart(4, "0")}.mkv`);
let feitos = 0, ultimoAviso = -1;
function avisa(n) { feitos += n; const p = Math.floor((feitos / K.quadros) * 10) * 10; if (p !== ultimoAviso) { ultimoAviso = p; process.stderr.write(`${p}% da imagem\n`); } }

async function abre(porta) {
  const b = await pp.launch({ executablePath: K.nav, headless: true, args: ["--force-color-profile=srgb"] });
  try {
    const p = await b.newPage(), erros = []; p.on("pageerror", (e) => erros.push(e.message));
    await p.setRequestInterception(true);
    p.on("request", (q) => (/\/gsap(\.min)?\.js$/.test(q.url()) ? q.respond({ contentType: "text/javascript", body: gsap }) : /\.mp4$/.test(q.url()) ? q.abort() : q.continue()));
    await p.setViewport({ width: K.w, height: K.h });
    await p.goto(`http://127.0.0.1:${porta}/index.html`);
    if (K.filme) { // estilo de filme (estilos-filme/): o filme se desenha sozinho em window.film.seek(t)
      await p.waitForFunction("!!(window.film && window.film.seek)", { timeout: 30000 }).catch(() => { throw new Error(erros[0] || "o filme não abriu (falta o window.film)"); });
      await prazo(p.evaluate(async () => { await document.fonts.load("100px Titulo").catch(() => 0); await (window.film.ready || 0); await document.fonts.ready; }), 60000, "preparar o filme");
      return { b, c: await p.createCDPSession() };
    }
    await p.waitForFunction("!!(window.__timelines && window.__timelines.cena)", { timeout: 30000 }).catch(() => { throw new Error(erros[0] || "a cena não abriu"); });
    await p.evaluate(async (eu) => {
      await document.fonts.ready; await Promise.all([...document.images].map((i) => i.decode().catch(() => 0)));
      if (!eu) return;
      // a pessoa entra quadro a quadro, em imagem: o vídeo do navegador não para no quadro exato
      const v = document.getElementById("v"), i = new Image(); i.id = "quadro";
      i.style.cssText = "position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:" + (v.style.objectPosition || "50% 50%"); v.after(i); v.remove();
      const r = document.getElementById("recorte"); if (r) { const q = new Image(); q.id = "quadroR"; q.style.cssText = "position:absolute;inset:0;width:100%;height:100%;object-fit:cover"; r.appendChild(q); }
    }, !!K.eu);
    return { b, c: await p.createCDPSession() };
  } catch (e) { await b.close().catch(() => 0); throw e; }
}

async function pedaco(aba, n) {
  const a = n * K.pedaco, z = Math.min(K.quadros, a + K.pedaco), parcial = arq(n) + ".parcial.mkv";
  const ff = spawn("ffmpeg", ["-v", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", K.fps.join("/"), "-i", "-", "-vf", "scale=in_range=pc:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709,format=yuv420p",
    "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-bf", "0", "-threads", "2", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", parcial], { stdio: ["pipe", "ignore", "pipe"] });
  let erro = ""; ff.stderr.on("data", (d) => (erro += d)); ff.stdin.on("error", () => 0); const fim = new Promise((r) => ff.on("close", r));
  try {
    for (let i = a; i < z; i++) {
      const t = (i * K.fps[1]) / K.fps[0], img = (K.eu ? `const i=document.getElementById("quadro");i.src="assets/eu/${String(i + 1).padStart(6, "0")}.jpg";await i.decode();` : "") +
        (K.recorte ? `const q=document.getElementById("quadroR");q.src="assets/recorte/${String(Math.min(i + 1, K.ultimoRecorte || 1e9)).padStart(6, "0")}.png";await q.decode().catch(()=>0);` : "");
      const r = await prazo((async () => {
        const e = await aba.c.send("Runtime.evaluate", { expression: K.filme ? `(async()=>{window.film.seek(${t});return 0})()` : `(async()=>{window.__timelines.cena.seek(${t});${img}return 0})()`, awaitPromise: true });
        if (e.exceptionDetails) throw new Error("o desenho deu erro no quadro " + i);
        return aba.c.send("Page.captureScreenshot", { format: "jpeg", quality: 96, optimizeForSpeed: true });
      })(), 30000, "quadro " + i);
      if (!ff.stdin.write(Buffer.from(r.data, "base64"))) await Promise.race([new Promise((r) => ff.stdin.once("drain", r)), fim]);
      if (ff.exitCode !== null) throw new Error("ffmpeg: " + erro.slice(-300));
    }
  } catch (e) { ff.kill(); await fim; throw e; }
  ff.stdin.end(); if (await fim) throw new Error("ffmpeg: " + erro.slice(-300));
  fs.renameSync(parcial, arq(n)); avisa(z - a);
}

(async () => {
  const s = http.createServer((q, r) => {
    const f = path.resolve(raiz, "." + decodeURIComponent(q.url.split("?")[0]));
    if (!f.startsWith(raiz) || !fs.existsSync(f)) { r.writeHead(404); return r.end(); }
    r.writeHead(200, { "content-type": TIPOS[path.extname(f).toLowerCase()] || "application/octet-stream" }); fs.createReadStream(f).pipe(r);
  }).listen(0, "127.0.0.1");
  await new Promise((r) => s.on("listening", r));
  const fila = []; for (let n = 0; n * K.pedaco < K.quadros; n++) if (fs.existsSync(arq(n))) avisa(Math.min(K.pedaco, K.quadros - n * K.pedaco)); else fila.push(n);
  const falhas = {};
  let morreu = null;
  await Promise.all([...Array(Math.min(K.abas, fila.length))].map(async () => {
    let aba = null;
    while (fila.length && !morreu) {
      const n = fila.shift();
      try { aba = aba || (await abre(s.address().port)); await pedaco(aba, n); }
      catch (e) {
        if (aba) await Promise.race([aba.b.close().catch(() => 0), new Promise((r) => setTimeout(r, 5000))]); if (aba && aba.b.process()) aba.b.process().kill(); aba = null;
        falhas[n] = (falhas[n] || 0) + 1; if (falhas[n] >= 3) morreu = e; else fila.unshift(n);
      }
    }
    if (aba) await aba.b.close().catch(() => 0);
  }));
  s.close(); if (morreu) throw morreu; process.exit(0);
})().catch((e) => { process.stderr.write("ERRO: " + e.message + "\n"); process.exit(1); });

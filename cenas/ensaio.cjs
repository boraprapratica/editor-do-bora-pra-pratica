// Ensaio da cena sem navegador: pega palavra que não existe, peça errada e tempo torto, e anota os sons.
// uso: node ensaio.cjs cena.json bora.js cena.js
const fs = require("fs"), vm = require("vm");
const C = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const numero = (k) => (k === Symbol.toPrimitive ? () => 0 : undefined);
const P = new Proxy(function () {}, { get: (t, k) => numero(k) || P, set: () => true, apply: () => P, construct: () => P });
const peca = () => new Proxy({}, { get: (t, k) => (k === Symbol.toPrimitive ? () => "[peça]" : k in t ? t[k] : P), set: (t, k, v) => { t[k] = v; return true; } });
const document = { getElementById: () => P, createElement: peca, importNode: () => P };
C.imagens = C.imagens || {};
let ultimo = 0, usaEu = false;
const mexe = [];
const anota = (nome) => (...a) => {
  const t = a[a.length - 1], v = nome === "fromTo" ? a[2] : a[1];
  if (typeof t !== "number" || !isFinite(t) || t < 0) throw new Error(`um movimento ficou sem tempo certo (${String(t)})`);
  if (a[0] === undefined || a[0] === null) throw new Error("um movimento foi pedido pra uma peça que não existe");
  for (const k of ["x", "y", "scale", "duration", "width", "height"]) if (v && typeof v[k] === "number" && !isFinite(v[k])) throw new Error(`um movimento ficou com "${k}" errado aos ${t.toFixed(2)} s`);
  const voltas = v && v.repeat > 0 ? v.repeat + 1 : 1;
  if (!(v && v.repeat > 1)) mexe.push([t, t + (nome === "set" ? 0.1 : (v && v.duration) || 0.1)]); // balanço que repete não conta como novidade
  ultimo = Math.max(ultimo, t + (nome === "set" ? 0 : ((v && v.duration) || 0) * voltas));
  return P;
};
const tl = { to: anota("to"), fromTo: anota("fromTo"), set: anota("set"), from: anota("from") };
C.Leitor = function () { this.parseFromString = () => P; };
const ctx = vm.createContext({ console, Math, document, gsap: P });
try {
  vm.runInContext(fs.readFileSync(process.argv[3], "utf8"), ctx, { filename: "bora.js" });
  if (process.argv[5]) vm.runInContext(fs.readFileSync(process.argv[5], "utf8"), ctx, { filename: "comum.js" });
  vm.runInContext(fs.readFileSync(process.argv[4], "utf8"), ctx, { filename: "cena.js" });
  const B = ctx.criarBora(C, P, tl, document), encolhe = B.encolhe;
  ultimo = 0; mexe.length = 0;
  B.encolhe = (...a) => { usaEu = true; return encolhe(...a); };
  ctx.desenhar(B, C.w, C.h);
  // trechos parados: nada se mexe por mais de 2 s (na cena com a pessoa, só conta enquanto ela está no quadro)
  const parados = [], short = !!C.short, fimCena = usaEu ? B.voltou || C.dur : C.dur;
  let ate = null;
  for (const [a, b] of mexe.sort((x, y) => x[0] - y[0]).concat([[fimCena, fimCena]])) {
    if (ate === null) { ate = usaEu ? b : 0; if (usaEu) continue; }
    if (!short && a <= fimCena && a - ate > 2) parados.push([+ate.toFixed(2), +a.toFixed(2)]);
    ate = Math.max(ate, b);
  }
  console.log(JSON.stringify({ ok: true, parados, impactos: (B.impactos || []).length, titulo: !!B.temTitulo, sobre: !!B.sobre, recorte: !!B.usaRecorte, sons: B.sons, voltou: B.voltou || null, ultimo, usa_eu: usaEu }));
} catch (e) {
  const m = String(e.stack || "").match(/cena\.js:(\d+)/);
  console.log(JSON.stringify({ ok: false, erro: String(e.message || e), linha: m ? Number(m[1]) : null }));
}

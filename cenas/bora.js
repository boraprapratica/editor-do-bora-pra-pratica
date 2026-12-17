// Peças e movimentos das cenas do Bora. Todas as posições são do CENTRO da peça, em pixels da tela (W x H).
// Os tempos são em segundos desde o começo da cena. Código da skill (MIT).
function criarBora(C, gsap, tl, doc) {
  var B = { W: C.w, H: C.h, dur: C.dur, sons: [] }, W = C.w, H = C.h, seq = 0, V = "var(--destaque)", S = "var(--segunda)";
  var root = doc.getElementById("root");
  function limpa(p) { return String(p).toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]/g, ""); }

  function comAcento(p) { return String(p).toLowerCase().normalize("NFC").replace(/[^a-z0-9\u00e0-\u00ff]/g, ""); }

  // ---------- curvas de movimento com nome (Bézier x1, y1, x2, y2, do jeito do CSS) ----------
  // Regra: o que ENTRA desacelera (chegada), o que SAI acelera (partida), o que ATRAVESSA a tela vai reto (B.curvas.reto).
  // Uso: { ease: B.curva("chegada") } em qualquer movimento. As peças prontas já usam estas por padrão.
  function bezier(x1, y1, x2, y2) {
    return function (p) {
      if (p <= 0) return 0; if (p >= 1) return 1; var s = p, k, x, dx;
      for (k = 0; k < 8; k++) { x = 3 * (1 - s) * (1 - s) * s * x1 + 3 * (1 - s) * s * s * x2 + s * s * s - p; dx = 3 * (1 - s) * (1 - s) * x1 + 6 * (1 - s) * s * (x2 - x1) + 3 * s * s * (1 - x2); s = Math.min(1, Math.max(0, s - x / Math.max(dx, 1e-4))); }
      return 3 * (1 - s) * (1 - s) * s * y1 + 3 * (1 - s) * s * s * y2 + s * s * s;
    };
  }
  var CURVAS = B.CURVAS = {
    chegada: [0, 0.7, 0.3, 1],          // entra rápido e freia até parar (a padrão das entradas)
    chegadaForte: [0, 0.83, 0.16, 1],   // freia mais: batida curta, número que para
    freada: [0, 0.974, 0.012, 1],       // quase pula pro fim
    partida: [0.703, 0, 1, 0.287],      // sai devagar e acelera (a padrão das saídas)
    partidaForte: [0.827, 0, 1, 0.177],
    arrancada: [1, 0, 1, 0.009],
    suave: [0.704, 0, 0.299, 1],        // "S suave" (70-70): vai de um lugar pro outro dentro da tela
    suave5050: [0.497, 0.007, 0.497, 1],// S simétrico e calmo: revelar devagar, encher barra
    voo: [0.725, 0, 0.209, 1],          // 70-80: arco, coisa voando
    estalo: [1, 0, 0, 1],               // 100-100: parado nas pontas e corre no meio (troca de cena, encolher a pessoa)
    camera: [0.7, 0, 0.14, 1],          // câmera que aproxima: arranca forte e chega macio
    mao: [0.55, 0, 0.16, 1],            // cursor do mouse: jeito de mão
    reto: [0, 0, 1, 1]                  // atravessar a tela: velocidade constante
  };
  B.curvas = {}; Object.keys(CURVAS).forEach(function (k) { B.curvas[k] = bezier.apply(null, CURVAS[k]); });
  B.curva = function (nome) { var c = B.curvas[nome]; if (!c) throw new Error("não existe a curva '" + nome + "'. As que existem: " + Object.keys(B.curvas).join(", ")); return c; };
  var CHEGA = B.curvas.chegada, CHEGA_FORTE = B.curvas.chegadaForte, PARTE = B.curvas.partida, PARTE_FORTE = B.curvas.partidaForte,
    SUAVE = B.curvas.suave, SUAVE5050 = B.curvas.suave5050, ESTALO = B.curvas.estalo, MAO = B.curvas.mao;

  // ---------- tempo e som ----------
  // começo da palavra falada; vez = 1 pra primeira vez que ela aparece, 2 pra segunda...
  B.em = function (palavra, vez) {
    var n = vez || 1, alvo = limpa(palavra), i, com = comAcento(palavra), igual = C.palavras.some(function (w) { return comAcento(w.p) === com; }); // "e" não pega o "é"
    for (i = 0; i < C.palavras.length; i++) if ((igual ? comAcento(C.palavras[i].p) === com : limpa(C.palavras[i].p) === alvo) && --n === 0) return Math.max(0, C.palavras[i].t);
    throw new Error("a palavra '" + palavra + "'" + (vez > 1 ? " (vez " + vez + ")" : "") + " não existe na fala desta cena");
  };
  B.som = function (tipo, t, vol, o) { var s = { tipo: tipo, t: t, vol: vol == null ? 1 : vol }; if (o && o.saida) s.saida = true; B.sons.push(s); };

  // ---------- base ----------
  B.grupo = function () { var e = doc.createElement("div"); e.className = "g"; doc.getElementById("palco").appendChild(e); return e; };
  var palco = B.palco = doc.getElementById("palco");
  B.fixo = doc.getElementById("fixo"); // não sai do lugar quando uma parte troca pela outra (título do vídeo, logo)
  B.caixa = function (x, y, w, h, o) {
    o = o || {}; var e = doc.createElement("div"); e.className = "o " + (o.classe || ""); e.style.left = x - w / 2 + "px"; e.style.top = y - h / 2 + "px"; e.style.width = w + "px"; e.style.height = h + "px";
    if (o.estilo) e.style.cssText += ";" + o.estilo;
    if (o.texto != null) { e.className += " centro"; var s = doc.createElement("span"); s.textContent = o.texto; e.appendChild(s); e.style.fontSize = (o.tam || 40) + "px"; }
    (o.em || palco).appendChild(e); e.cx = x; e.cy = y; e.cw = w; e.ch = h; return e;
  };
  B.svg = function (x, y, w, h, vb, desenho, o) {
    var e = B.caixa(x, y, w, h, o), d = new C.Leitor().parseFromString('<svg xmlns="http://www.w3.org/2000/svg" viewBox="' + vb + '" fill="none">' + desenho + "</svg>", "image/svg+xml").documentElement;
    e.appendChild(doc.importNode(d, true)); return e;
  };
  function junta(o, p) { var r = {}, k; for (k in p) r[k] = p[k]; for (k in o || {}) r[k] = o[k]; return r; }
  function deg(id, a, b) { return '<defs><linearGradient id="' + id + '" x1="0" y1="0" x2="1" y2="1"><stop offset="0" style="stop-color:' + a + '"/><stop offset="1" style="stop-color:' + b + '"/></linearGradient></defs>'; }
  function cor(n) { return { destaque: [V, "var(--destaque2)"], segunda: [S, "var(--segunda2)"], cinza: ["var(--cinza)", "var(--cinza2)"], claro: ["var(--claro)", "var(--claro2)"], escuro: ["var(--escuro)", "var(--escuro2)"] }[n || "destaque"] || [n, n]; }
  function fundoCor(n) { var c = cor(n); return "linear-gradient(140deg," + c[0] + "," + c[1] + ")"; }
  function sobre(n) { return n === "claro" ? "var(--sobre-claro)" : n === "segunda" ? "var(--sobre-segunda)" : !n || n === "destaque" ? "var(--sobre-destaque)" : "#fff"; }

  // ---------- peças ----------
  B.cartao = function (x, y, w, h, o) { // cartão de vidro; o.titulo em cima
    o = o || {}; var e = B.caixa(x, y, w, h, junta(o, { classe: "vidro" }));
    var tt = o.titulo ? o.tamTitulo || Math.min(72, Math.max(36, w * 0.08), ((w - 40) * 1.45) / o.titulo.length) : 0; if (tt) B.caixa(w / 2, o.yTitulo || 22 + tt * 0.85, w - 30, tt * 1.6, { em: e, texto: o.titulo, tam: tt }); return e;
  };
  B.selo = function (texto, x, y, o) { // plaquinha colorida
    o = o || {}; var tam = o.tam || 44, w = o.w || texto.length * tam * 0.68 + tam * 1.1;
    return B.caixa(x, y, w, tam * 1.75, junta(o, { texto: texto, tam: tam, estilo: "border-radius:calc(" + tam * 0.42 + "px*var(--curva));background:" + fundoCor(o.cor || "claro") + ";color:" + sobre(o.cor || "claro") + ";white-space:nowrap;border:var(--traco);box-shadow:var(--sombra)" }));
  };
  B.texto = function (texto, x, y, tam, o) { return B.caixa(x, y, (o && o.w) || W * 0.9, tam * 1.3, junta(o, { texto: texto, tam: tam, estilo: "letter-spacing:var(--aperto);text-shadow:var(--sombra-texto);color:" + ((o && o.cor === "destaque" && V) || (o && o.cor === "segunda" && S) || "var(--texto)") })); };
  B.video = function (x, y, w, o) { // um vídeo (retângulo com play); o.pe = em pé, como um Short
    o = o || {}; var h = w * (o.pe ? 1.6 : 0.58), ic = o.pe ? w * 0.42 : w * 0.24, e = B.caixa(x, y, w, h, junta(o, { estilo: "border-radius:calc(" + w * 0.06 + "px*var(--curva));background:" + fundoCor(o.cor) + ";border:" + Math.max(3, w * 0.008) + "px solid var(--borda);box-shadow:var(--sombra)" }));
    B.svg(w / 2 - 4, h / 2 - 4, ic, ic, "0 0 100 100", '<circle cx="50" cy="50" r="46" fill="rgba(0,0,0,.35)"/><path d="M40 28l34 22-34 22z" fill="#fff"/>', { em: e }); return e;
  };
  B.moeda = function (x, y, w, o) { w = w || 66; return B.caixa(x, y, w, w, junta(o, { texto: (o && o.texto) || "$", tam: w * 0.5, estilo: "border-radius:50%;background:" + fundoCor((o && o.cor) || "segunda") + ";color:" + sobre((o && o.cor) || "segunda") + ";border:3px solid var(--borda);box-shadow:var(--sombra-leve)" })); };
  B.imagem = function (arquivo, x, y, w, o) { // PNG ou JPG da pasta "imagens" da cena
    var m = C.imagens[arquivo]; if (!m) throw new Error("não achei a imagem '" + arquivo + "' na pasta imagens da cena. Tem: " + (Object.keys(C.imagens).join(", ") || "nenhuma"));
    var e = B.caixa(x, y, w, (w * m[1]) / m[0], o), i = doc.createElement("img"); i.src = "assets/imagens/" + encodeURIComponent(arquivo); i.style.cssText = "display:block;width:100%;height:100%"; e.appendChild(i); return e;
  };
  B.cadeado = function (x, y, w, o) { return B.svg(x, y, w, w * 1.14, "0 0 110 125", '<path d="M27 62V38a28 28 0 0 1 56 0v24" stroke="#fff" stroke-width="13"/><rect x="8" y="55" width="94" height="66" rx="17" style="fill:' + V + '" stroke="#fff" stroke-width="4"/><circle cx="55" cy="82" r="9" fill="#fff"/><rect x="51" y="84" width="8" height="20" rx="4" fill="#fff"/>', o); };
  B.personagem = function (x, y, w, o) { // canal/pessoa em forma de televisãozinha; o.velho = bigode e cara brava
    o = o || {}; var id = "p" + seq++, c = cor(o.cor), e = B.svg(x, y, w, w * 1.15, "0 0 200 230", deg(id, c[0], c[1]) +
      '<path d="M72 34L52 8M128 34l20-26" stroke="#fff" stroke-width="8" stroke-linecap="round"/><circle cx="52" cy="8" r="8" fill="#fff"/><circle cx="148" cy="8" r="8" fill="#fff"/><path d="M70 165v40M130 165v40" style="stroke:' + c[1] + '" stroke-width="18" stroke-linecap="round"/><path d="M56 212h24M120 212h24" stroke="#fff" stroke-width="16" stroke-linecap="round"/><rect x="14" y="30" width="172" height="142" rx="38" fill="url(#' + id + ')" stroke="rgba(255,255,255,.75)" stroke-width="5"/>' +
      (o.velho ? '<path d="M50 76l34 10M150 76l-34 10" stroke="#fff" stroke-width="9" stroke-linecap="round"/><circle cx="70" cy="100" r="11" fill="#fff"/><circle cx="130" cy="100" r="11" fill="#fff"/><circle cx="70" cy="102" r="6" fill="#111"/><circle cx="130" cy="102" r="6" fill="#111"/><path d="M100 124c-14-12-36-4-40 10 14 4 30 4 40-4 10 8 26 8 40 4-4-14-26-22-40-10z" fill="#fff"/>'
        : '<circle cx="68" cy="92" r="21" fill="#fff"/><circle cx="132" cy="92" r="21" fill="#fff"/><circle cx="68" cy="92" r="11" fill="#111"/><circle cx="132" cy="92" r="11" fill="#111"/><path class="feliz" d="M78 130q22 22 44 0" stroke="#fff" stroke-width="8" stroke-linecap="round"/><path class="triste" d="M80 142q20-18 40 0" stroke="#fff" stroke-width="8" stroke-linecap="round" opacity="0"/>'), o);
    return e;
  };
  B.humor = function (e, qual, t) { var tr = qual === "triste"; tl.set(e.querySelector(".feliz"), { opacity: tr ? 0 : 1 }, t); tl.set(e.querySelector(".triste"), { opacity: tr ? 1 : 0 }, t); };
  B.seguranca = function (x, y, w, o) { return B.svg(x, y, w, w * 0.9, "0 0 340 306", '<path d="M60 256c0-40 50-60 110-60s110 20 110 60v50H60z" fill="#0E0E10" stroke="rgba(255,255,255,.45)" stroke-width="4"/><path d="M146 196l24 44 24-44z" fill="#fff"/><path d="M163 204h14l4 34-11 14-11-14z" style="fill:' + V + '"/><rect x="40" y="16" width="260" height="182" rx="52" fill="#E6E6EA" stroke="#fff" stroke-width="6"/><path d="M66 74h208v14c0 28-16 44-46 44s-44-14-50-34h-16c-6 20-20 34-50 34s-46-16-46-44z" fill="#0A0A0A"/><path d="M88 88l22 26M204 88l22 26" stroke="rgba(255,255,255,.35)" stroke-width="8" stroke-linecap="round"/><path d="M136 166q34-14 68 0" stroke="#111" stroke-width="9" stroke-linecap="round"/>', o); };
  B.pessoa = function (x, y, w, o) { var c = cor((o && o.cor) || "claro")[0]; return B.svg(x, y, w, w * 1.25, "0 0 120 150", '<circle cx="60" cy="46" r="32" style="fill:' + c + '"/><path d="M6 150c0-40 22-60 54-60s54 20 54 60z" style="fill:' + c + '"/>', o); };
  B.barreira = function (x, y, w, o) { return B.caixa(x, y, w, 70, junta(o, { estilo: "border-radius:calc(35px*var(--curva));border:3px solid var(--linha);background:repeating-linear-gradient(120deg," + V + " 0 50px,#fff 50px 100px);box-shadow:var(--sombra)" })); };
  B.barra = function (x, y, w, titulo, o) { // barra que enche: B.enche(barra, 0 a 1, t, dur)
    var e = B.caixa(x, y, w, 150, junta(o, { classe: "vidro" })); B.caixa(w / 2, 44, w - 40, 60, { em: e, texto: titulo, tam: 40 });
    var tr = B.caixa(w / 2, 106, w - 100, 38, { em: e, estilo: "border-radius:19px;background:rgba(0,0,0,.5);overflow:hidden" });
    e.cheio = B.caixa((w - 100) / 2, 19, w - 100, 38, { em: tr, estilo: "border-radius:19px;background:" + fundoCor("destaque") + ";transform-origin:0 50%" }); gsap.set(e.cheio, { scaleX: 0 }); return e;
  };
  B.enche = function (barra, ate, t, d) { tl.to(barra.cheio, { scaleX: ate, duration: d || 0.5, ease: CHEGA }, t); };
  B.calendario = function (x, y, w, o) { // calendário de 31 dias: B.acende(cal, dia, t, cor)
    o = o || {}; var k = w / 680, h = 750 * k, e = B.caixa(x, y, w, h, junta(o, { classe: "vidro" })), n; e.dias = {};
    B.caixa(w / 2 - 2, 60 * k - 2, w, 120 * k, { em: e, texto: o.titulo || "", tam: 48 * k, estilo: "border-radius:30px 30px 0 0;background:" + fundoCor("destaque") + ";color:var(--sobre-destaque)" });
    [160, 500].forEach(function (a) { B.caixa(a * k, 0, 18 * k, 62 * k, { em: e, estilo: "border-radius:12px;background:#eee;box-shadow:0 6px 12px rgba(0,0,0,.5)" }); });
    for (n = 1; n <= 31; n++) (function (n) {
      var d = B.caixa((67 + ((n - 1) % 7) * 88) * k, (197 + Math.floor((n - 1) / 7) * 110) * k, 78 * k, 78 * k, { em: e, texto: String(n), tam: 33 * k, estilo: "border-radius:" + 20 * k + "px;background:var(--dia);color:var(--apagado)" });
      d.luz = B.caixa(39 * k, 39 * k, 78 * k, 78 * k, { em: d, texto: String(n), tam: 33 * k, estilo: "border-radius:" + 20 * k + "px;opacity:0" }); d.px = x - w / 2 + d.cx; d.py = y - h / 2 + d.cy; e.dias[n] = d;
    })(n); return e;
  };
  B.diasEntram = function (cal, t) { for (var n = 1; n <= 31; n++) tl.fromTo(cal.dias[n], { scale: 0 }, { scale: 1, duration: 0.3, ease: "back.out(2)" }, t + n * 0.014); };
  B.acende = function (cal, dia, t, c) { var d = cal.dias[dia]; d.luz.style.background = fundoCor(c); d.luz.style.color = sobre(c); tl.set(d.luz, { opacity: 1 }, t); tl.fromTo(d, { scale: 1.45, rotation: -8 }, { scale: 1, rotation: 0, duration: 0.4, ease: "back.out(3)", immediateRender: false }, t); B.som("pop", t, 0.8); };
  B.diaDe = function (cal, dia) { return { x: cal.dias[dia].px, y: cal.dias[dia].py }; };
  B.contador = function (x, y, tam, de, ate, t0, t1, o) { // número que corre e para exato em t1; o.antes / o.depois = texto junto
    o = o || {}; var e = B.grupo(), n = Math.max(1, Math.min(40, Math.abs(ate - de))), i; if (o.em) o.em.appendChild(e);
    for (i = 0; i <= n; i++) { var v = Math.round(de + ((ate - de) * i) / n), a = t0 + ((t1 - t0) * i) / n, s = B.texto((o.antes || "") + v.toLocaleString("pt-BR") + (o.depois || ""), x, y, tam, { em: e, cor: o.cor, w: o.w }); gsap.set(s, { opacity: i || !o.desdeInicio ? 0 : 1 }); tl.set(s, { opacity: 1 }, a); if (i < n) tl.set(s, { opacity: 0 }, t0 + ((t1 - t0) * (i + 1)) / n); else e.fim = s; if (i && i < n) B.som("tique", a, 0.6); }
    e.cx = x; e.cy = y; tl.fromTo(e.fim, { scale: 1.5 }, { scale: 1, duration: 0.16, ease: CHEGA_FORTE, immediateRender: false }, t1); return e;
  };
  B.fio = function (x1, y1, x2, y2, t, o) { // linha curva que se desenha
    o = o || {}; var m = (x1 + x2) / 2, d = Math.abs(x2 - x1) > Math.abs(y2 - y1) ? "C" + m + " " + y1 + " " + m + " " + y2 : "C" + x1 + " " + (y1 + y2) / 2 + " " + x2 + " " + (y1 + y2) / 2;
    var e = B.svg(W / 2, H / 2, W, H, "0 0 " + W + " " + H, '<path pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" stroke-width="' + (o.grossura || 8) + '" stroke-linecap="round" style="stroke:' + cor(o.cor)[0] + '" d="M' + x1 + " " + y1 + " " + d + " " + x2 + " " + y2 + '"/>', o);
    tl.to(e.querySelector("path"), { attr: { "stroke-dashoffset": 0 }, duration: o.dur || 0.4, ease: CHEGA }, t); return e;
  };
  B.grafico = function (x, y, w, h, pontos, t, d, o) { // linha de gráfico SEM números; pontos de 0 a 1
    o = o || {}; var e = B.caixa(x, y, w, h, junta(o, { classe: "vidro" })), p = pontos.map(function (v, i) { return (40 + ((w - 80) * i) / (pontos.length - 1)).toFixed(1) + " " + (h - 40 - (h - 80) * v).toFixed(1); });
    var g = B.svg(w / 2, h / 2, w, h, "0 0 " + w + " " + h, '<path d="M40 ' + (h - 40) + "H" + (w - 40) + '" style="stroke:var(--linha)" stroke-width="4"/><path class="l" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" d="M' + p.join("L") + '" style="stroke:' + cor(o.cor)[0] + '" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/>', { em: e });
    gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t); // o painel só aparece na hora da linha
    tl.to(g.querySelector(".l"), { attr: { "stroke-dashoffset": 0 }, duration: d || 1, ease: SUAVE5050 }, t); return e;
  };
  var I = { // ícones 100x100; A = cor principal, Z = branco
    megafone: '<path d="M14 40h20l40-22v58L34 60H14z" A/><path d="M26 62l8 24h14l-8-24z" A/><path d="M82 34c8 8 8 20 0 28" T/>', pessoas: '<circle cx="34" cy="36" r="15" A/><path d="M8 84c0-18 11-28 26-28s26 10 26 28z" A/><circle cx="72" cy="42" r="12" Z/><path d="M64 84c0-10-2-17-6-22 4-3 9-4 14-4 13 0 22 9 22 26z" Z/>',
    lampada: '<path d="M50 8a30 30 0 0 0-17 55c4 3 5 7 5 11h24c0-4 1-8 5-11A30 30 0 0 0 50 8z" A/><rect x="38" y="78" width="24" height="6" rx="3" Z/><rect x="42" y="87" width="16" height="6" rx="3" Z/>', foguete: '<path d="M50 6c16 12 20 32 16 54H34c-4-22 0-42 16-54z" Z/><circle cx="50" cy="36" r="8" A/><path d="M34 46L18 66l16-4zM66 46l16 20-16-4zM40 64h20L50 94z" A/>',
    alvo: '<circle cx="50" cy="50" r="42" A/><circle cx="50" cy="50" r="29" Z/><circle cx="50" cy="50" r="16" A/>', relogio: '<circle cx="50" cy="50" r="42" Z/><path d="M50 24v28l18 12" style="stroke:COR" stroke-width="9" stroke-linecap="round"/>',
    check: '<circle cx="50" cy="50" r="44" A/><path d="M29 52l14 14 29-31" T/>', xis: '<circle cx="50" cy="50" r="44" A/><path d="M34 34l32 32M66 34L34 66" T/>', coracao: '<path d="M50 88C18 64 8 46 14 30c6-16 28-16 36 2 8-18 30-18 36-2 6 16-4 34-36 58z" A/>',
    documento: '<path d="M22 6h40l18 18v70H22z" Z/><path d="M34 40h34M34 54h34M34 68h22" style="stroke:COR" stroke-width="7" stroke-linecap="round"/>', celular: '<rect x="26" y="4" width="48" height="92" rx="11" Z/><rect x="32" y="14" width="36" height="66" rx="4" A/>', lupa: '<circle cx="42" cy="42" r="28" T/><path d="M63 63l26 26" style="stroke:COR" stroke-width="14" stroke-linecap="round"/>',
    estrela: '<path d="M50 6l13 29 31 3-24 21 7 31-27-16-27 16 7-31L6 38l31-3z" A/>', play: '<circle cx="50" cy="50" r="44" A/><path d="M40 28l34 22-34 22z" Z/>', sacola: '<path d="M18 32h64l6 60H12z" A/><path d="M34 42V28a16 16 0 0 1 32 0v14" T/>', casa: '<path d="M50 10L8 48h12v42h60V48h12z" A/><rect x="41" y="60" width="18" height="30" Z/>',
    livro: '<path d="M50 24C38 14 22 12 8 16v62c14-4 30-2 42 8 12-10 28-12 42-8V16c-14-4-30-2-42 8z" A/><path d="M50 24v62" T/>', camera: '<rect x="8" y="26" width="58" height="50" rx="12" A/><path d="M70 44l22-14v42L70 58z" Z/>', computador: '<rect x="10" y="14" width="80" height="54" rx="8" Z/><rect x="17" y="21" width="66" height="40" rx="3" A/><rect x="2" y="74" width="96" height="10" rx="5" Z/>',
    seta: '<path d="M10 40h44V18l38 32-38 32V60H10z" A/>', alerta: '<path d="M50 8l46 82H4z" A/><path d="M50 36v26" T/><circle cx="50" cy="77" r="5" Z/>', trofeu: '<path d="M26 10h48v26c0 18-10 30-24 30S26 54 26 36z" A/><path d="M26 18H10c0 18 6 26 18 28M74 18h16c0 18-6 26-18 28" T/><rect x="44" y="64" width="12" height="16" Z/><rect x="28" y="80" width="44" height="12" rx="4" Z/>', microfone: '<rect x="34" y="6" width="32" height="52" rx="16" A/><path d="M20 44c0 20 12 30 30 30s30-10 30-30M50 74v18M34 92h32" T/>', balao: '<path d="M8 12h84v56H46L26 90V68H8z" A/><path d="M26 32h48M26 48h32" T/>'
  };
  B.icones = Object.keys(I);
  B.icone = function (nome, x, y, w, o) {
    if (!I[nome]) throw new Error("não existe o ícone '" + nome + "'. Existem: " + Object.keys(I).join(", ")); var c = cor(o && o.cor)[0], miolo = o && o.cor === "claro" && I[nome].indexOf(" A/>") > 0 ? "var(--sobre-claro)" : "#fff"; // ícone claro: o desenho de dentro fica escuro
    return B.svg(x, y, w, w, "0 0 100 100", I[nome].replace(/ A\/>/g, ' style="fill:' + c + '"/>').replace(/ Z\/>/g, ' style="fill:' + miolo + '"/>').replace(/ T\/>/g, ' style="stroke:' + miolo + '" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>').replace(/COR/g, c), o);
  };

  B.grupoEm = function (x, y, o) { // grupo com centro próprio: move, voa, surge, gira e pulo funcionam no conjunto inteiro
    var g = B.grupo(); if (o && o.em) o.em.appendChild(g); g.cx = x; g.cy = y; g.style.transformOrigin = x + "px " + y + "px"; return g;
  };
  B.chao = function (y, o) { return B.caixa(W / 2, (y + H) / 2 + 30, W + 80, H - y + 60, junta(o, { estilo: "border-top:6px solid var(--linha);background:linear-gradient(180deg,var(--vidro1),var(--fundo))" })); };
  B.plateia = function (x, y, colunas, fileiras, larg, o) { // gente em fileiras, a de trás menor; devolve a lista, da frente pra trás
    var todos = [], l, c; for (l = fileiras - 1; l >= 0; l--) for (c = 0; c < colunas; c++) { var k = 1 - l * 0.12, p = B.pessoa(x + (c - (colunas - 1) / 2 + (l % 2) * 0.5) * larg * 1.12 * k, y - l * larg * 0.62, larg * k, junta(o, { cor: "cinza" })); p.fileira = l; todos.push(p); } return todos.reverse();
  };
  B.engrenagem = function (x, y, w, o) { var c = cor(o && o.cor)[0], d = "", i; for (i = 0; i < 8; i++) d += '<rect x="42" y="2" width="16" height="22" rx="4" transform="rotate(' + i * 45 + ' 50 50)" style="fill:' + c + '"/>'; return B.svg(x, y, w, w, "0 0 100 100", d + '<circle cx="50" cy="50" r="36" style="fill:' + c + '"/><circle cx="50" cy="50" r="14" fill="#141416"/>', o); };
  B.robo = function (x, y, w, o) { // a plataforma (YouTube, aplicativo) em forma de robô; o.nome no peito, g.roda(t, dur) gira as engrenagens
    o = o || {}; var g = B.grupoEm(x, y, o), k = w / 400;
    B.svg(x, y, w, w * 1.05, "0 0 400 420", '<defs><linearGradient id="rb" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#B9B9C2"/></linearGradient></defs><path d="M200 30V8" stroke="#fff" stroke-width="9"/><circle cx="200" cy="8" r="13" style="fill:var(--destaque)"/><rect x="50" y="356" width="300" height="60" rx="30" fill="#2A2A2E" stroke="#fff" stroke-opacity=".5" stroke-width="5"/><circle cx="88" cy="386" r="15" fill="#B9B9C2"/><circle cx="163" cy="386" r="15" fill="#B9B9C2"/><circle cx="237" cy="386" r="15" fill="#B9B9C2"/><circle cx="312" cy="386" r="15" fill="#B9B9C2"/><rect x="165" y="130" width="70" height="30" fill="#77777D"/><rect x="24" y="152" width="352" height="212" rx="40" fill="url(#rb)"/><rect x="62" y="22" width="276" height="118" rx="48" fill="url(#rb)"/><rect x="86" y="44" width="228" height="74" rx="35" fill="#0D0D0E"/><circle cx="150" cy="81" r="19" style="fill:var(--destaque)"/><circle cx="250" cy="81" r="19" style="fill:var(--destaque)"/><circle cx="156" cy="75" r="6" fill="#fff"/><circle cx="256" cy="75" r="6" fill="#fff"/><rect x="60" y="222" width="280" height="122" rx="26" fill="#141416"/><rect x="96" y="168" width="208" height="42" rx="14" style="fill:var(--destaque)"/><text x="200" y="199" text-anchor="middle" font-size="29" fill="#fff" font-family="Titulo" font-weight="900">' + (o.nome || "PLATAFORMA") + "</text>", { em: g });
    g.e1 = B.engrenagem(x - 58 * k, y + 73 * k, 108 * k, { em: g }); g.e2 = B.engrenagem(x + 44 * k, y + 73 * k, 92 * k, { cor: "claro", em: g });
    g.roda = function (t, d) { B.gira(g.e1, t, d, d * 0.5); B.gira(g.e2, t, d, -d * 0.5); }; return g;
  };
  function bocas(c) { return '<path class="feliz" d="M76 136q24 24 48 0" stroke="' + c + '" stroke-width="8" stroke-linecap="round"/><path class="triste" d="M80 148q20-18 40 0" stroke="' + c + '" stroke-width="8" stroke-linecap="round" opacity="0"/>'; };
  B.amigo = function (x, y, w, o) { // outros personagens: o.tipo "bone" (redondo, de boné) ou "fone" (comprido, de fone). O B.humor funciona neles
    return B.svg(x, y, w, w * 1.15, "0 0 200 230", o && o.tipo === "fone" ? '<path d="M76 180v28M124 180v28" stroke="#2A2A2E" stroke-width="18" stroke-linecap="round"/><path d="M62 214h24M114 214h24" stroke="#fff" stroke-width="16" stroke-linecap="round"/><rect x="36" y="18" width="128" height="172" rx="58" fill="#4A4A52" stroke="#fff" stroke-opacity=".8" stroke-width="5"/><circle cx="76" cy="98" r="19" fill="#fff"/><circle cx="124" cy="98" r="19" fill="#fff"/><circle cx="78" cy="98" r="10" fill="#111"/><circle cx="122" cy="98" r="10" fill="#111"/>' + bocas("#fff") + '<path d="M30 96V80a70 70 0 0 1 140 0v16" style="stroke:var(--destaque)" stroke-width="13"/><rect x="14" y="76" width="30" height="56" rx="14" style="fill:var(--destaque)"/><rect x="156" y="76" width="30" height="56" rx="14" style="fill:var(--destaque)"/>' : '<path d="M70 180v28M130 180v28" stroke="#B9B9C2" stroke-width="18" stroke-linecap="round"/><path d="M56 214h24M120 214h24" stroke="#fff" stroke-width="16" stroke-linecap="round"/><circle cx="100" cy="112" r="80" fill="#F2F2F5"/><path d="M26 142a80 80 0 0 0 148 0a96 60 0 0 1-148 0z" fill="#C9C9D1"/><circle cx="72" cy="106" r="13" fill="#111"/><circle cx="132" cy="106" r="13" fill="#111"/><circle cx="76" cy="101" r="4" fill="#fff"/><circle cx="136" cy="101" r="4" fill="#fff"/>' + bocas("#111") + '<path d="M24 82a78 72 0 0 1 152 0z" style="fill:var(--destaque)"/><path d="M96 66h92a13 13 0 0 1 0 26H96z" style="fill:var(--destaque2)"/><circle cx="100" cy="10" r="8" fill="#fff"/>', o);
  };

  // ---------- peças de lista, conversa e comparação ----------
  function linhas(txt, w, tam) { var cpl = Math.max(6, Math.floor(w / (tam * 0.56))), n = 0; String(txt).split("\n").forEach(function (l) { n += Math.max(1, Math.ceil(l.length / cpl)); }); return n; }
  B.ranking = function (x, y, w, itens, o) { // lista numerada; r.linhas[i] entra com B.entra/B.surge; o.ate: o 1º embaixo (contagem regressiva)
    o = o || {}; var alt = o.alt || 116, g = B.grupoEm(x, y, o), n = itens.length, k;
    g.linhas = itens.map(function (txt, i) {
      var num = o.ate ? n - i : i + 1, yy = y + (i - (n - 1) / 2) * (alt + 14), cor1 = num === 1 ? "destaque" : "claro";
      var l = B.caixa(x, yy, w, alt, { em: g, classe: "vidro" }); l.cx = x; l.cy = yy;
      B.caixa(alt * 0.62, alt / 2, alt * 0.84, alt * 0.84, { em: l, texto: String(num), tam: alt * 0.48, estilo: "border-radius:calc(" + alt * 0.2 + "px*var(--curva));background:" + fundoCor(cor1) + ";color:" + sobre(cor1) });
      B.caixa(alt * 1.15 + (w - alt * 1.3) / 2, alt / 2, w - alt * 1.3, alt, { em: l, texto: txt, tam: o.tam || Math.min(alt * 0.4, ((w - alt * 1.3) * 1.5) / Math.max(6, String(txt).length)), estilo: "justify-content:flex-start;text-align:left;white-space:nowrap;color:var(--texto)" });
      gsap.set(l, { opacity: 0 }); return l;
    }); return g;
  };
  B.linhaEntra = function (r, i, t) { var l = r.linhas[i]; tl.set(l, { opacity: 1 }, t); tl.fromTo(l, { x: -90, scale: 0.9 }, { x: 0, scale: 1, duration: 0.4, ease: "back.out(1.6)", immediateRender: false }, t); B.som("pop", t, 0.7); };

  B.conversa = function (x, y, w, o) { // celular com conversa; B.mensagem(c, "texto", t, { meu: true }) põe um balão; o.nome no alto
    o = o || {}; var h = o.h || w * 1.75, c = B.caixa(x, y, w, h, junta(o, { estilo: "border-radius:" + w * 0.11 + "px;background:#0B141A;border:" + w * 0.03 + "px solid #1C1C1E;box-shadow:var(--sombra-cartao);overflow:hidden" }));
    B.caixa(w / 2 - w * 0.03, w * 0.11, w, w * 0.22, { em: c, texto: o.nome || "Conversa", tam: w * 0.06, estilo: "background:#1F2C34;color:#E9EDEF;font-weight:700" });
    c.tela = B.caixa(w / 2 - w * 0.03, h / 2 + w * 0.07, w - w * 0.06, h - w * 0.28, { em: c, estilo: "overflow:hidden;background:#0B141A" });
    c.k = w / 600; c.fundo = h - w * 0.34; c.bolhas = []; return c;
  };
  B.mensagem = function (c, texto, t, o) {
    o = o || {}; var k = c.k, tam = (o.tam || 34) * k, lw = c.tela.cw * 0.78, nl = linhas(texto, lw - 48 * k, tam), bh = nl * tam * 1.3 + 34 * k, meu = !!o.meu;
    var real = Math.min(lw, String(texto).length * tam * 0.56 + 60 * k), b = B.caixa(meu ? c.tela.cw - real / 2 - 18 * k : real / 2 + 18 * k, 0, real, bh, { em: c.tela, texto: texto, tam: tam,
      estilo: "border-radius:" + 22 * k + "px;" + (meu ? "border-top-right-radius:4px;background:#005C4B" : "border-top-left-radius:4px;background:#202C33") + ";color:#E9EDEF;font-weight:600;white-space:pre-wrap;line-height:1.3;padding:0 " + 24 * k + "px;justify-content:flex-start;text-align:left" });
    var sobe = bh + 14 * k; c.bolhas.forEach(function (x) { tl.to(x, { y: "-=" + sobe, duration: 0.25, ease: CHEGA }, t); });
    gsap.set(b, { y: c.fundo - bh / 2, opacity: 0 }); tl.set(b, { opacity: 1 }, t); tl.fromTo(b, { scale: 0.6 }, { scale: 1, duration: 0.3, ease: "back.out(2)", immediateRender: false }, t);
    b.style.transformOrigin = meu ? "100% 100%" : "0% 100%"; c.bolhas.push(b); B.som("tique", t, 1); return b;
  };
  B.notificacao = function (titulo, texto, t, o) { // aviso que desce do alto da tela e some; o.icone (nome de ícone), o.dur
    o = o || {}; var w = Math.min(W * 0.9, 900), tam = o.tam || Math.min(40, w * 0.045), h = tam * 3.4, y = o.y || h / 2 + H * 0.03, n = B.caixa(W / 2, y, w, h, { em: doc.getElementById("frente"), estilo: "border-radius:calc(" + tam * 0.9 + "px*var(--curva));background:var(--claro);color:var(--sobre-claro);box-shadow:var(--sombra);border:var(--traco)" });
    B.icone(o.icone || "celular", h * 0.55, h / 2, h * 0.62, { em: n }); B.caixa(h + (w - h * 1.15) / 2, h * 0.32, w - h * 1.15, tam * 1.2, { em: n, texto: titulo, tam: tam, estilo: "justify-content:flex-start;text-align:left;white-space:nowrap;color:inherit" });
    B.caixa(h + (w - h * 1.15) / 2, h * 0.68, w - h * 1.15, tam * 1.2, { em: n, texto: texto, tam: tam * 0.8, estilo: "justify-content:flex-start;text-align:left;white-space:nowrap;font-weight:600;opacity:.8;color:inherit" });
    gsap.set(n, { opacity: 0 }); tl.set(n, { opacity: 1 }, t); tl.fromTo(n, { y: -h * 1.6 }, { y: 0, duration: 0.45, ease: "back.out(1.5)", immediateRender: false }, t); B.som("tique", t, 1);
    var d = o.dur == null ? 2.4 : o.dur; if (d) tl.to(n, { y: -h * 1.6, duration: 0.35, ease: PARTE }, t + d); return n;
  };
  B.linhaTempo = function (x, y, w, marcos, o) { // marcos ["1906", "1914"...] na linha; B.marco(lt, i, t) acende um; o.textos embaixo
    o = o || {}; var g = B.grupoEm(x, y, o), n = marcos.length, passo = w / Math.max(1, n - 1), tam = o.tam || Math.min(54, passo * 0.32);
    g.trilho = B.caixa(x, y, w, 10, { em: g, estilo: "border-radius:5px;background:var(--linha);transform-origin:0 50%" });
    g.marcos = marcos.map(function (m, i) {
      var mx = x - w / 2 + i * passo, d = B.caixa(mx, y, 44, 44, { em: g, estilo: "border-radius:50%;background:" + fundoCor("destaque") + ";border:6px solid var(--borda)" }), r = B.caixa(mx, y - tam * 1.1, passo * 0.96, tam * 1.3, { em: g, texto: m, tam: tam, estilo: "white-space:nowrap;color:var(--texto)" });
      var s = o.textos && o.textos[i] ? B.caixa(mx, y + tam * 1.3, passo * 0.96, tam * 1.6, { em: g, texto: o.textos[i], tam: tam * 0.55, estilo: "font-weight:700;line-height:1.1;color:var(--texto);opacity:.85" }) : null;
      [d, r, s].forEach(function (e) { if (e) gsap.set(e, { opacity: 0 }); }); return [d, r, s];
    }); return g;
  };
  B.marco = function (lt, i, t) { lt.marcos[i].forEach(function (e, j) { if (e) { tl.set(e, { opacity: 1 }, t); if (!j) tl.fromTo(e, { scale: 2.2 }, { scale: 1, duration: 0.35, ease: "back.out(2)", immediateRender: false }, t); } }); B.som("pop", t, 0.7); };
  B.antesDepois = function (x, y, w, h, antes, depois, t, o) { // dois cartões, ANTES e DEPOIS; o depois entra em t. antes/depois: texto ou function(g, w, h) que desenha dentro
    o = o || {}; var g = B.grupoEm(x, y, o), lw = (w - 40) / 2, lado = [];
    [[antes, "ANTES", "cinza"], [depois, "DEPOIS", "destaque"]].forEach(function (a, i) {
      var c = B.caixa(x - w / 2 + lw / 2 + i * (lw + 40), y, lw, h, { em: g, classe: "vidro" }); B.selo(a[1], lw / 2, 0, { em: c, cor: a[2], tam: Math.min(40, lw * 0.09) });
      if (typeof a[0] === "function") a[0](c, lw, h); else B.caixa(lw / 2, h / 2 + 20, lw - 50, h - 120, { em: c, texto: a[0], tam: o.tam || Math.min(58, (lw * 1.6) / Math.max(5, String(a[0]).length)), estilo: "line-height:1.15;color:var(--texto)" });
      lado.push(c);
    });
    gsap.set(lado[1], { opacity: 0 }); tl.set(lado[1], { opacity: 1 }, t); tl.fromTo(lado[1], { scale: 0.7, rotation: 4 }, { scale: 1, rotation: 0, duration: 0.45, ease: "back.out(1.8)", immediateRender: false }, t); B.som("pop", t, 0.8);
    g.antes = lado[0]; g.depois = lado[1]; return g;
  };
  B.barras = function (x, y, w, h, itens, t, o) { // barras que crescem: itens [["Brasil", 0.8], ...] de 0 a 1; o.valores ["80%", ...] em cima de cada uma
    o = o || {}; var g = B.grupoEm(x, y, o), n = itens.length, bw = (w / n) * 0.62, tam = o.tam || Math.min(40, (w / n) * 0.2);
    B.caixa(x, y + h / 2, w, 6, { em: g, estilo: "border-radius:3px;background:var(--linha)" });
    itens.forEach(function (it, i) {
      var bx = x - w / 2 + (i + 0.5) * (w / n), bh = Math.max(8, it[1] * (h - tam * 2)), cor1 = i === (o.forte == null ? -1 : o.forte) ? "destaque" : o.cor || "segunda";
      var b = B.caixa(bx, y + h / 2 - bh / 2, bw, bh, { em: g, estilo: "border-radius:calc(" + bw * 0.12 + "px*var(--curva)) calc(" + bw * 0.12 + "px*var(--curva)) 0 0;background:" + fundoCor(cor1) + ";border:var(--traco);transform-origin:50% 100%;box-shadow:var(--sombra-leve)" });
      B.caixa(bx, y + h / 2 + tam * 0.95, (w / n) * 0.96, tam * 1.3, { em: g, texto: it[0], tam: tam, estilo: "white-space:nowrap;color:var(--texto)" });
      var v = o.valores ? B.caixa(bx, y + h / 2 - bh - tam * 0.8, (w / n), tam * 1.3, { em: g, texto: o.valores[i], tam: tam * 1.1, estilo: "white-space:nowrap;color:var(--texto)" }) : null;
      var ti = t + i * (o.passo == null ? 0.18 : o.passo); gsap.set(b, { scaleY: 0 }); tl.to(b, { scaleY: 1, duration: 0.55, ease: "back.out(1.3)" }, ti); if (v) { gsap.set(v, { opacity: 0 }); tl.to(v, { opacity: 1, duration: 0.2 }, ti + 0.4); }
    }); B.som("pop", t, 0.6); return g;
  };
  B.comentario = function (x, y, w, texto, o) { // comentário de vídeo, SEM nome nem foto de ninguém: avatar genérico e "Comentário"; o.curtidas
    o = o || {}; var tam = o.tam || Math.min(40, w * 0.05), nl = linhas(texto, w - tam * 4.6, tam), h = nl * tam * 1.3 + tam * 3, c = B.caixa(x, y, w, h, junta(o, { classe: "vidro" }));
    B.caixa(tam * 1.7, tam * 1.7, tam * 2.2, tam * 2.2, { em: c, estilo: "border-radius:50%;background:" + fundoCor("cinza") });
    B.caixa(tam * 3.3 + (w - tam * 3.6) / 2, tam * 1.15, w - tam * 3.6, tam, { em: c, texto: o.titulo || "Comentário", tam: tam * 0.62, estilo: "justify-content:flex-start;text-align:left;opacity:.6;color:var(--texto)" });
    B.caixa(tam * 3.3 + (w - tam * 3.6) / 2, tam * 1.7 + (nl * tam * 1.3) / 2, w - tam * 3.6, nl * tam * 1.3, { em: c, texto: texto, tam: tam, estilo: "justify-content:flex-start;text-align:left;line-height:1.3;font-weight:700;color:var(--texto)" });
    if (o.curtidas) B.caixa(tam * 3.3 + (w - tam * 3.6) / 2, h - tam * 0.85, w - tam * 3.6, tam, { em: c, texto: o.curtidas + " curtidas", tam: tam * 0.7, estilo: "justify-content:flex-start;opacity:.75;color:var(--texto)" });
    return c;
  };

  // ---------- fotos (história com imagens) ----------
  B.foto = function (arquivo, t0, t1, o) { // foto na tela de t0 a t1, sempre andando devagar
    o = o || {}; var m = C.imagens[arquivo]; if (!m) throw new Error("não achei a imagem '" + arquivo + "' na pasta imagens. Tem: " + (Object.keys(C.imagens).join(", ") || "nenhuma"));
    if (!(t1 > t0)) throw new Error("a foto '" + arquivo + "' precisa de um fim depois do começo");
    var foco = o.foco || [0.5, 0.5], pos = foco[0] * 100 + "% " + foco[1] * 100 + "%", prop = m[0] / m[1], tela = W / H, cabe = o.inteira || prop / tela < 0.62 || prop / tela > 1.7, quadro = !!o.quadro, url = "assets/imagens/" + encodeURIComponent(arquivo);
    var g = B.caixa(W / 2, H / 2, W, H, { em: o.em, estilo: "overflow:hidden;background:" + (quadro ? "transparent" : "var(--fundo)") }), tom = o.antiga ? "grayscale(1) sepia(.38) contrast(1.08) brightness(.95)" : "none";
    function img(css) { var i = doc.createElement("img"); i.src = url; i.style.cssText = "position:absolute;display:block;" + css; return i; }
    var w = W, h = H, alvo;
    if (cabe && !quadro) g.appendChild(img("left:-6%;top:-6%;width:112%;height:112%;object-fit:cover;filter:blur(34px) brightness(.42) " + (o.antiga ? "grayscale(1) sepia(.38)" : ""))); // fundo: a própria foto, desfocada
    if (cabe || quadro) { var lim = quadro ? 0.68 : 0.78, esc = Math.min((W * lim) / m[0], (H * lim) / m[1]); w = m[0] * esc; h = m[1] * esc; }
    alvo = B.caixa(o.x || W / 2, o.y || (cabe || quadro ? H * 0.435 : H / 2), w, h, { em: g, estilo: quadro ? "border:16px solid #F4EFE4;border-bottom-width:54px;box-sizing:content-box;margin:-16px;box-shadow:0 40px 90px rgba(0,0,0,.6)" : cabe ? "box-shadow:0 30px 90px rgba(0,0,0,.55)" : "" });
    alvo.appendChild(img("left:0;top:0;width:100%;height:100%;object-fit:cover;object-position:" + pos + ";filter:" + tom)); alvo.style.transformOrigin = pos;
    var mv = o.mov || "entra", z = quadro || cabe ? 0.06 : 0.13, dx = W * 0.035, dy = H * 0.04, de = { scale: 1, x: 0, y: 0, rotation: o.giro || 0 }, pra = { scale: 1 + z, x: 0, y: 0, rotation: o.giro || 0 };
    if (mv === "sai") { de.scale = 1 + z; pra.scale = 1; } else if (mv !== "entra") { de.scale = pra.scale = quadro || cabe ? 1 : 1.12; var v = { esquerda: [1, 0], direita: [-1, 0], cima: [0, 1], baixo: [0, -1] }[mv]; if (!v) throw new Error("o movimento da foto é entra, sai, esquerda, direita, cima ou baixo (veio '" + mv + "')"); alvo.style.transformOrigin = "50% 50%"; de.x = v[0] * dx; pra.x = -v[0] * dx; de.y = v[1] * dy; pra.y = -v[1] * dy; }
    pra.duration = t1 - t0 + 0.6; pra.ease = "none"; tl.fromTo(alvo, de, pra, t0);
    if (t0 > 0) { gsap.set(g, { opacity: 0 }); tl.fromTo(g, { opacity: 0 }, { opacity: 1, duration: o.corte ? 0.02 : 0.45, ease: "none", immediateRender: false }, t0); }
    if (t1 < C.dur - 0.05) tl.set(g, { opacity: 0 }, t1 + 0.5); // a próxima já cobriu
    g.alvo = alvo; return g;
  };
  B.filme = function () { // cantos escuros e poeira de filme por cima das fotos
    var e = B.caixa(W / 2, H / 2, W, H, { em: doc.getElementById("fixo"), estilo: "background:radial-gradient(ellipse at 50% 50%,transparent 52%,rgba(0,0,0,.62) 100%)" }), i, j;
    for (i = 0; i < 14; i++) { var p = B.caixa(0, 0, 3 + (i % 4) * 2, 3 + (i % 3) * 3, { em: e, estilo: "border-radius:50%;background:rgba(255,255,255,.5);opacity:0" }); for (j = 0; j < Math.min(60, C.dur / 1.3); j++) { var t = j * 1.3 + (i * 0.37) % 1.3, a = Math.sin(i * 12.9 + j * 78.2) * 43758.5, b = Math.sin(i * 39.3 + j * 11.1) * 24634.6; a -= Math.floor(a); b -= Math.floor(b); tl.set(p, { x: a * W, y: b * H, opacity: 0.55 }, t); tl.set(p, { opacity: 0 }, t + 0.07); } }
    return e;
  };
  B.lugar = function (texto, t, ate, o) { // data e lugar, no canto de baixo: "Rio de Janeiro, 1950"
    o = o || {}; var tam = o.tam || 54, w = texto.length * tam * 0.66 + 80, e = B.caixa(o.x || 110 + w / 2, o.y || H - 250, w, tam * 1.9, { em: doc.getElementById("frente"), texto: texto, tam: tam, estilo: "border-left:12px solid " + V + ";background:linear-gradient(90deg,rgba(0,0,0,.72),rgba(0,0,0,.35));white-space:nowrap" });
    gsap.set(e, { opacity: 0 }); tl.fromTo(e, { opacity: 0, x: -60 }, { opacity: 1, x: 0, duration: 0.35, ease: CHEGA, immediateRender: false }, t); if (ate) tl.to(e, { opacity: 0, duration: 0.3 }, ate); B.som("tique", t, 1); return e;
  };

  // ---------- movimentos ----------
  B.surge = function (e, t, o) { o = o || {}; tl.fromTo(e, { scale: 0, rotation: o.giro || 0 }, { scale: 1, rotation: 0, duration: o.dur || 0.42, ease: "back.out(1.8)" }, t); if (o.som !== false) B.som("pop", t, o.vol); };
  B.entra = function (e, t, lado, o) { o = o || {}; var d = { esquerda: { x: -W }, direita: { x: W }, cima: { y: -H }, baixo: { y: H } }[lado || "baixo"]; d.rotation = o.giro == null ? -8 : o.giro; tl.fromTo(e, d, { x: 0, y: 0, rotation: o.fica || 0, duration: o.dur || 0.6, ease: "back.out(1.2)" }, t); gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t); }; // fora da hora ninguém vê, nem quando o grupo anda
  B.sai = function (e, t, lado, o) { var d = { esquerda: { x: -W }, direita: { x: W }, cima: { y: -H }, baixo: { y: H } }[lado || "baixo"]; d.duration = (o && o.dur) || 0.4; d.ease = "power3.in"; d.rotation = (o && o.giro) || 0; tl.to(e, d, t); tl.set(e, { opacity: 0 }, t + d.duration); };
  B.bate = function (e, t, o) { o = o || {}; gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t); tl.fromTo(e, { scale: 2.4, rotation: -12 }, { scale: 1, rotation: o.fica || 0, duration: 0.15, ease: PARTE_FORTE, immediateRender: false }, t); B.som("impacto", t + 0.14, o.vol == null ? 0.7 : o.vol); };
  B.aparece = function (e, t) { gsap.set(e, { opacity: 0 }); tl.to(e, { opacity: 1, duration: 0.15 }, t); };
  B.desloca = function (e, dx, dy, t, d) { tl.to(e, { x: dx, y: dy, duration: d || 0.4, ease: "back.out(1.3)" }, t); };
  B.tamanho = function (e, escala, t, d) { tl.to(e, { scale: escala, duration: d || 0.45, ease: SUAVE }, t); };
  B.some = function (e, t) { tl.to(e, { scale: 0, opacity: 0, duration: 0.22, ease: "back.in(2)" }, t); };
  B.move = function (e, x, y, t, d, o) { tl.to(e, junta(o, { x: x - e.cx, y: y - e.cy, duration: d || 0.5, ease: SUAVE }), t); };
  B.voa = function (e, x, y, t, d, o) { d = d || 0.5; var alto = Math.min(e.cy, y) - ((o && o.arco) || 70); tl.to(e, { x: x - e.cx, duration: d, ease: SUAVE5050 }, t); tl.to(e, { y: alto - e.cy, duration: d / 2, ease: CHEGA }, t); tl.to(e, { y: y - e.cy, duration: d / 2, ease: PARTE }, t + d / 2); if (!o || o.som !== false) B.som("moeda", t + d, 0.8); };
  B.gira = function (e, t, d, voltas) { tl.to(e, { rotation: "+=" + (voltas || 1) * 360, duration: d || 1, ease: "none" }, t); };
  B.anda = function (e, x, y, t, d, n) { // vai pulando até um ponto
    var x0 = e.px == null ? e.cx : e.px, y0 = e.py == null ? e.cy : e.py, i; n = n || 4; for (i = 1; i <= n; i++) B.voa(e, x0 + ((x - x0) * i) / n, y0 + ((y - y0) * i) / n, t + ((i - 1) * d) / n, d / n, { arco: 60, som: false }); e.px = x; e.py = y;
  };
  B.pulo = function (e, t, h, o) { tl.to(e, { y: "-=" + (h || 60), duration: 0.16, ease: CHEGA }, t); tl.to(e, { y: "+=" + (h || 60), duration: 0.16, ease: PARTE }, t + 0.16); if (!o || o.som !== false) B.som("tique", t + 0.32, 0.6); };
  B.treme = function (e, t, o) { tl.to(e, { x: "+=12", duration: 0.05, yoyo: true, repeat: 5, ease: "sine.inOut" }, t); if (!o || o.som !== false) B.som("impacto", t, 0.45); };
  B.pulsa = function (e, t) { tl.fromTo(e, { scale: 1.14 }, { scale: 1, duration: 0.4, ease: "back.out(3)", immediateRender: false }, t); };
  B.flutua = function (e, t, d) { var n = Math.max(1, Math.round((d || 3) / 1.2)); if (n % 2 === 0) n++; tl.to(e, { rotation: "+=1.6", duration: 1.2, yoyo: true, repeat: n, ease: "sine.inOut" }, t); };
  B.vira = function (a, b, t) { gsap.set(b, { opacity: 0 }); tl.to(a, { scaleX: 0, duration: 0.16, ease: PARTE }, t); tl.set(a, { opacity: 0 }, t + 0.16); tl.set(b, { opacity: 1 }, t + 0.16); tl.fromTo(b, { scaleX: 0 }, { scaleX: 1, duration: 0.4, ease: "back.out(2.2)", immediateRender: false }, t + 0.16); B.som("pop", t + 0.16); };
  B.faisca = function (x, y, t, o) { if (!o || o.som !== false) B.som("pop", t, 0.9); for (var k = 0; k < 10; k++) { var a = (k / 10) * Math.PI * 2, s = B.caixa(x, y, 34, 34, junta(o, { estilo: "border-radius:50%;z-index:20;background:" + (k % 2 ? V : "#fff") })); gsap.set(s, { opacity: 0 }); tl.fromTo(s, { opacity: 1, x: 0, y: 0, scale: 1 }, { opacity: 0, x: Math.cos(a) * 430, y: Math.sin(a) * 330, scale: 0.2, duration: 0.7, ease: CHEGA, immediateRender: false }, t); } };
  B.troca = function (a, b, t) { tl.to(a, { y: -H, duration: 0.5, ease: ESTALO }, t); tl.fromTo(b, { y: H }, { y: 0, duration: 0.5, ease: ESTALO }, t); tl.set(a, { opacity: 0 }, t + 0.55); };
  B.enfase = function (texto, t, ate, o) { o = o || {}; var e = B.texto(texto, o.x || W / 2, o.y || H * 0.84, o.tam || Math.min(190, (W * 1.25) / texto.length), { cor: o.cor || "destaque", estilo: "z-index:60;letter-spacing:var(--aperto);white-space:nowrap;text-shadow:var(--sombra-texto);color:" + V, em: doc.getElementById("frente") }); gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t); tl.fromTo(e, { scale: 1.7 }, { scale: 1, duration: 0.16, ease: CHEGA_FORTE, immediateRender: false }, t); if (ate) tl.set(e, { opacity: 0 }, ate); B.som("impacto", t, 1); return e; };

  B.impacto = function (texto, t, o) { // palavra gigante que bate no meio da tela e vai embora; o resto escurece por um instante
    o = o || {}; var d = o.dur || 0.95, y = o.y || H * 0.44, f = doc.getElementById("frente"), tam = o.tam || Math.min(H * 0.3, (W * 1.36) / Math.max(4, texto.length));
    var v = B.caixa(W / 2, H / 2, W, H, { em: f, estilo: "background:rgba(0,0,0,.66);opacity:0" }), e = B.caixa(W / 2, y, W, tam * 1.3, { em: f, texto: texto, tam: tam, estilo: "opacity:0;letter-spacing:-.03em;white-space:nowrap;text-shadow:0 14px 50px rgba(0,0,0,.9);color:" + (o.cor === "destaque" ? V : o.cor === "segunda" ? S : "#fff") });
    tl.to(v, { opacity: 1, duration: 0.08 }, t); tl.to(v, { opacity: 0, duration: 0.16 }, t + d - 0.14);
    tl.set(e, { opacity: 1 }, t); tl.fromTo(e, { scale: 1.9 }, { scale: 1, duration: 0.14, ease: CHEGA_FORTE, immediateRender: false }, t); tl.to(e, { scale: 1.06, duration: d - 0.3, ease: "none" }, t + 0.14); tl.to(e, { scale: 1.25, opacity: 0, duration: 0.14, ease: PARTE }, t + d - 0.14);
    B.som("impacto", t, o.vol == null ? 0.6 : o.vol); (B.impactos = B.impactos || []).push(t); return e;
  };

  // ---------- tela de celular e PC (estilo 14) ----------
  // janela de programa ou navegador: o.url (barra de endereço), o.titulo (barra de cima), o.claro. Devolve a janela; ponha as
  // peças dentro com { em: j.pagina } (posições dentro da página: 0 a j.pw, 0 a j.ph)
  B.janela = function (x, y, w, h, o) {
    o = o || {}; var claro = o.claro !== false, barra = Math.max(34, h * 0.075), j = B.caixa(x, y, w, h, junta(o, { estilo: "border-radius:" + barra * 0.4 + "px;overflow:hidden;background:" + (claro ? "#F5F6F8" : "#16181D") + ";box-shadow:0 40px 90px rgba(0,0,0,.5);border:1px solid rgba(255,255,255,.12)" }));
    var topo = B.caixa(w / 2, barra / 2, w, barra, { em: j, estilo: "background:" + (claro ? "#E3E6EB" : "#23262E") });
    ["#FF5F57", "#FEBC2E", "#28C840"].forEach(function (c, i) { B.caixa(barra * (0.55 + i * 0.5), barra / 2, barra * 0.3, barra * 0.3, { em: topo, estilo: "border-radius:50%;background:" + c }); });
    if (o.url || o.titulo) B.caixa(w / 2, barra / 2, w * 0.5, barra * 0.62, { em: topo, texto: o.url || o.titulo, tam: barra * 0.36, estilo: "border-radius:" + barra + "px;background:" + (claro ? "#fff" : "#2E323B") + ";color:" + (claro ? "#555" : "#bbb") + ";font-weight:600;white-space:nowrap" });
    j.pagina = B.caixa(w / 2, barra + (h - barra) / 2, w, h - barra, { em: j, estilo: "overflow:hidden;color:" + (claro ? "#14161A" : "#EEE") }); j.pw = w; j.ph = h - barra; return j;
  };
  // celular em pé com uma tela qualquer dentro: { em: c.tela } (0 a c.tw, 0 a c.th). o.app = "gravador" já desenha o gravador de voz
  B.celular = function (x, y, w, o) {
    o = o || {}; var h = w * 2.05, c = B.caixa(x, y, w, h, junta(o, { estilo: "border-radius:" + w * 0.14 + "px;background:#0A0A0C;border:" + w * 0.035 + "px solid #2A2A30;box-shadow:0 40px 90px rgba(0,0,0,.55);overflow:hidden" }));
    c.tw = w * 0.93; c.th = h * 0.95; c.tela = B.caixa(w / 2 - w * 0.035, h / 2 - w * 0.035, c.tw, c.th, { em: c, estilo: "overflow:hidden;border-radius:" + w * 0.11 + "px;background:" + (o.fundo || "#111215") });
    B.caixa(c.tw / 2, w * 0.06, w * 0.3, w * 0.07, { em: c.tela, estilo: "border-radius:99px;background:#000" });
    if (o.app === "gravador") {
      B.caixa(c.tw / 2, c.th * 0.16, c.tw, w * 0.1, { em: c.tela, texto: o.titulo || "Gravador", tam: w * 0.075, estilo: "color:#fff" });
      c.tempo = B.caixa(c.tw / 2, c.th * 0.3, c.tw, w * 0.16, { em: c.tela, texto: "00:00", tam: w * 0.13, estilo: "color:#fff;font-variant-numeric:tabular-nums" });
      c.onda = B.caixa(c.tw / 2, c.th * 0.52, c.tw * 0.86, c.th * 0.2, { em: c.tela, estilo: "display:flex;align-items:center;justify-content:space-between" });
      for (var i = 0; i < 26; i++) { var b = doc.createElement("i"); b.style.cssText = "display:block;width:" + c.tw * 0.017 + "px;border-radius:9px;background:" + V + ";height:" + (12 + ((i * 37) % 70)) + "%"; c.onda.appendChild(b); gsap.set(b, { scaleY: 0.08 }); }
      c.botao = B.caixa(c.tw / 2, c.th * 0.82, w * 0.26, w * 0.26, { em: c.tela, estilo: "border-radius:50%;border:" + w * 0.02 + "px solid #fff;background:" + V });
    }
    return c;
  };
  // o gravador do B.celular começa a gravar em t: a onda mexe e o relógio anda até 'ate'
  B.grava = function (c, t, ate) {
    [].forEach.call(c.onda.children, function (b, i) { tl.to(b, { scaleY: 1, duration: 0.18, ease: CHEGA }, t + i * 0.03); tl.to(b, { scaleY: 0.35, duration: 0.25, yoyo: true, repeat: Math.max(1, Math.round(((ate || t + 2) - t) / 0.5)), ease: "sine.inOut" }, t + 0.2 + i * 0.03); });
    tl.fromTo(c.botao, { scale: 1 }, { scale: 0.8, duration: 0.15, ease: CHEGA, immediateRender: false }, t); B.som("pop", t, 0.7);
    var n = Math.min(9, Math.max(1, Math.round((ate || t + 2) - t))), k, rel;
    gsap.set(c.tempo, { opacity: 1 });
    for (k = 1; k <= n; k++) { rel = B.caixa(c.tempo.cx, c.tempo.cy, c.tempo.cw, c.tempo.ch, { em: c.tela, texto: "00:0" + k, tam: parseFloat(c.tempo.style.fontSize), estilo: "color:#fff;opacity:0" });
      tl.set(rel, { opacity: 1 }, t + k); tl.set(k === 1 ? c.tempo : c["t" + (k - 1)], { opacity: 0 }, t + k); c["t" + k] = rel; }
  };
  // seta do mouse: B.cursor(x, y) aparece parada; B.clica(cur, x, y, t) vai até o ponto e clica (com som e onda)
  B.cursor = function (x, y, o) {
    var e = B.svg(x + 26, y + 36, 72, 88, "0 0 26 32", '<path d="M2 2 L2 26 L8 20 L12 30 L16 28 L12 19 L20 19 Z" fill="#fff" stroke="#111" stroke-width="2" stroke-linejoin="round"/>', junta(o, { em: doc.getElementById("frente") }));
    e.px = x; e.py = y; return e;
  };
  B.clica = function (cur, x, y, t, o) {
    var d = (o && o.dur) || 0.5; tl.to(cur, { x: x - cur.px, y: y - cur.py, duration: d, ease: MAO }, t - d);
    tl.to(cur, { scale: 0.82, duration: 0.07, yoyo: true, repeat: 1 }, t); B.som("tique", t, 0.9);
    var r = B.caixa(x, y, 90, 90, { em: doc.getElementById("frente"), estilo: "border-radius:50%;border:5px solid " + V });
    gsap.set(r, { opacity: 0 }); tl.fromTo(r, { opacity: 0.9, scale: 0.2 }, { opacity: 0, scale: 1.3, duration: 0.45, ease: CHEGA, immediateRender: false }, t);
    cur.px = x; cur.py = y;
  };
  // texto que vai sendo digitado dentro de uma peça (letra por letra) de t até t + d
  B.digita = function (e, texto, t, d) {
    var n = texto.length; d = d || Math.min(1.6, n * 0.05); var s = e.firstChild && e.firstChild.nodeType === 1 ? e.firstChild : e;
    if (s.style) { s.style.display = "inline-block"; s.style.whiteSpace = "nowrap"; }
    gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t);
    tl.fromTo(s, { clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0% 0 0)", duration: d, ease: "steps(" + Math.max(1, n) + ")", immediateRender: false }, t);
    var nt = Math.max(1, Math.min(n, Math.floor(d / 0.3) + 1)); for (var k = 0; k < nt; k++) B.som("tique", t + (d * k) / nt, 0.3);
  };

  // ---------- infográfico (estilo 15): fundo claro, etapas numeradas, setas e gráficos sem números inventados ----------
  // título no alto à esquerda, com um risco que se desenha embaixo
  B.cabecalho = function (texto, t, o) {
    o = o || {}; var tam = o.tam || Math.min(70, W * 0.034), e = B.caixa(W * 0.06 + W * 0.44, o.y || H * 0.11, W * 0.88, tam * 1.3, { texto: texto, tam: tam, estilo: "justify-content:flex-start;text-align:left;white-space:nowrap;color:var(--texto);letter-spacing:var(--aperto)" });
    var r = B.caixa(W * 0.06 + W * 0.06, (o.y || H * 0.11) + tam * 0.85, W * 0.12, tam * 0.16, { estilo: "border-radius:9px;background:" + V + ";transform-origin:0 50%" });
    B.aparece(e, t); gsap.set(r, { scaleX: 0 }); tl.to(r, { scaleX: 1, duration: 0.4, ease: CHEGA }, t + 0.1); return e;
  };
  // etapa do infográfico: círculo com ícone, número e rótulo embaixo. B.surge(etapa, t) faz entrar
  B.etapa = function (x, y, w, icone, rotulo, numero, o) {
    o = o || {}; var g = B.grupoEm(x, y), tam = o.tam || Math.min(44, w * 0.2);
    var forte = o.cor === "destaque";
    B.caixa(x, y, w, w, { em: g, estilo: "border-radius:50%;background:" + (forte ? "var(--texto)" : V) + ";box-shadow:var(--sombra);border:" + Math.max(6, w * 0.035) + "px solid var(--claro)" });
    B.icone(icone, x, y, w * 0.52, { em: g, cor: "claro" });
    if (numero != null) B.caixa(x - w * 0.36, y - w * 0.36, w * 0.3, w * 0.3, { em: g, texto: String(numero), tam: w * 0.15, estilo: "border-radius:50%;background:var(--claro);color:var(--texto);box-shadow:var(--sombra-leve)" });
    if (rotulo) B.caixa(x, y + w * 0.5 + tam * 1.1, w * 1.9, tam * 2.6, { em: g, texto: rotulo, tam: tam, estilo: "white-space:pre-line;line-height:1.15;color:var(--texto)" });
    return g;
  };
  // seta reta que se desenha de uma etapa até a outra (pontas fora dos círculos)
  B.seta = function (x1, y1, x2, y2, t, o) {
    o = o || {}; var ang = Math.atan2(y2 - y1, x2 - x1), c = cor(o.cor || "destaque")[0], gr = o.grossura || 8, cab = gr * 3.2;
    var e = B.svg(W / 2, H / 2, W, H, "0 0 " + W + " " + H, '<path pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" stroke-linecap="round" stroke-width="' + gr + '" style="stroke:' + c + '" d="M' + x1 + " " + y1 + "L" + x2 + " " + y2 + '"/>' +
      '<path class="cab" style="fill:' + c + '" d="M' + x2 + " " + y2 + "L" + (x2 - cab * Math.cos(ang - 0.5)) + " " + (y2 - cab * Math.sin(ang - 0.5)) + "L" + (x2 - cab * Math.cos(ang + 0.5)) + " " + (y2 - cab * Math.sin(ang + 0.5)) + 'Z"/>', o);
    var d = o.dur || 0.45; gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t); tl.to(e.querySelector("path"), { strokeDashoffset: 0, duration: d, ease: SUAVE }, t);
    var cb = e.querySelector(".cab"); gsap.set(cb, { opacity: 0 }); tl.set(cb, { opacity: 1 }, t + d); if (o.som !== false) B.som("tique", t + d, 0.6); return e;
  };

  // ---------- colagem com fotos (estilo 16): fotos de verdade com moldura, fita e letras recortadas ----------
  // foto com moldura branca e fita adesiva, torta. B.cai(foto, t) faz ela cair na mesa
  B.polaroid = function (arquivo, x, y, w, o) {
    o = o || {}; var m = C.imagens[arquivo]; if (!m) throw new Error("não achei a imagem '" + arquivo + "' na pasta imagens. Tem: " + (Object.keys(C.imagens).join(", ") || "nenhuma"));
    var b = w * 0.05, ih = o.quadrada ? w - 2 * b : (w - 2 * b) * 0.75, h = ih + b * (o.legenda ? 4.2 : 3), e = B.caixa(x, y, w, h, junta(o, { estilo: "background:#FBFAF6;box-shadow:0 18px 40px rgba(0,0,0,.35)" }));
    var f = B.caixa(w / 2, b + ih / 2, w - 2 * b, ih, { em: e, estilo: "background:url('assets/imagens/" + encodeURIComponent(arquivo) + "') " + (o.foco ? o.foco[0] * 100 + "% " + o.foco[1] * 100 + "%" : "50% 40%") + "/cover;filter:saturate(1.05) contrast(1.05)" });
    if (o.legenda) B.caixa(w / 2, b * 2 + ih + b * 0.9, w - 2 * b, b * 1.9, { em: e, texto: o.legenda, tam: b * 1.25, estilo: "color:#222;white-space:nowrap" });
    var fita = B.caixa(w * (o.fitaX || 0.5), -b * 0.3, w * 0.34, b * 1.5, { em: e, estilo: "background:rgba(255,236,160,.78);box-shadow:0 2px 6px rgba(0,0,0,.15);transform:rotate(" + (o.giroFita || -4) + "deg)" });
    gsap.set(e, { rotation: o.giro == null ? -5 : o.giro }); e.giro = o.giro == null ? -5 : o.giro; return e;
  };
  B.cai = function (e, t, o) {
    gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t);
    tl.fromTo(e, { scale: 1.6, rotation: (e.giro || 0) + 14, y: -60 }, { scale: 1, rotation: e.giro || 0, y: 0, duration: 0.32, ease: CHEGA, immediateRender: false }, t);
    if (!o || o.som !== false) B.som("pop", t + 0.25, 0.8);
  };
  // palavra de bilhete recortado: cada letra num pedaço de papel diferente, que entram uma atrás da outra a partir de t
  B.recorte = function (texto, x, y, tam, t, o) {
    o = o || {}; var g = B.grupoEm(x, y), papeis = [["#111", "#fff"], [V, "#fff"], ["#FBFAF6", "#111"], ["#F2D14B", "#111"], ["#2E5BFF", "#fff"]], letras = String(texto).split(""), larg = tam * 0.78, total = 0;
    letras.forEach(function (l) { total += l === " " ? larg * 0.5 : larg; });
    var cx = x - total / 2, i = 0;
    letras.forEach(function (l, k) {
      if (l === " ") { cx += larg * 0.5; return; }
      var p = papeis[(k * 3 + (o.semente || 0)) % papeis.length], giro = ((k * 47) % 15) - 7, e = B.caixa(cx + larg / 2, y + ((k * 29) % 9) - 4, larg * 0.92, tam * 1.15, { em: g, texto: l, tam: tam * (0.82 + ((k * 13) % 5) * 0.04), estilo: "background:" + p[0] + ";color:" + p[1] + ";box-shadow:0 6px 14px rgba(0,0,0,.3);transform:rotate(" + giro + "deg)" });
      cx += larg; gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t + i * 0.05); tl.fromTo(e, { scale: 1.8 }, { scale: 1, duration: 0.14, ease: CHEGA, immediateRender: false }, t + i * 0.05); i++;
    });
    if (o.som !== false) B.som("tique", t, 0.9); return g;
  };

  // ---------- quadro branco (estilo 17): traço que se desenha com a caneta e letra de mão ----------
  var caneta = null;
  function aCaneta() {
    if (caneta) return caneta;
    caneta = B.svg(0, 0, 150, 150, "0 0 60 60", '<path d="M6 54 L40 12 L50 20 L16 60 Z" fill="#2B2B2E"/><path d="M40 12 L46 4 L56 12 L50 20 Z" fill="' + "#E5121D" + '"/><path d="M6 54 L2 60 L10 57 Z" fill="#111"/>', { em: doc.getElementById("frente") });
    caneta.style.transformOrigin = "0 100%"; gsap.set(caneta, { opacity: 0 }); return caneta;
  }
  function canetaVai(x, y, t, d) { var c = aCaneta(); tl.set(c, { opacity: 1 }, t); tl.to(c, { x: x, y: y - 150, duration: d, ease: "none" }, t); }
  // desenho a mão: 'tracos' é o miolo de um SVG (paths com d=...) no espaço vb; tudo vira traço preto que se desenha de t a t + d
  B.desenha = function (tracos, x, y, w, h, vb, t, d, o) {
    o = o || {}; d = d || 0.9; var cor0 = o.cor === "destaque" ? V : "var(--texto)";
    var e = B.svg(x, y, w, h, vb, tracos.replace(/<path /g, '<path pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" fill="none" stroke-linecap="round" stroke-linejoin="round" '), o);
    var ps = e.querySelectorAll ? e.querySelectorAll("path") : [], n = ps.length || 1;
    [].forEach.call(ps, function (p, i) { p.style.stroke = cor0; p.setAttribute("stroke-width", o.grossura || 4); tl.to(p, { strokeDashoffset: 0, duration: d / n, ease: SUAVE5050 }, t + (d * i) / n); });
    gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t);
    canetaVai(x - w * 0.35, y - h * 0.2, t, d * 0.3); canetaVai(x + w * 0.35, y + h * 0.25, t + d * 0.3, d * 0.7);
    if (o.som !== false) B.som(o.cor === "destaque" ? "impacto" : "pop", t, 0.45); return e;
  };
  // texto escrito à mão, da esquerda pra direita, com a caneta indo junto
  B.escreve = function (texto, x, y, tam, t, d, o) {
    o = o || {}; d = d || Math.min(1.2, 0.08 * texto.length + 0.2);
    var e = B.caixa(x, y, o.w || W * 0.9, tam * 1.4, { texto: texto, tam: tam, estilo: "white-space:nowrap;color:" + (o.cor === "destaque" ? V : "var(--texto)") });
    var s = e.firstChild; if (s && s.style) s.style.display = "inline-block";
    gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t);
    tl.fromTo(s, { clipPath: "inset(-20% 100% -20% -8%)" }, { clipPath: "inset(-20% -8% -20% -8%)", duration: d, ease: "none", immediateRender: false }, t);
    var meia = Math.min(texto.length * tam * 0.26, (o.w || W * 0.9) / 2); canetaVai(x - meia, y + tam * 0.3, Math.max(0, t - 0.12), 0.12); canetaVai(x + meia, y + tam * 0.3, t, d);
    if (o.som !== false) B.som("tique", t, 0.4); return e;
  };
  B.solta = function (t) { if (caneta) tl.to(caneta, { opacity: 0, y: "+=80", duration: 0.25 }, t); }; // a caneta sai de cena

  // ---------- mapa e linha do tempo (estilo 18): mapa do mundo simplificado, pinos e rotas ----------
  // mapa do mundo (contornos simples, sem fronteiras). Posições dentro dele: m.ponto(lon, lat) devolve [x, y] na tela
  B.mapa = function (x, y, w, o) {
    o = o || {}; var h = w * 0.5, c = "var(--terra)";
    var terras = ["M42 78 L83 83 L111 56 L236 50 L292 61 L333 83 L347 111 L319 128 L292 153 L278 181 L272 172 L250 169 L231 178 L231 200 L256 208 L269 225 L283 228 L264 219 L244 211 L208 194 L189 172 L172 158 L153 133 L153 117 L125 92 L83 83 L42 78 Z", "M278 225 L300 217 L333 222 L361 247 L403 267 L392 292 L386 311 L367 325 L347 347 L325 361 L311 389 L306 403 L292 389 L294 361 L303 333 L306 300 L289 289 L275 264 L278 247 Z", "M472 150 L475 131 L494 128 L486 117 L500 111 L514 103 L522 92 L514 78 L533 67 L556 56 L583 56 L611 67 L617 89 L611 119 L583 125 L578 136 L567 144 L542 144 L528 128 L508 131 L486 150 Z", "M453 192 L456 172 L472 167 L486 150 L528 147 L556 158 L589 164 L597 172 L619 217 L642 219 L628 250 L611 292 L597 319 L578 342 L556 347 L542 328 L533 292 L536 264 L525 239 L478 239 L458 222 Z", "M611 119 L617 89 L611 67 L667 56 L722 47 L778 36 L889 47 L1000 61 L986 78 L944 83 L931 106 L894 117 L889 139 L861 153 L839 167 L833 189 L800 200 L794 222 L778 214 L772 228 L756 194 L722 222 L711 228 L700 194 L683 181 L658 181 L639 167 L633 172 L653 189 L644 208 L622 214 L606 189 L597 161 L600 147 L578 136 L583 125 Z", "M817 311 L839 297 L861 283 L881 283 L894 281 L906 303 L925 322 L919 344 L906 358 L883 347 L864 336 L828 347 L819 336 Z", "M361 83 L383 83 L444 56 L444 33 L403 19 L333 25 L306 36 L347 56 Z"];
    var m = B.svg(x, y, w, h, "0 0 1000 500", terras.map(function (d) { return '<path d="' + d + '" style="fill:' + c + ';stroke:var(--linha)" stroke-width="3" stroke-linejoin="round"/>'; }).join(""), o);
    m.ponto = function (lon, lat) { return [x - w / 2 + ((lon + 180) / 360) * w, y - h / 2 + ((90 - lat) / 180) * h]; };
    return m;
  };
  // pino que cai no lugar, com o nome do lugar ao lado
  B.pino = function (x, y, t, o) {
    o = o || {}; var g = B.grupoEm(x, y), tam = o.tam || 70;
    B.svg(x, y - tam * 0.5, tam * 0.8, tam, "0 0 40 50", '<path d="M20 48 C20 48 4 28 4 18 A16 16 0 0 1 36 18 C36 28 20 48 20 48 Z" style="fill:' + (o.cor === "segunda" ? S : V) + '" stroke="#fff" stroke-width="3"/><circle cx="20" cy="18" r="6" fill="#fff"/>', { em: g });
    if (o.nome) B.caixa(x + tam * 0.6 + o.nome.length * tam * 0.17, y - tam * 0.55, o.nome.length * tam * 0.36 + tam * 0.5, tam * 0.62, { em: g, texto: o.nome, tam: tam * 0.36, estilo: "border-radius:" + tam * 0.12 + "px;background:var(--faixa);color:var(--sobre-faixa);white-space:nowrap" });
    gsap.set(g, { opacity: 0 }); tl.set(g, { opacity: 1 }, t); tl.fromTo(g, { y: -120 }, { y: 0, duration: 0.35, ease: "bounce.out", immediateRender: false }, t);
    B.som("pop", t + 0.3, 0.8); return g;
  };
  // rota em arco, tracejada, que se desenha de um ponto ao outro com uma bolinha andando na frente
  B.rota = function (x1, y1, x2, y2, t, d, o) {
    o = o || {}; d = d || 0.8; var mx = (x1 + x2) / 2, my = Math.min(y1, y2) - Math.abs(x2 - x1) * 0.25;
    var e = B.svg(W / 2, H / 2, W, H, "0 0 " + W + " " + H, '<path pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" fill="none" stroke-linecap="round" stroke-width="7" style="stroke:' + V + '" d="M' + x1 + " " + y1 + " Q" + mx + " " + my + " " + x2 + " " + y2 + '"/>');
    tl.to(e.querySelector("path"), { strokeDashoffset: 0, duration: d, ease: SUAVE5050 }, t);
    var b = B.caixa(x1, y1, 26, 26, { estilo: "border-radius:50%;background:#fff;box-shadow:0 0 18px " + V });
    gsap.set(b, { opacity: 0 }); tl.set(b, { opacity: 1 }, t);
    var k, n = 12; for (k = 1; k <= n; k++) { var u = k / n, px = (1 - u) * (1 - u) * x1 + 2 * (1 - u) * u * mx + u * u * x2, py = (1 - u) * (1 - u) * y1 + 2 * (1 - u) * u * my + u * u * y2; tl.to(b, { x: px - x1, y: py - y1, duration: d / n, ease: "none" }, t + (d * (k - 1)) / n); }
    tl.to(b, { opacity: 0, duration: 0.15 }, t + d); if (o.som !== false) B.som("tique", t, 0.6); return e;
  };

  // ---------- minimalista (estilo 19): muito espaço, um objeto por vez, texto fino e espaçado, movimento lento ----------
  // objeto liso com luz e sombra macia: o.tipo "esfera" (padrão), "moeda" (dourada) ou "pilula"; o.cor "destaque" ou "segunda"
  B.objeto = function (x, y, w, o) {
    o = o || {}; var tipo = o.tipo || "esfera", c = o.cor === "segunda" ? S : V, h = tipo === "pilula" ? w * 0.42 : w;
    var fundo = tipo === "moeda" ? "radial-gradient(circle at 34% 28%,#FFF2C2,#E9B949 52%,#A87612)" : "radial-gradient(circle at 34% 28%,rgba(255,255,255,.85),transparent 38%)," + c;
    var e = B.caixa(x, y, w, h, junta(o, { estilo: "border-radius:" + h / 2 + "px;background:" + fundo + ";box-shadow:inset -" + w * 0.06 + "px -" + w * 0.08 + "px " + w * 0.14 + "px rgba(0,0,0,.28),0 " + w * 0.22 + "px " + w * 0.28 + "px -" + w * 0.12 + "px rgba(0,0,0,.35)" }));
    return e;
  };
  // texto fino e espaçado que entra fechando o espaço entre as letras; o.ate faz sumir devagar
  B.fino = function (texto, x, y, tam, t, o) {
    o = o || {}; var e = B.caixa(x, y, o.w || W * 0.9, tam * 1.6, { texto: texto, tam: tam, estilo: "white-space:nowrap;font-weight:" + (o.peso || 500) + ";color:" + (o.cor === "destaque" ? V : o.cor === "cinza" ? "var(--cinza2)" : "var(--texto)") + ";letter-spacing:.18em" });
    gsap.set(e, { opacity: 0 }); tl.fromTo(e, { opacity: 0, letterSpacing: "0.5em", y: 14 }, { opacity: 1, letterSpacing: "0.18em", y: 0, duration: 0.8, ease: CHEGA, immediateRender: false }, t);
    if (o.ate) tl.to(e, { opacity: 0, duration: 0.35, ease: PARTE }, o.ate - 0.35);
    return e;
  };

  // ---------- hacker / terminal (estilo 20): tela preta, letra de máquina, linhas digitadas e glitch ----------
  // janela de terminal; B.comando(term, "texto", t) põe a próxima linha, digitada. o.cor da linha: "destaque", "segunda" ou "apagado"
  B.terminal = function (x, y, w, h, o) {
    o = o || {}; var tam = o.tam || Math.min(46, h / 11), j = B.caixa(x, y, w, h, junta(o, { estilo: "border-radius:16px;background:rgba(4,8,6,.92);border:2px solid rgba(54,226,122,.35);box-shadow:0 0 60px rgba(54,226,122,.15),0 40px 90px rgba(0,0,0,.6);overflow:hidden" }));
    B.caixa(w / 2, tam * 0.9, w, tam * 1.8, { em: j, texto: o.titulo || "terminal", tam: tam * 0.6, estilo: "background:rgba(54,226,122,.12);color:rgba(54,226,122,.8);letter-spacing:.2em" });
    j.tam = tam; j.linha = 0; j.topo = tam * 2.6; return j;
  };
  B.comando = function (term, texto, t, o) {
    o = o || {}; var tam = term.tam * (o.grande || 1), y = term.topo + term.linha * term.tam * 1.45 + tam * 0.6; term.linha += o.grande ? o.grande * 1.1 : 1;
    var c = o.cor === "destaque" ? V : o.cor === "segunda" ? S : o.cor === "apagado" ? "rgba(54,226,122,.45)" : "#36E27A";
    var e = B.caixa(term.cw / 2, y, term.cw - tam * 1.6, tam * 1.3, { em: term, texto: texto, tam: tam, estilo: "justify-content:flex-start;text-align:left;white-space:pre;color:" + c + ";text-shadow:0 0 14px " + c });
    if (o.na) { B.aparece(e, t); if (o.som !== false) B.som("tique", t, 0.6); } else B.digita(e, texto, t, o.dur);
    return e;
  };
  // tremida de tela quebrada: a peça pula pros lados e a cor separa em vermelho e azul por um instante
  B.glitch = function (e, t, o) {
    var d = (o && o.dur) || 0.35, k;
    for (k = 0; k < 5; k++) tl.set(e, { x: ((k * 37) % 5 - 2) * 9, skewX: ((k * 53) % 7 - 3) * 2, filter: "drop-shadow(" + (k % 2 ? 6 : -6) + "px 0 #FF2A4F) drop-shadow(" + (k % 2 ? -6 : 6) + "px 0 #22C6FF)" }, t + (d * k) / 5);
    tl.set(e, { x: 0, skewX: 0, filter: "none" }, t + d); if (!o || o.som !== false) B.som("impacto", t, 0.4);
  };

  // ---------- pessoas em flat (estilo 21): gente desenhada, sem rosto, cores chapadas ----------
  // o.pose: "pe" (padrão), "celular" (segurando o celular perto da boca) ou "aponta" (braço esticado pro lado do o.lado);
  // o.pele, o.cabelo, o.roupa, o.calca: cores; o.cabeloTipo: "curto" ou "longo"
  B.gente = function (x, y, w, o) {
    o = o || {}; var pele = o.pele || "#C68863", cab = o.cabelo || "#2A1E1A", roupa = o.roupa || V, calca = o.calca || "#22324A", pose = o.pose || "pe", lado = o.lado === "esquerda" ? -1 : 1;
    var d = '<rect x="88" y="300" width="34" height="150" rx="14" fill="' + calca + '"/><rect x="128" y="300" width="34" height="150" rx="14" fill="' + calca + '"/>' +
      '<rect x="78" y="440" width="50" height="22" rx="11" fill="#1A1A1A"/><rect x="124" y="440" width="50" height="22" rx="11" fill="#1A1A1A"/>' +
      '<rect x="112" y="118" width="26" height="30" rx="8" fill="' + pele + '"/>' +
      '<path d="M70 170 Q72 138 125 138 Q178 138 180 170 L176 315 L74 315 Z" fill="' + roupa + '"/>';
    if (pose === "celular") d += '<path d="M76 160 Q52 210 64 290" stroke="' + roupa + '" stroke-width="30" fill="none" stroke-linecap="round"/><circle cx="64" cy="294" r="14" fill="' + pele + '"/>' +
      '<path d="M174 160 Q214 170 168 110" stroke="' + roupa + '" stroke-width="30" fill="none" stroke-linecap="round"/><circle cx="160" cy="104" r="14" fill="' + pele + '"/><rect x="148" y="62" width="28" height="50" rx="7" fill="#15151A"/>';
    else if (pose === "aponta") d += '<path d="M' + (lado > 0 ? 76 : 174) + ' 160 Q' + (lado > 0 ? 52 : 198) + ' 210 ' + (lado > 0 ? 64 : 186) + ' 290" stroke="' + roupa + '" stroke-width="30" fill="none" stroke-linecap="round"/><circle cx="' + (lado > 0 ? 64 : 186) + '" cy="294" r="14" fill="' + pele + '"/>' +
      '<path d="M' + (lado > 0 ? 174 : 76) + ' 160 L' + (lado > 0 ? 250 : 0) + ' 130" stroke="' + roupa + '" stroke-width="30" fill="none" stroke-linecap="round"/><circle cx="' + (lado > 0 ? 256 : -6) + '" cy="128" r="15" fill="' + pele + '"/>';
    else d += '<path d="M76 160 Q52 210 64 290" stroke="' + roupa + '" stroke-width="30" fill="none" stroke-linecap="round"/><circle cx="64" cy="294" r="14" fill="' + pele + '"/><path d="M174 160 Q198 210 186 290" stroke="' + roupa + '" stroke-width="30" fill="none" stroke-linecap="round"/><circle cx="186" cy="294" r="14" fill="' + pele + '"/>';
    d += '<ellipse cx="125" cy="84" rx="40" ry="46" fill="' + pele + '"/>' + (o.cabeloTipo === "longo" ? '<path d="M82 92 Q78 30 125 30 Q172 30 168 92 L172 150 Q150 130 150 80 Q125 60 100 80 Q100 130 78 150 Z" fill="' + cab + '"/>' : '<path d="M84 80 Q84 34 125 34 Q166 34 166 80 Q150 58 125 60 Q100 58 84 80 Z" fill="' + cab + '"/>');
    var e = B.svg(x, y, w, w * 1.85, "-10 20 270 450", d, o); e.style.transformOrigin = "50% 100%"; return e;
  };

  // ---------- documentário com fotos (estilo 22): foto em tela cheia andando devagar (B.foto), lugar e data (B.lugar) ----------
  // título de capítulo no meio da tela, com fios finos dos lados; some sozinho depois de o.dur segundos
  B.capitulo = function (cima, texto, t, o) {
    o = o || {}; var d = o.dur || 2, g = B.grupoEm(W / 2, H / 2), tam = o.tam || Math.min(110, (W * 1.3) / Math.max(8, texto.length));
    var v = B.caixa(W / 2, H / 2, W, H, { em: g, estilo: "background:rgba(0,0,0,.55)" });
    var a = B.caixa(W / 2, H / 2 - tam * 0.9, W, tam * 0.5, { em: g, texto: cima, tam: tam * 0.3, estilo: "letter-spacing:.4em;color:var(--segunda);white-space:nowrap" });
    var b = B.caixa(W / 2, H / 2 + tam * 0.1, W, tam * 1.3, { em: g, texto: texto, tam: tam, estilo: "white-space:nowrap;color:#fff" });
    [-1, 1].forEach(function (lado) { var f = B.caixa(W / 2 + lado * (texto.length * tam * 0.3 + 160), H / 2 + tam * 0.1, 200, 2, { em: g, estilo: "background:rgba(255,255,255,.7)" }); gsap.set(f, { scaleX: 0 }); tl.to(f, { scaleX: 1, duration: 0.6, ease: CHEGA }, t + 0.2); });
    gsap.set(g, { opacity: 0 }); tl.to(g, { opacity: 1, duration: 0.4 }, t); tl.fromTo(b, { letterSpacing: "0.2em" }, { letterSpacing: "0.02em", duration: d, ease: CHEGA, immediateRender: false }, t);
    tl.to(g, { opacity: 0, duration: 0.4 }, t + d); B.som("impacto", t, 0.35); return g;
  };

  // ---------- estilos pra quem aparece com o rosto (23 notícia, 24 viral, 25 limpo): a pessoa fica na tela, o resto entra em volta ----------
  function frente() { B.sobre = true; return doc.getElementById("frente"); } // a pessoa fica em tela cheia e as peças entram por cima
  // 23 notícia: tarja com nome embaixo à esquerda (some em 'ate')
  B.tarja = function (nome, cargo, t, ate, o) {
    o = o || {}; var tam = o.tam || 44, w = Math.max(nome.length, (cargo || "").length * 0.7) * tam * 0.62 + 120, x = 90 + w / 2, y = o.y || H * 0.74, g = B.grupoEm(x, y, { em: frente() });
    var a = B.caixa(x, y, w, tam * 1.5, { em: g, texto: nome, tam: tam, estilo: "justify-content:flex-start;padding-left:34px;background:#fff;color:#111;white-space:nowrap;border-left:14px solid " + V });
    var b = cargo ? B.caixa(x - w * 0.1, y + tam * 1.25, w * 0.8, tam * 1.05, { em: g, texto: cargo, tam: tam * 0.62, estilo: "justify-content:flex-start;padding-left:34px;background:" + V + ";color:#fff;white-space:nowrap" }) : null;
    gsap.set(g, { opacity: 0 }); tl.set(g, { opacity: 1 }, t); tl.fromTo(a, { clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0% 0 0)", duration: 0.4, ease: CHEGA, immediateRender: false }, t);
    if (b) tl.fromTo(b, { clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0% 0 0)", duration: 0.35, ease: CHEGA, immediateRender: false }, t + 0.15);
    if (ate) tl.to(g, { opacity: 0, duration: 0.25 }, ate); B.som("tique", t, 0.8); return g;
  };
  // manchete: faixa "URGENTE" + texto, que fica na parte de baixo; o.selo troca o "URGENTE"
  B.manchete = function (texto, t, ate, o) {
    o = o || {}; var tam = o.tam || 46, y = o.y || H * 0.82, w2 = texto.length * tam * 0.62 + 80, w1 = (o.selo || "URGENTE").length * tam * 0.7 + 60, g = B.grupoEm(W / 2, y, { em: frente() });
    var a = B.caixa(70 + w1 / 2, y, w1, tam * 1.7, { em: g, texto: o.selo || "URGENTE", tam: tam, estilo: "background:" + V + ";color:#fff;white-space:nowrap" });
    var b = B.caixa(70 + w1 + w2 / 2, y, w2, tam * 1.7, { em: g, texto: texto, tam: tam, estilo: "background:#fff;color:#111;white-space:nowrap" });
    gsap.set(g, { opacity: 0 }); tl.set(g, { opacity: 1 }, t); tl.fromTo(a, { x: -w1 - 200 }, { x: 0, duration: 0.35, ease: CHEGA, immediateRender: false }, t);
    tl.fromTo(b, { clipPath: "inset(0 100% 0 0)" }, { clipPath: "inset(0 0% 0 0)", duration: 0.45, ease: CHEGA, immediateRender: false }, t + 0.2);
    if (ate) tl.to(g, { opacity: 0, duration: 0.25 }, ate); B.som("impacto", t, 0.5); return g;
  };
  // faixa que corre no rodapé o tempo todo, com os assuntos (palavras soltas, separadas por •)
  B.rodape = function (itens, o) {
    o = o || {}; var tam = o.tam || 30, txt = (itens.join("   •   ") + "   •   "), f = B.caixa(W / 2, H - tam * 0.8, W, tam * 1.6, { em: frente(), estilo: "background:#111;overflow:hidden" });
    var s = B.caixa(W, tam * 0.8, txt.length * tam * 1.25, tam * 1.6, { em: f, texto: txt + txt, tam: tam, estilo: "white-space:nowrap;color:#eee;justify-content:flex-start;font-weight:600" });
    tl.fromTo(s, { x: 0 }, { x: -txt.length * tam * 0.55, duration: B.dur, ease: "none", immediateRender: false }, 0); return f;
  };
  // 24 viral: zoom no rosto (volta em 'ate'), círculo vermelho que se desenha, seta grossa e emoji que pula
  B.zoomRosto = function (t, esc, ate) {
    if (!eu) throw new Error("o zoom no rosto é só de cena com a pessoa"); B.sobre = true; gsap.set(eu, { transformOrigin: C.rosto[0] * 100 + "% " + C.rosto[1] * 100 + "%" });
    tl.to(eu, { scale: esc || 1.35, duration: 0.18, ease: CHEGA }, t); if (ate) tl.to(eu, { scale: 1, duration: 0.25, ease: SUAVE }, ate); B.som("impacto", t, 0.5);
  };
  B.circulo = function (x, y, w, t, o) {
    o = o || {}; var h = o.h || w * 1.1, e = B.svg(x, y, w, h, "0 0 100 110", '<ellipse cx="50" cy="55" rx="44" ry="49" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" fill="none" stroke-width="7" stroke-linecap="round" style="stroke:' + V + '"/>', junta(o, { em: frente() }));
    gsap.set(e, { rotation: -12, opacity: 0 }); tl.set(e, { opacity: 1 }, t); tl.to(e.querySelector("ellipse"), { strokeDashoffset: 0, duration: 0.35, ease: CHEGA }, t); B.som("pop", t, 0.6); if (o.ate) tl.to(e, { opacity: 0, duration: 0.2 }, o.ate); return e;
  };
  B.setao = function (x1, y1, x2, y2, t, o) {
    o = o || {}; var e = B.seta(x1, y1, x2, y2, t, junta(o, { grossura: 22, dur: 0.25, em: frente(), som: false })); if (o.ate) tl.to(e, { opacity: 0, duration: 0.2 }, o.ate); return e;
  };
  B.emoji = function (ch, x, y, tam, t, o) {
    o = o || {}; var e = B.caixa(x, y, tam * 1.3, tam * 1.3, { em: frente(), texto: ch, tam: tam, estilo: "filter:drop-shadow(0 10px 18px rgba(0,0,0,.4))" });
    B.surge(e, t, { giro: -25, som: o.som }); tl.to(e, { y: -18, duration: 0.3, yoyo: true, repeat: 3, ease: "sine.inOut" }, t + 0.4); if (o.ate) B.some(e, o.ate); return e;
  };
  // 24 viral (jeito Hormozi): legenda grande palavra por palavra, cortes secos com zoom alternado, zoom forte nas palavras
  // importantes e cartão com o que foi dito. B.viral({ fortes: ["437", "48"], troca: { "utilizações": "visualizações" } })
  // faz a legenda e os cortes da cena inteira; B.mostra põe o cartão. Com ele, a legenda corrida do vídeo fica desligada nesta parte.
  B.viral = function (o) {
    o = o || {}; B.sobre = true; var ps = C.palavras.filter(function (w) { return w.p.trim(); }), fortes = (o.fortes || []).map(limpa), troca = o.troca || {}, grupos = [], g = [];
    ps.forEach(function (w, i) { g.push(w); var prox = ps[i + 1], fim = /[.,!?;:]$/.test(w.p) || !prox || prox.t - w.f > 0.25 || g.length >= (o.max || 3); if (fim) { grupos.push(g); g = []; } });
    var tam = o.tam || Math.min(118, W * 0.062), y = o.y || H * 0.8, amarelo = o.cor || "#FFD400", zoomBase = 1, k;
    if (eu) gsap.set(eu, { transformOrigin: C.rosto[0] * 100 + "% " + C.rosto[1] * 100 + "%" });
    grupos.forEach(function (gr, gi) {
      var t0 = Math.max(0, gr[0].t), t1 = grupos[gi + 1] ? Math.max(0, grupos[gi + 1][0].t) : B.dur;
      var linha = B.caixa(W / 2, y, W * 0.94, tam * 1.3, { em: frente(), estilo: "display:flex;justify-content:center;align-items:center;gap:.28em;white-space:nowrap;font-size:" + tam + "px;font-weight:900;text-transform:uppercase;letter-spacing:-.01em" });
      gsap.set(linha, { opacity: 0 }); tl.set(linha, { opacity: 1 }, t0); tl.set(linha, { opacity: 0 }, t1);
      tl.fromTo(linha, { scale: 0.78 }, { scale: 1, duration: 0.12, ease: "back.out(3)", immediateRender: false }, t0);
      var forteNoGrupo = false;
      gr.forEach(function (w) {
        var txt = troca[w.p.replace(/[.,!?;:]+$/, "").toLowerCase()] || w.p.replace(/[.,!?;:]+$/, ""), sp = doc.createElement("span"); sp.textContent = txt;
        sp.style.cssText = "display:inline-block;color:#fff;-webkit-text-stroke:.07em #000;paint-order:stroke fill;text-shadow:0 .08em .12em rgba(0,0,0,.6)"; linha.appendChild(sp);
        var forte = fortes.indexOf(limpa(w.p)) >= 0; if (forte) forteNoGrupo = true;
        tl.set(sp, { color: forte ? amarelo : "#fff", scale: 1.12 }, Math.max(t0, w.t)); tl.to(sp, { scale: 1, duration: 0.12 }, Math.max(t0, w.t) + 0.01);
        if (!forte) tl.set(sp, { color: "#fff" }, Math.max(t0, w.f));
        if (forte && eu) { tl.to(eu, { scale: 1.35, duration: 0.14, ease: CHEGA }, w.t); B.som("impacto", w.t, 0.45); }
      });
      if (eu) { zoomBase = forteNoGrupo ? 1.35 : (gi % 2 ? 1.14 : 1); if (!forteNoGrupo) tl.set(eu, { scale: zoomBase }, t0); } // corte seco: alterna o enquadramento a cada frase
    });
    return grupos.length;
  };
  // cartão branco que pula no alto da tela mostrando o que foi dito: o.icone, o.texto (curto), o.lado ("esquerda"/"direita")
  B.mostra = function (t, ate, o) {
    o = o || {}; B.sobre = true; var w = o.w || 420, h = o.icone && o.texto ? 330 : 240, x = o.lado === "direita" ? W * 0.8 : W * 0.2, y = o.y || H * 0.3, c = B.caixa(x, y, w, h, { em: frente(), estilo: "border-radius:30px;background:#fff;box-shadow:0 26px 60px rgba(0,0,0,.45)" });
    if (o.icone) B.icone(o.icone, w / 2, o.texto ? 130 : h / 2, 170, { em: c, cor: o.cor || "destaque" });
    if (o.texto) B.caixa(w / 2, o.icone ? 270 : h / 2, w - 40, 80, { em: c, texto: o.texto, tam: o.tam || 70, estilo: "color:#111;font-weight:900;white-space:nowrap" });
    gsap.set(c, { opacity: 0 }); tl.set(c, { opacity: 1 }, t); tl.fromTo(c, { scale: 0.3, rotation: o.lado === "direita" ? 10 : -10 }, { scale: 1, rotation: o.lado === "direita" ? 3 : -3, duration: 0.35, ease: "back.out(2.2)", immediateRender: false }, t);
    if (ate) tl.to(c, { scale: 0, opacity: 0, duration: 0.2, ease: "back.in(2)" }, ate); B.som("pop", t, 0.8); return c;
  };
  // 23 notícia (jeito Vox / Johnny Harris): tarja pequena que se monta em etapas e print de notícia com marca-texto
  B.tarjaVox = function (nome, cargo, t, ate, o) {
    o = o || {}; var tam = o.tam || 56, x0 = 110, y = o.y || H * 0.7, w = Math.max(nome.length * tam * 0.62, (cargo || "").length * tam * 0.4) + 40, g = B.grupoEm(x0, y, { em: frente() });
    var barra = B.caixa(x0 + 4, y, 8, tam * 2.3, { em: g, estilo: "background:" + V + ";transform-origin:50% 100%" });
    var a = B.caixa(x0 + 24 + w / 2, y - tam * 0.5, w, tam * 1.2, { em: g, texto: nome, tam: tam, estilo: "justify-content:flex-start;color:#fff;white-space:nowrap;text-shadow:0 3px 14px rgba(0,0,0,.7)" });
    var b = cargo ? B.caixa(x0 + 24 + w / 2, y + tam * 0.62, w, tam * 0.9, { em: g, texto: cargo, tam: tam * 0.55, estilo: "justify-content:flex-start;color:rgba(255,255,255,.85);white-space:nowrap;font-weight:600;letter-spacing:.06em;text-shadow:0 3px 14px rgba(0,0,0,.7)" }) : null;
    gsap.set(barra, { scaleY: 0 }); tl.to(barra, { scaleY: 1, duration: 0.25, ease: CHEGA }, t);
    [a, b].forEach(function (e, i) { if (!e) return; gsap.set(e, { opacity: 0 }); tl.fromTo(e, { opacity: 0, x: -30 }, { opacity: 1, x: 0, duration: 0.3, ease: CHEGA, immediateRender: false }, t + 0.12 + i * 0.1); });
    if (ate) tl.to(g, { opacity: 0, duration: 0.25 }, ate); B.som("tique", t, 0.6); return g;
  };
  // print de notícia (papel, título serifado e linhas de texto) com marca-texto amarelo passando na frase 'marca' em tMarca
  B.print = function (titulo, marca, t, tMarca, ate, o) {
    o = o || {}; B.sobre = true; var w = o.w || 760, h = o.h || 520, x = o.x || (C.rosto[0] > 0.5 ? W * 0.27 : W * 0.73), y = o.y || H * 0.45;
    var p = B.caixa(x, y, w, h, { em: frente(), estilo: "background:#F7F4EC;box-shadow:0 30px 80px rgba(0,0,0,.55);border-radius:6px;overflow:hidden" });
    B.caixa(w / 2, 46, w, 92, { em: p, texto: o.fonte || "NOTÍCIA", tam: 26, estilo: "color:#7a7a7a;letter-spacing:.3em;border-bottom:2px solid #ddd8cc" });
    var tt = o.tamTitulo || 54, linhasT = Math.ceil((titulo.length * tt * 0.52) / (w - 80)), alto = linhasT * tt * 1.22;
    var tit = B.caixa(w / 2, 110 + alto / 2, w - 80, alto, { em: p, estilo: "color:#111;line-height:1.2;text-align:left;font-family:Georgia,serif;font-weight:700;font-size:" + tt + "px" });
    var k = marca ? titulo.toLowerCase().indexOf(marca.toLowerCase()) : -1, partes = k < 0 ? [titulo] : [titulo.slice(0, k), titulo.slice(k, k + marca.length), titulo.slice(k + marca.length)];
    partes.forEach(function (txt, n) { var sp = doc.createElement("span"); sp.textContent = txt; tit.appendChild(sp);
      if (n === 1) { sp.style.cssText = "background-image:linear-gradient(transparent 12%,rgba(255,212,0,.75) 12%,rgba(255,212,0,.75) 92%,transparent 92%);background-repeat:no-repeat;background-size:0% 100%;-webkit-box-decoration-break:clone;box-decoration-break:clone";
        tl.to(sp, { backgroundSize: "100% 100%", duration: 0.5, ease: SUAVE }, tMarca); B.som("tique", tMarca, 0.6); } });
    for (var i = 0; i < 4; i++) B.caixa(w / 2 - (i === 3 ? w * 0.18 : 0), 130 + alto + 36 + i * 34, (w - 80) * (i === 3 ? 0.6 : 1), 12, { em: p, estilo: "border-radius:6px;background:#D9D4C7" });
    tl.fromTo(p, { scale: 1 }, { scale: 1.04, duration: Math.max(0.5, (ate || B.dur) - t), ease: "none", immediateRender: false }, t + 0.45);
    gsap.set(p, { opacity: 0 }); tl.set(p, { opacity: 1 }, t); tl.fromTo(p, { y: 120, rotation: 4 }, { y: 0, rotation: -1.5, duration: 0.45, ease: CHEGA, immediateRender: false }, t); B.som("pop", t, 0.7);
    if (eu && o.empurra !== false) { gsap.set(eu, { transformOrigin: "50% 50%" }); tl.to(eu, { x: (x < W / 2 ? 1 : -1) * W * 0.17, scale: 1.36, duration: 0.6, ease: ESTALO }, t - 0.15); if (ate) tl.to(eu, { x: 0, scale: 1, duration: 0.6, ease: ESTALO }, ate); }
    if (ate) tl.to(p, { y: 140, opacity: 0, duration: 0.3, ease: PARTE }, ate - 0.05); return p;
  };

  // 26 recortado na cena: de t0 a t1 o fundo do vídeo some e a pessoa fica na frente da animação (o que estiver no palco).
  // o.contorno (padrão: sim) põe um contorno branco nela. Precisa do modelo do recorte (cena montar --permitir-download).
  B.recortado = function (t0, t1, o) {
    if (!eu) throw new Error("o recorte é só de cena com a pessoa"); o = o || {}; B.sobre = true; B.usaRecorte = true;
    var r = doc.getElementById("recorte"); if (o.contorno !== false && r && r.style) r.style.filter = "drop-shadow(5px 0 0 #fff) drop-shadow(-5px 0 0 #fff) drop-shadow(0 5px 0 #fff) drop-shadow(0 -5px 0 #fff) drop-shadow(0 20px 40px rgba(0,0,0,.45))";
    tl.set(eu, { opacity: 0 }, t0); tl.set(r, { opacity: 1 }, t0); tl.fromTo(r, { scale: 1.06 }, { scale: 1, duration: 0.35, ease: CHEGA, immediateRender: false }, t0); B.som("pop", t0, 0.7);
    if (t1) { tl.set(eu, { opacity: 1 }, t1); tl.set(r, { opacity: 0 }, t1); }
    return r;
  };
  // 25 limpo: cartão branco ao lado do rosto, com etiqueta, frase e risco na cor do canal
  B.lado = function (etiqueta, frase, t, ate, o) {
    o = o || {}; var w = o.w || 620, tam = o.tam || 64, x = o.x || (C.rosto[0] > 0.5 ? W * 0.27 : W * 0.73), y = o.y || H * 0.45, linhas = Math.ceil((frase.length * tam * 0.55) / (w - 90)), h = 110 + linhas * tam * 1.18 + 50;
    var c = B.caixa(x, y, w, h, { em: frente(), estilo: "border-radius:34px;background:#fff;box-shadow:0 30px 70px rgba(0,0,0,.3)" });
    B.caixa(w / 2, 64, w - 90, 40, { em: c, texto: etiqueta, tam: 28, estilo: "justify-content:flex-start;letter-spacing:.14em;color:#8a8a8a;font-weight:700" });
    B.caixa(w / 2, 100 + (linhas * tam * 1.18) / 2, w - 90, linhas * tam * 1.18, { em: c, texto: frase, tam: tam, estilo: "justify-content:flex-start;text-align:left;line-height:1.12;color:#111" });
    var r = B.caixa(45 + 60, h - 40, 120, 10, { em: c, estilo: "border-radius:5px;background:" + V + ";transform-origin:0 50%" });
    gsap.set(c, { opacity: 0 }); tl.set(c, { opacity: 1 }, t); tl.fromTo(c, { y: 40, scale: 0.96 }, { y: 0, scale: 1, duration: 0.45, ease: CHEGA, immediateRender: false }, t);
    gsap.set(r, { scaleX: 0 }); tl.to(r, { scaleX: 1, duration: 0.4, ease: CHEGA }, t + 0.25);
    if (ate) tl.to(c, { opacity: 0, y: -20, duration: 0.3 }, ate); B.som("pop", t, 0.6);
    if (eu && o.empurra !== false && !B.empurrado) { B.empurrado = true; gsap.set(eu, { transformOrigin: "50% 50%" }); tl.to(eu, { x: (x < W / 2 ? 1 : -1) * W * 0.17, scale: 1.36, duration: 0.6, ease: ESTALO }, t - 0.15); } // a pessoa vai pro outro lado e abre espaço
    if (eu && ate && o.volta) { B.empurrado = false; tl.to(eu, { x: 0, scale: 1, duration: 0.6, ease: ESTALO }, ate); }
    return c;
  };

  // ---------- tipografia animada (estilo 13): só palavras, cada uma entra quando é dita ----------
  // a primeira vez que a palavra é dita a partir de t0 (assim a mesma palavra repetida pega a vez certa sozinha)
  B.depois = function (palavra, t0) {
    var alvo = limpa(palavra), i;
    for (i = 0; i < C.palavras.length; i++) if (limpa(C.palavras[i].p) === alvo && C.palavras[i].t >= (t0 || 0) - 0.05) return Math.max(0, C.palavras[i].t);
    throw new Error("a palavra '" + palavra + "' não é dita" + (t0 ? " depois de " + t0.toFixed(2) + " s" : "") + " nesta cena");
  };
  // B.tipo(["ESSE VÍDEO", "EU *NÃO EDITEI*"], { ate: 2.6 }): uma tela de texto, linha por linha. *palavra* = cor do canal e
  // batida com som; ~palavra~ = só o contorno; palavra=fala quando o texto na tela é diferente do dito ("R$30=trinta").
  // o.tam (altura da letra), o.y (centro), o.desde (procura as palavras a partir daí), o.ate (sai pra cima), o.grande (destaque)
  B.tipo = function (linhas, o) {
    o = o || {}; var cx = o.x || W / 2, cy = o.y || H * 0.47, g = B.grupoEm(cx, cy), n = linhas.length, maior = 0, t = o.desde || 0, primeiro = null;
    linhas.forEach(function (l) { maior = Math.max(maior, l.replace(/[*~]|=\S+/g, "").length); });
    var tam = o.tam || Math.min(H * (n > 2 ? 0.22 : 0.3), (W * 0.86) / Math.max(4, maior * 0.4)), alto = tam * 1.02;
    linhas.forEach(function (l, i) {
      var y = cy + (i - (n - 1) / 2) * alto, linha = B.caixa(cx, y, W * 0.96, alto, { em: g, classe: "tipo-linha", estilo: "display:flex;justify-content:center;align-items:center;gap:.24em;white-space:nowrap;line-height:.92;font-size:" + tam + "px;letter-spacing:var(--aperto);color:var(--texto);text-shadow:var(--sombra-texto)" });
      l.split(/\s+/).filter(Boolean).forEach(function (pal) {
        var forte = /^\*.*\*$/.test(pal), oco = /^~.*~$/.test(pal), limpo = pal.replace(/^[*~]|[*~]$/g, ""), partes = limpo.split("="), tela = partes[0], dita = partes[1] || tela;
        var s = doc.createElement("span"); s.textContent = tela; s.style.display = "inline-block"; s.style.transformOrigin = "50% 60%"; linha.appendChild(s);
        if (forte) { s.style.color = V; s.style.fontSize = (o.grande || 1.35) + "em"; }
        if (oco) { s.style.color = "transparent"; s.style.webkitTextStroke = ".035em " + (forte ? V : "var(--texto)"); s.style.textShadow = "none"; }
        var q = /[a-z0-9]/i.test(limpa(dita)) ? B.depois(dita, t) : t; t = q + 0.01; if (primeiro == null) primeiro = q;
        gsap.set(s, { opacity: 0 });
        if (forte) {
          tl.set(s, { opacity: 1 }, q); tl.fromTo(s, { scale: 1.9 }, { scale: 1, duration: 0.16, ease: CHEGA_FORTE, immediateRender: false }, q); B.som("impacto", q + 0.05, 0.45);
          s.style.position = "relative"; var risco = doc.createElement("i"); risco.style.cssText = "position:absolute;left:0;right:0;bottom:-.06em;height:.08em;background:" + V + ";transform-origin:0 50%";
          s.appendChild(risco); gsap.set(risco, { scaleX: 0 }); tl.to(risco, { scaleX: 1, duration: 0.25, ease: CHEGA }, q + 0.12);
          if (!o.semFundo) { var fantasma = B.caixa(cx, cy, W * 2, H * 0.8, { em: g, texto: tela, tam: H * 0.62, estilo: "white-space:nowrap;color:transparent;-webkit-text-stroke:3px rgba(255,255,255,.07);z-index:-1" });
            gsap.set(fantasma, { opacity: 0 }); tl.set(fantasma, { opacity: 1 }, q); tl.fromTo(fantasma, { x: W * 0.08 }, { x: -W * 0.08, duration: Math.max(0.5, (o.ate || B.dur) - q), ease: "none", immediateRender: false }, q); }
        }
        else tl.fromTo(s, { opacity: 0, y: tam * 0.35, scale: 0.86 }, { opacity: 1, y: 0, scale: 1, duration: 0.2, ease: "back.out(2)", immediateRender: false }, q);
      });
    });
    if (g.querySelectorAll) [].forEach.call(g.querySelectorAll(".tipo-linha"), function (l) { var w = l.scrollWidth; if (w > W * 0.94) l.style.fontSize = parseFloat(l.style.fontSize) * (W * 0.94) / w + "px"; }); // linha que não cabe encolhe (só no navegador)
    var fim = o.ate || B.dur; tl.fromTo(g, { scale: 1 }, { scale: 1.05, duration: Math.max(0.3, fim - primeiro), ease: "none", immediateRender: false }, primeiro);
    if (o.ate) { tl.to(g, { y: -H * 0.12, opacity: 0, duration: 0.2, ease: PARTE }, o.ate - 0.2); }
    g.fim = t; return g;
  };

  B.titulo = function (cima, baixo, o) { // título fixo no alto do Short: duas faixas, a de cima na cor do canal
    o = o || {}; B.temTitulo = true; var g = doc.getElementById("fixo"), y = o.y || H * 0.115, lim = W * 0.84, t1 = Math.min(92, (lim * 1.42) / Math.max(5, cima.length)), t2 = baixo ? Math.min(118, (lim * 1.42) / Math.max(5, baixo.length)) : 0;
    function faixa(txt, yy, tam, fundo, cor, giro) { var w = Math.min(W - 60, txt.length * tam * 0.665 + tam * 0.8), e = B.caixa(W / 2, yy, w, tam * 1.28, { em: g, texto: txt, tam: tam, estilo: "letter-spacing:var(--aperto);white-space:nowrap;border:var(--traco);border-radius:calc(" + tam * 0.12 + "px*var(--curva));background:" + fundo + ";color:" + cor }); gsap.set(e, { rotation: giro }); return e; }
    var a = faixa(cima, y, t1, V, "var(--sobre-destaque)", -1.4), b = baixo ? faixa(baixo, y + t1 * 0.62 + t2 * 0.66, t2, "var(--faixa)", "var(--sobre-faixa)", -1.4) : null; return [a, b];
  };

  B.painel = function (t0, t1) { // no Short em caixa: a animação entra no lugar da pessoa, de t0 a t1. Devolve o grupo; as posições são de 0 a 1000 (largura) e 0 a 960 (altura)
    var c = C.eu0; if (!c || !c.r) throw new Error("o B.painel é só do Short no layout caixa"); if (!(t1 > t0)) throw new Error("o B.painel precisa de um fim depois do começo");
    var e = B.caixa(c.x + c.w / 2, c.y + c.h / 2, c.w, c.h, { em: doc.getElementById("fixo"), estilo: "overflow:hidden;border-radius:" + c.r + "px;border:" + c.b + "px solid " + V + ";background:var(--papel);opacity:0" });
    var g = doc.createElement("div"); g.className = "g"; e.appendChild(g); tl.set(e, { opacity: 1 }, t0); tl.fromTo(g, { y: 90 }, { y: 0, duration: 0.3, ease: CHEGA_FORTE }, t0); tl.set(e, { opacity: 0 }, t1); return g;
  };

  // ---------- a pessoa (só quando a cena tem o vídeo dela) ----------
  var eu = C.video ? doc.getElementById("eu") : null, e0 = C.eu0 || { x: 0, y: 0, w: W, h: H }; if (eu) gsap.set(eu, { x: e0.x, y: e0.y });
  B.encolhe = function (t, o) { // o.forma "quadro" (em pé) ou "circulo"; x, y = centro
    if (!eu) throw new Error("esta cena não tem a pessoa na tela (é só voz)"); o = o || {};
    var ci = o.forma === "circulo", w = o.w || (ci ? 540 : 600), h = o.h || (ci ? w : 750), x = o.x || (H > W ? W / 2 : W * 0.8), y = o.y || (H > W ? H * 0.6 : H / 2), esc = Math.max(w / W, h / H), lw = W * esc, lh = H * esc;
    var px = lw > w + 1 ? ((C.rosto[0] * lw - w / 2) / (lw - w)) * 100 : 50, py = lh > h + 1 ? ((C.rosto[1] * lh - h / 2) / (lh - h)) * 100 : 50; px = Math.max(0, Math.min(100, px)); py = Math.max(0, Math.min(100, py));
    eu.querySelector("video").style.objectPosition = px.toFixed(1) + "% " + py.toFixed(1) + "%";
    tl.to(eu, { x: x - w / 2, y: y - h / 2, width: w, height: h, borderRadius: ci ? w / 2 : 44, borderWidth: 6, duration: 0.75, ease: ESTALO }, t);
    tl.to(eu, { boxShadow: "0 40px 90px rgba(0,0,0,.6)", duration: 0.01 }, t + 0.3);
  };
  B.cresce = function (t) { if (!eu) throw new Error("esta cena não tem a pessoa na tela (é só voz)"); tl.to(eu, { x: e0.x, y: e0.y, width: e0.w, height: e0.h, borderRadius: e0.r || 0, borderWidth: e0.b || 0, duration: 0.7, ease: ESTALO }, t); B.voltou = t + 0.7; };
  // A pessoa sai de cena (a animação fica com a tela toda) e volta depois, no mesmo lugar e tamanho em que estava.
  // Use depois do B.encolhe: B.sumir(t, "direita") e B.voltar(t2, "direita"). Lado: direita, esquerda, cima ou baixo.
  var LADO_EU = { direita: [1, 0], esquerda: [-1, 0], cima: [0, -1], baixo: [0, 1] };
  B.sumir = function (t, lado) {
    if (!eu) throw new Error("esta cena não tem a pessoa na tela (é só voz)"); var d = LADO_EU[lado || "direita"] || LADO_EU.direita;
    tl.to(eu, { xPercent: d[0] * 120, yPercent: d[1] * 120, opacity: 0, duration: 0.45, ease: PARTE }, t);
  };
  B.voltar = function (t, lado) {
    if (!eu) throw new Error("esta cena não tem a pessoa na tela (é só voz)"); var d = LADO_EU[lado || "direita"] || LADO_EU.direita;
    tl.fromTo(eu, { xPercent: d[0] * 120, yPercent: d[1] * 120, opacity: 0 }, { xPercent: 0, yPercent: 0, opacity: 1, duration: 0.5, ease: ESTALO, immediateRender: false }, t);
  };

  // fundo vivo; num vídeo em partes, uma parte vai e a outra volta, pra emenda não pular
  var ida = !(C.parte && C.parte % 2 === 0), P = function (x, y) { return ida ? [{ x: 0, y: 0 }, { x: x, y: y }] : [{ x: x, y: y }, { x: 0, y: 0 }]; }, f = P(-48, -48), f1 = P(180, 140), f2 = P(-220, -150);
  f[1].duration = f1[1].duration = f2[1].duration = C.dur; f[1].ease = "none"; f1[1].ease = f2[1].ease = "sine.inOut";
  tl.fromTo("#pts", f[0], f[1], 0); tl.fromTo("#l1", f1[0], f1[1], 0); tl.fromTo("#l2", f2[0], f2[1], 0);
  // entre uma parte e outra, o desenho sobe e o próximo entra por baixo, como no B.troca
  if (C.parte > 1) tl.fromTo("#palco", { y: H }, { y: 0, duration: 0.35, ease: CHEGA_FORTE }, 0);
  if (C.parte && C.parte < C.de_partes) tl.to("#palco", { y: -H, duration: 0.3, ease: PARTE_FORTE }, C.dur - 0.3);
  return B;
}

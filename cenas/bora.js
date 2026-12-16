// Peças e movimentos das cenas do Bora. Todas as posições são do CENTRO da peça, em pixels da tela (W x H).
// Os tempos são em segundos desde o começo da cena. Código da skill (MIT).
function criarBora(C, gsap, tl, doc) {
  var B = { W: C.w, H: C.h, dur: C.dur, sons: [] }, W = C.w, H = C.h, seq = 0, V = "var(--destaque)", S = "var(--segunda)";
  var root = doc.getElementById("root");
  function limpa(p) { return String(p).toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]/g, ""); }

  function comAcento(p) { return String(p).toLowerCase().normalize("NFC").replace(/[^a-z0-9\u00e0-\u00ff]/g, ""); }

  // ---------- tempo e som ----------
  // começo da palavra falada; vez = 1 pra primeira vez que ela aparece, 2 pra segunda...
  B.em = function (palavra, vez) {
    var n = vez || 1, alvo = limpa(palavra), i, com = comAcento(palavra), igual = C.palavras.some(function (w) { return comAcento(w.p) === com; }); // "e" não pega o "é"
    for (i = 0; i < C.palavras.length; i++) if ((igual ? comAcento(C.palavras[i].p) === com : limpa(C.palavras[i].p) === alvo) && --n === 0) return Math.max(0, C.palavras[i].t);
    throw new Error("a palavra '" + palavra + "'" + (vez > 1 ? " (vez " + vez + ")" : "") + " não existe na fala desta cena");
  };
  B.som = function (tipo, t, vol) { B.sons.push({ tipo: tipo, t: t, vol: vol == null ? 1 : vol }); };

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
  B.enche = function (barra, ate, t, d) { tl.to(barra.cheio, { scaleX: ate, duration: d || 0.5, ease: "power3.out" }, t); };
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
    e.cx = x; e.cy = y; tl.fromTo(e.fim, { scale: 1.5 }, { scale: 1, duration: 0.16, ease: "power4.out", immediateRender: false }, t1); return e;
  };
  B.fio = function (x1, y1, x2, y2, t, o) { // linha curva que se desenha
    o = o || {}; var m = (x1 + x2) / 2, d = Math.abs(x2 - x1) > Math.abs(y2 - y1) ? "C" + m + " " + y1 + " " + m + " " + y2 : "C" + x1 + " " + (y1 + y2) / 2 + " " + x2 + " " + (y1 + y2) / 2;
    var e = B.svg(W / 2, H / 2, W, H, "0 0 " + W + " " + H, '<path pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" stroke-width="' + (o.grossura || 8) + '" stroke-linecap="round" style="stroke:' + cor(o.cor)[0] + '" d="M' + x1 + " " + y1 + " " + d + " " + x2 + " " + y2 + '"/>', o);
    tl.to(e.querySelector("path"), { attr: { "stroke-dashoffset": 0 }, duration: o.dur || 0.4, ease: "power2.out" }, t); return e;
  };
  B.grafico = function (x, y, w, h, pontos, t, d, o) { // linha de gráfico SEM números; pontos de 0 a 1
    o = o || {}; var e = B.caixa(x, y, w, h, junta(o, { classe: "vidro" })), p = pontos.map(function (v, i) { return (40 + ((w - 80) * i) / (pontos.length - 1)).toFixed(1) + " " + (h - 40 - (h - 80) * v).toFixed(1); });
    var g = B.svg(w / 2, h / 2, w, h, "0 0 " + w + " " + h, '<path d="M40 ' + (h - 40) + "H" + (w - 40) + '" style="stroke:var(--linha)" stroke-width="4"/><path class="l" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" d="M' + p.join("L") + '" style="stroke:' + cor(o.cor)[0] + '" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/>', { em: e });
    gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t); // o painel só aparece na hora da linha
    tl.to(g.querySelector(".l"), { attr: { "stroke-dashoffset": 0 }, duration: d || 1, ease: "power1.inOut" }, t); return e;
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
    var sobe = bh + 14 * k; c.bolhas.forEach(function (x) { tl.to(x, { y: "-=" + sobe, duration: 0.25, ease: "power2.out" }, t); });
    gsap.set(b, { y: c.fundo - bh / 2, opacity: 0 }); tl.set(b, { opacity: 1 }, t); tl.fromTo(b, { scale: 0.6 }, { scale: 1, duration: 0.3, ease: "back.out(2)", immediateRender: false }, t);
    b.style.transformOrigin = meu ? "100% 100%" : "0% 100%"; c.bolhas.push(b); B.som("tique", t, 1); return b;
  };
  B.notificacao = function (titulo, texto, t, o) { // aviso que desce do alto da tela e some; o.icone (nome de ícone), o.dur
    o = o || {}; var w = Math.min(W * 0.9, 900), tam = o.tam || Math.min(40, w * 0.045), h = tam * 3.4, y = o.y || h / 2 + H * 0.03, n = B.caixa(W / 2, y, w, h, { em: doc.getElementById("frente"), estilo: "border-radius:calc(" + tam * 0.9 + "px*var(--curva));background:var(--claro);color:var(--sobre-claro);box-shadow:var(--sombra);border:var(--traco)" });
    B.icone(o.icone || "celular", h * 0.55, h / 2, h * 0.62, { em: n }); B.caixa(h + (w - h * 1.15) / 2, h * 0.32, w - h * 1.15, tam * 1.2, { em: n, texto: titulo, tam: tam, estilo: "justify-content:flex-start;text-align:left;white-space:nowrap;color:inherit" });
    B.caixa(h + (w - h * 1.15) / 2, h * 0.68, w - h * 1.15, tam * 1.2, { em: n, texto: texto, tam: tam * 0.8, estilo: "justify-content:flex-start;text-align:left;white-space:nowrap;font-weight:600;opacity:.8;color:inherit" });
    gsap.set(n, { opacity: 0 }); tl.set(n, { opacity: 1 }, t); tl.fromTo(n, { y: -h * 1.6 }, { y: 0, duration: 0.45, ease: "back.out(1.5)", immediateRender: false }, t); B.som("tique", t, 1);
    var d = o.dur == null ? 2.4 : o.dur; if (d) tl.to(n, { y: -h * 1.6, duration: 0.35, ease: "power3.in" }, t + d); return n;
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
    gsap.set(e, { opacity: 0 }); tl.fromTo(e, { opacity: 0, x: -60 }, { opacity: 1, x: 0, duration: 0.35, ease: "power3.out", immediateRender: false }, t); if (ate) tl.to(e, { opacity: 0, duration: 0.3 }, ate); B.som("tique", t, 1); return e;
  };

  // ---------- movimentos ----------
  B.surge = function (e, t, o) { o = o || {}; tl.fromTo(e, { scale: 0, rotation: o.giro || 0 }, { scale: 1, rotation: 0, duration: o.dur || 0.42, ease: "back.out(1.8)" }, t); if (o.som !== false) B.som("pop", t, o.vol); };
  B.entra = function (e, t, lado, o) { o = o || {}; var d = { esquerda: { x: -W }, direita: { x: W }, cima: { y: -H }, baixo: { y: H } }[lado || "baixo"]; d.rotation = o.giro == null ? -8 : o.giro; tl.fromTo(e, d, { x: 0, y: 0, rotation: o.fica || 0, duration: o.dur || 0.6, ease: "back.out(1.2)" }, t); gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t); }; // fora da hora ninguém vê, nem quando o grupo anda
  B.sai = function (e, t, lado, o) { var d = { esquerda: { x: -W }, direita: { x: W }, cima: { y: -H }, baixo: { y: H } }[lado || "baixo"]; d.duration = (o && o.dur) || 0.4; d.ease = "power3.in"; d.rotation = (o && o.giro) || 0; tl.to(e, d, t); tl.set(e, { opacity: 0 }, t + d.duration); };
  B.bate = function (e, t, o) { o = o || {}; gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t); tl.fromTo(e, { scale: 2.4, rotation: -12 }, { scale: 1, rotation: o.fica || 0, duration: 0.15, ease: "power4.in", immediateRender: false }, t); B.som("impacto", t + 0.14, o.vol == null ? 0.7 : o.vol); };
  B.aparece = function (e, t) { gsap.set(e, { opacity: 0 }); tl.to(e, { opacity: 1, duration: 0.15 }, t); };
  B.desloca = function (e, dx, dy, t, d) { tl.to(e, { x: dx, y: dy, duration: d || 0.4, ease: "back.out(1.3)" }, t); };
  B.tamanho = function (e, escala, t, d) { tl.to(e, { scale: escala, duration: d || 0.45, ease: "power3.inOut" }, t); };
  B.some = function (e, t) { tl.to(e, { scale: 0, opacity: 0, duration: 0.22, ease: "back.in(2)" }, t); };
  B.move = function (e, x, y, t, d, o) { tl.to(e, junta(o, { x: x - e.cx, y: y - e.cy, duration: d || 0.5, ease: "power3.inOut" }), t); };
  B.voa = function (e, x, y, t, d, o) { d = d || 0.5; var alto = Math.min(e.cy, y) - ((o && o.arco) || 70); tl.to(e, { x: x - e.cx, duration: d, ease: "power1.inOut" }, t); tl.to(e, { y: alto - e.cy, duration: d / 2, ease: "power2.out" }, t); tl.to(e, { y: y - e.cy, duration: d / 2, ease: "power2.in" }, t + d / 2); if (!o || o.som !== false) B.som("moeda", t + d, 0.8); };
  B.gira = function (e, t, d, voltas) { tl.to(e, { rotation: "+=" + (voltas || 1) * 360, duration: d || 1, ease: "none" }, t); };
  B.anda = function (e, x, y, t, d, n) { // vai pulando até um ponto
    var x0 = e.px == null ? e.cx : e.px, y0 = e.py == null ? e.cy : e.py, i; n = n || 4; for (i = 1; i <= n; i++) B.voa(e, x0 + ((x - x0) * i) / n, y0 + ((y - y0) * i) / n, t + ((i - 1) * d) / n, d / n, { arco: 60, som: false }); e.px = x; e.py = y;
  };
  B.pulo = function (e, t, h, o) { tl.to(e, { y: "-=" + (h || 60), duration: 0.16, ease: "power2.out" }, t); tl.to(e, { y: "+=" + (h || 60), duration: 0.16, ease: "power2.in" }, t + 0.16); if (!o || o.som !== false) B.som("tique", t + 0.32, 0.6); };
  B.treme = function (e, t, o) { tl.to(e, { x: "+=12", duration: 0.05, yoyo: true, repeat: 5, ease: "sine.inOut" }, t); if (!o || o.som !== false) B.som("impacto", t, 0.45); };
  B.pulsa = function (e, t) { tl.fromTo(e, { scale: 1.14 }, { scale: 1, duration: 0.4, ease: "back.out(3)", immediateRender: false }, t); };
  B.flutua = function (e, t, d) { var n = Math.max(1, Math.round((d || 3) / 1.2)); if (n % 2 === 0) n++; tl.to(e, { rotation: "+=1.6", duration: 1.2, yoyo: true, repeat: n, ease: "sine.inOut" }, t); };
  B.vira = function (a, b, t) { gsap.set(b, { opacity: 0 }); tl.to(a, { scaleX: 0, duration: 0.16, ease: "power2.in" }, t); tl.set(a, { opacity: 0 }, t + 0.16); tl.set(b, { opacity: 1 }, t + 0.16); tl.fromTo(b, { scaleX: 0 }, { scaleX: 1, duration: 0.4, ease: "back.out(2.2)", immediateRender: false }, t + 0.16); B.som("pop", t + 0.16); };
  B.faisca = function (x, y, t, o) { if (!o || o.som !== false) B.som("pop", t, 0.9); for (var k = 0; k < 10; k++) { var a = (k / 10) * Math.PI * 2, s = B.caixa(x, y, 34, 34, junta(o, { estilo: "border-radius:50%;z-index:20;background:" + (k % 2 ? V : "#fff") })); gsap.set(s, { opacity: 0 }); tl.fromTo(s, { opacity: 1, x: 0, y: 0, scale: 1 }, { opacity: 0, x: Math.cos(a) * 430, y: Math.sin(a) * 330, scale: 0.2, duration: 0.7, ease: "power2.out", immediateRender: false }, t); } };
  B.troca = function (a, b, t) { tl.to(a, { y: -H, duration: 0.5, ease: "expo.inOut" }, t); tl.fromTo(b, { y: H }, { y: 0, duration: 0.5, ease: "expo.inOut" }, t); tl.set(a, { opacity: 0 }, t + 0.55); };
  B.enfase = function (texto, t, ate, o) { o = o || {}; var e = B.texto(texto, o.x || W / 2, o.y || H * 0.84, o.tam || Math.min(190, (W * 1.25) / texto.length), { cor: o.cor || "destaque", estilo: "z-index:60;letter-spacing:var(--aperto);white-space:nowrap;text-shadow:var(--sombra-texto);color:" + V, em: doc.getElementById("frente") }); gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t); tl.fromTo(e, { scale: 1.7 }, { scale: 1, duration: 0.16, ease: "power4.out", immediateRender: false }, t); if (ate) tl.set(e, { opacity: 0 }, ate); B.som("impacto", t, 1); return e; };

  B.impacto = function (texto, t, o) { // palavra gigante que bate no meio da tela e vai embora; o resto escurece por um instante
    o = o || {}; var d = o.dur || 0.95, y = o.y || H * 0.44, f = doc.getElementById("frente"), tam = o.tam || Math.min(H * 0.3, (W * 1.36) / Math.max(4, texto.length));
    var v = B.caixa(W / 2, H / 2, W, H, { em: f, estilo: "background:rgba(0,0,0,.66);opacity:0" }), e = B.caixa(W / 2, y, W, tam * 1.3, { em: f, texto: texto, tam: tam, estilo: "opacity:0;letter-spacing:-.03em;white-space:nowrap;text-shadow:0 14px 50px rgba(0,0,0,.9);color:" + (o.cor === "destaque" ? V : o.cor === "segunda" ? S : "#fff") });
    tl.to(v, { opacity: 1, duration: 0.08 }, t); tl.to(v, { opacity: 0, duration: 0.16 }, t + d - 0.14);
    tl.set(e, { opacity: 1 }, t); tl.fromTo(e, { scale: 1.9 }, { scale: 1, duration: 0.14, ease: "power4.out", immediateRender: false }, t); tl.to(e, { scale: 1.06, duration: d - 0.3, ease: "none" }, t + 0.14); tl.to(e, { scale: 1.25, opacity: 0, duration: 0.14, ease: "power2.in" }, t + d - 0.14);
    B.som("impacto", t, o.vol == null ? 0.6 : o.vol); (B.impactos = B.impactos || []).push(t); return e;
  };

  B.titulo = function (cima, baixo, o) { // título fixo no alto do Short: duas faixas, a de cima na cor do canal
    o = o || {}; B.temTitulo = true; var g = doc.getElementById("fixo"), y = o.y || H * 0.115, lim = W * 0.84, t1 = Math.min(92, (lim * 1.42) / Math.max(5, cima.length)), t2 = baixo ? Math.min(118, (lim * 1.42) / Math.max(5, baixo.length)) : 0;
    function faixa(txt, yy, tam, fundo, cor, giro) { var w = Math.min(W - 60, txt.length * tam * 0.665 + tam * 0.8), e = B.caixa(W / 2, yy, w, tam * 1.28, { em: g, texto: txt, tam: tam, estilo: "letter-spacing:var(--aperto);white-space:nowrap;border:var(--traco);border-radius:calc(" + tam * 0.12 + "px*var(--curva));background:" + fundo + ";color:" + cor }); gsap.set(e, { rotation: giro }); return e; }
    var a = faixa(cima, y, t1, V, "var(--sobre-destaque)", -1.4), b = baixo ? faixa(baixo, y + t1 * 0.62 + t2 * 0.66, t2, "var(--faixa)", "var(--sobre-faixa)", -1.4) : null; return [a, b];
  };

  B.painel = function (t0, t1) { // no Short em caixa: a animação entra no lugar da pessoa, de t0 a t1. Devolve o grupo; as posições são de 0 a 1000 (largura) e 0 a 960 (altura)
    var c = C.eu0; if (!c || !c.r) throw new Error("o B.painel é só do Short no layout caixa"); if (!(t1 > t0)) throw new Error("o B.painel precisa de um fim depois do começo");
    var e = B.caixa(c.x + c.w / 2, c.y + c.h / 2, c.w, c.h, { em: doc.getElementById("fixo"), estilo: "overflow:hidden;border-radius:" + c.r + "px;border:" + c.b + "px solid " + V + ";background:var(--papel);opacity:0" });
    var g = doc.createElement("div"); g.className = "g"; e.appendChild(g); tl.set(e, { opacity: 1 }, t0); tl.fromTo(g, { y: 90 }, { y: 0, duration: 0.3, ease: "expo.out" }, t0); tl.set(e, { opacity: 0 }, t1); return g;
  };

  // ---------- a pessoa (só quando a cena tem o vídeo dela) ----------
  var eu = C.video ? doc.getElementById("eu") : null, e0 = C.eu0 || { x: 0, y: 0, w: W, h: H }; if (eu) gsap.set(eu, { x: e0.x, y: e0.y });
  B.encolhe = function (t, o) { // o.forma "quadro" (em pé) ou "circulo"; x, y = centro
    if (!eu) throw new Error("esta cena não tem a pessoa na tela (é só voz)"); o = o || {};
    var ci = o.forma === "circulo", w = o.w || (ci ? 540 : 600), h = o.h || (ci ? w : 750), x = o.x || (H > W ? W / 2 : W * 0.8), y = o.y || (H > W ? H * 0.6 : H / 2), esc = Math.max(w / W, h / H), lw = W * esc, lh = H * esc;
    var px = lw > w + 1 ? ((C.rosto[0] * lw - w / 2) / (lw - w)) * 100 : 50, py = lh > h + 1 ? ((C.rosto[1] * lh - h / 2) / (lh - h)) * 100 : 50; px = Math.max(0, Math.min(100, px)); py = Math.max(0, Math.min(100, py));
    eu.querySelector("video").style.objectPosition = px.toFixed(1) + "% " + py.toFixed(1) + "%";
    tl.to(eu, { x: x - w / 2, y: y - h / 2, width: w, height: h, borderRadius: ci ? w / 2 : 44, borderWidth: 6, duration: 0.75, ease: "expo.inOut" }, t);
    tl.to(eu, { boxShadow: "0 40px 90px rgba(0,0,0,.6)", duration: 0.01 }, t + 0.3);
  };
  B.cresce = function (t) { if (!eu) throw new Error("esta cena não tem a pessoa na tela (é só voz)"); tl.to(eu, { x: e0.x, y: e0.y, width: e0.w, height: e0.h, borderRadius: e0.r || 0, borderWidth: e0.b || 0, duration: 0.7, ease: "expo.inOut" }, t); B.voltou = t + 0.7; };

  // fundo vivo; num vídeo em partes, uma parte vai e a outra volta, pra emenda não pular
  var ida = !(C.parte && C.parte % 2 === 0), P = function (x, y) { return ida ? [{ x: 0, y: 0 }, { x: x, y: y }] : [{ x: x, y: y }, { x: 0, y: 0 }]; }, f = P(-48, -48), f1 = P(180, 140), f2 = P(-220, -150);
  f[1].duration = f1[1].duration = f2[1].duration = C.dur; f[1].ease = "none"; f1[1].ease = f2[1].ease = "sine.inOut";
  tl.fromTo("#pts", f[0], f[1], 0); tl.fromTo("#l1", f1[0], f1[1], 0); tl.fromTo("#l2", f2[0], f2[1], 0);
  // entre uma parte e outra, o desenho sobe e o próximo entra por baixo, como no B.troca
  if (C.parte > 1) tl.fromTo("#palco", { y: H }, { y: 0, duration: 0.35, ease: "expo.out" }, 0);
  if (C.parte && C.parte < C.de_partes) tl.to("#palco", { y: -H, duration: 0.3, ease: "expo.in" }, C.dur - 0.3);
  return B;
}

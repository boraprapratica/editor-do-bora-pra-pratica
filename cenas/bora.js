// Peças e movimentos das cenas do Bora. Todas as posições são do CENTRO da peça, em pixels da tela (W x H).
// Os tempos são em segundos desde o começo da cena. Código da skill (MIT).
function criarBora(C, gsap, tl, doc) {
  var B = { W: C.w, H: C.h, dur: C.dur, sons: [] }, W = C.w, H = C.h, seq = 0, V = "var(--destaque)", S = "var(--segunda)";
  var root = doc.getElementById("root");
  function limpa(p) { return String(p).toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]/g, ""); }

  // ---------- tempo e som ----------
  // começo da palavra falada; vez = 1 pra primeira vez que ela aparece, 2 pra segunda...
  B.em = function (palavra, vez) {
    var n = vez || 1, alvo = limpa(palavra), i;
    for (i = 0; i < C.palavras.length; i++) if (limpa(C.palavras[i].p) === alvo && --n === 0) return Math.max(0, C.palavras[i].t);
    throw new Error("a palavra '" + palavra + "'" + (vez > 1 ? " (vez " + vez + ")" : "") + " não existe na fala desta cena");
  };
  B.som = function (tipo, t, vol) { B.sons.push({ tipo: tipo, t: t, vol: vol == null ? 1 : vol }); };

  // ---------- base ----------
  B.grupo = function () { var e = doc.createElement("div"); e.className = "g"; doc.getElementById("palco").appendChild(e); return e; };
  var palco = B.palco = doc.getElementById("palco");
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
  function cor(n) { return { destaque: [V, "var(--destaque2)"], segunda: [S, "var(--segunda2)"], cinza: ["#77777D", "#3A3A3F"], claro: ["#FFFFFF", "#C4C4CC"], escuro: ["#4E4E54", "#232326"] }[n || "destaque"] || [n, n]; }
  function fundoCor(n) { var c = cor(n); return "linear-gradient(140deg," + c[0] + "," + c[1] + ")"; }
  function sobre(n) { return n === "claro" ? "#111" : n === "segunda" ? "var(--sobre-segunda)" : !n || n === "destaque" ? "var(--sobre-destaque)" : "#fff"; }

  // ---------- peças ----------
  B.cartao = function (x, y, w, h, o) { // cartão de vidro; o.titulo em cima
    o = o || {}; var e = B.caixa(x, y, w, h, junta(o, { classe: "vidro" }));
    var tt = o.titulo ? o.tamTitulo || Math.min(72, Math.max(36, w * 0.08), ((w - 40) * 1.45) / o.titulo.length) : 0; if (tt) B.caixa(w / 2, o.yTitulo || 22 + tt * 0.85, w - 30, tt * 1.6, { em: e, texto: o.titulo, tam: tt }); return e;
  };
  B.selo = function (texto, x, y, o) { // plaquinha colorida
    o = o || {}; var tam = o.tam || 44, w = o.w || texto.length * tam * 0.68 + tam * 1.1;
    return B.caixa(x, y, w, tam * 1.75, junta(o, { texto: texto, tam: tam, estilo: "border-radius:" + tam * 0.42 + "px;background:" + fundoCor(o.cor || "claro") + ";color:" + sobre(o.cor || "claro") + ";white-space:nowrap;box-shadow:0 14px 30px rgba(0,0,0,.45)" }));
  };
  B.texto = function (texto, x, y, tam, o) { return B.caixa(x, y, (o && o.w) || W * 0.9, tam * 1.3, junta(o, { texto: texto, tam: tam, estilo: "letter-spacing:-.025em;text-shadow:0 8px 34px rgba(0,0,0,.6);color:" + ((o && o.cor === "destaque" && V) || (o && o.cor === "segunda" && S) || "#fff") })); };
  B.video = function (x, y, w, o) { // um vídeo (retângulo com play); o.pe = em pé, como um Short
    o = o || {}; var h = w * (o.pe ? 1.6 : 0.58), ic = o.pe ? w * 0.42 : w * 0.24, e = B.caixa(x, y, w, h, junta(o, { estilo: "border-radius:" + w * 0.06 + "px;background:" + fundoCor(o.cor) + ";border:" + Math.max(3, w * 0.008) + "px solid rgba(255,255,255,.8);box-shadow:0 22px 50px rgba(0,0,0,.5)" }));
    B.svg(w / 2 - 4, h / 2 - 4, ic, ic, "0 0 100 100", '<circle cx="50" cy="50" r="46" fill="rgba(0,0,0,.35)"/><path d="M40 28l34 22-34 22z" fill="#fff"/>', { em: e }); return e;
  };
  B.moeda = function (x, y, w, o) { w = w || 66; return B.caixa(x, y, w, w, junta(o, { texto: (o && o.texto) || "$", tam: w * 0.5, estilo: "border-radius:50%;background:" + fundoCor((o && o.cor) || "segunda") + ";color:" + sobre((o && o.cor) || "segunda") + ";border:3px solid rgba(255,255,255,.8);box-shadow:0 8px 18px rgba(0,0,0,.45)" })); };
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
  B.barreira = function (x, y, w, o) { return B.caixa(x, y, w, 70, junta(o, { estilo: "border-radius:35px;border:3px solid rgba(255,255,255,.3);background:repeating-linear-gradient(120deg," + V + " 0 50px,#fff 50px 100px);box-shadow:0 20px 40px rgba(0,0,0,.5)" })); };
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
      var d = B.caixa((67 + ((n - 1) % 7) * 88) * k, (197 + Math.floor((n - 1) / 7) * 110) * k, 78 * k, 78 * k, { em: e, texto: String(n), tam: 33 * k, estilo: "border-radius:" + 20 * k + "px;background:rgba(255,255,255,.06);color:rgba(255,255,255,.42)" });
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
    var g = B.svg(w / 2, h / 2, w, h, "0 0 " + w + " " + h, '<path d="M40 ' + (h - 40) + "H" + (w - 40) + '" stroke="rgba(255,255,255,.2)" stroke-width="4"/><path class="l" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1" d="M' + p.join("L") + '" style="stroke:' + cor(o.cor)[0] + '" stroke-width="12" stroke-linecap="round" stroke-linejoin="round"/>', { em: e });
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
    if (!I[nome]) throw new Error("não existe o ícone '" + nome + "'. Existem: " + Object.keys(I).join(", ")); var c = cor(o && o.cor)[0], miolo = o && o.cor === "claro" && I[nome].indexOf(" A/>") > 0 ? "#151519" : "#fff"; // ícone claro: o desenho de dentro fica escuro
    return B.svg(x, y, w, w, "0 0 100 100", I[nome].replace(/ A\/>/g, ' style="fill:' + c + '"/>').replace(/ Z\/>/g, ' fill="' + miolo + '"/>').replace(/ T\/>/g, ' stroke="' + miolo + '" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>').replace(/COR/g, c), o);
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
  B.pulo = function (e, t, h) { tl.to(e, { y: "-=" + (h || 60), duration: 0.16, ease: "power2.out" }, t); tl.to(e, { y: "+=" + (h || 60), duration: 0.16, ease: "power2.in" }, t + 0.16); };
  B.treme = function (e, t) { tl.to(e, { x: "+=12", duration: 0.05, yoyo: true, repeat: 5, ease: "sine.inOut" }, t); };
  B.pulsa = function (e, t) { tl.fromTo(e, { scale: 1.14 }, { scale: 1, duration: 0.4, ease: "back.out(3)", immediateRender: false }, t); };
  B.flutua = function (e, t, d) { var n = Math.max(1, Math.round((d || 3) / 1.2)); if (n % 2 === 0) n++; tl.to(e, { rotation: "+=1.6", duration: 1.2, yoyo: true, repeat: n, ease: "sine.inOut" }, t); };
  B.vira = function (a, b, t) { gsap.set(b, { opacity: 0 }); tl.to(a, { scaleX: 0, duration: 0.16, ease: "power2.in" }, t); tl.set(a, { opacity: 0 }, t + 0.16); tl.set(b, { opacity: 1 }, t + 0.16); tl.fromTo(b, { scaleX: 0 }, { scaleX: 1, duration: 0.4, ease: "back.out(2.2)", immediateRender: false }, t + 0.16); B.som("pop", t + 0.16); };
  B.faisca = function (x, y, t, o) { for (var k = 0; k < 10; k++) { var a = (k / 10) * Math.PI * 2, s = B.caixa(x, y, 34, 34, junta(o, { estilo: "border-radius:50%;z-index:20;background:" + (k % 2 ? V : "#fff") })); gsap.set(s, { opacity: 0 }); tl.fromTo(s, { opacity: 1, x: 0, y: 0, scale: 1 }, { opacity: 0, x: Math.cos(a) * 430, y: Math.sin(a) * 330, scale: 0.2, duration: 0.7, ease: "power2.out", immediateRender: false }, t); } };
  B.troca = function (a, b, t) { tl.to(a, { y: -H, duration: 0.5, ease: "expo.inOut" }, t); tl.fromTo(b, { y: H }, { y: 0, duration: 0.5, ease: "expo.inOut" }, t); tl.set(a, { opacity: 0 }, t + 0.55); };
  B.enfase = function (texto, t, ate, o) { o = o || {}; var e = B.texto(texto, o.x || W / 2, o.y || H * 0.84, o.tam || Math.min(190, (W * 1.25) / texto.length), { cor: o.cor || "destaque", estilo: "z-index:60;letter-spacing:-.025em;white-space:nowrap;text-shadow:0 10px 40px rgba(0,0,0,.8);color:" + V, em: doc.getElementById("frente") }); gsap.set(e, { opacity: 0 }); tl.set(e, { opacity: 1 }, t); tl.fromTo(e, { scale: 1.7 }, { scale: 1, duration: 0.16, ease: "power4.out", immediateRender: false }, t); if (ate) tl.set(e, { opacity: 0 }, ate); B.som("impacto", t, 1); return e; };

  // ---------- a pessoa (só quando a cena tem o vídeo dela) ----------
  var eu = C.video ? doc.getElementById("eu") : null;
  B.encolhe = function (t, o) { // o.forma "quadro" (em pé) ou "circulo"; x, y = centro
    if (!eu) throw new Error("esta cena não tem a pessoa na tela (é só voz)"); o = o || {};
    var ci = o.forma === "circulo", w = o.w || (ci ? 540 : 600), h = o.h || (ci ? w : 750), x = o.x || W * 0.8, y = o.y || H / 2, esc = Math.max(w / W, h / H), lw = W * esc, lh = H * esc;
    var px = lw > w + 1 ? ((C.rosto[0] * lw - w / 2) / (lw - w)) * 100 : 50, py = lh > h + 1 ? ((C.rosto[1] * lh - h / 2) / (lh - h)) * 100 : 50; px = Math.max(0, Math.min(100, px)); py = Math.max(0, Math.min(100, py));
    eu.querySelector("video").style.objectPosition = px.toFixed(1) + "% " + py.toFixed(1) + "%";
    tl.to(eu, { x: x - w / 2, y: y - h / 2, width: w, height: h, borderRadius: ci ? w / 2 : 44, borderWidth: 6, duration: 0.75, ease: "expo.inOut" }, t);
    tl.to(eu, { boxShadow: "0 40px 90px rgba(0,0,0,.6)", duration: 0.01 }, t + 0.3);
  };
  B.cresce = function (t) { if (!eu) throw new Error("esta cena não tem a pessoa na tela (é só voz)"); tl.to(eu, { x: 0, y: 0, width: W, height: H, borderRadius: 0, borderWidth: 0, duration: 0.7, ease: "expo.inOut" }, t); B.voltou = t + 0.7; };

  // fundo vivo
  tl.fromTo("#pts", { x: 0, y: 0 }, { x: -48, y: -48, duration: C.dur, ease: "none" }, 0);
  tl.fromTo("#l1", { x: 0, y: 0 }, { x: 180, y: 140, duration: C.dur, ease: "sine.inOut" }, 0); tl.fromTo("#l2", { x: 0, y: 0 }, { x: -220, y: -150, duration: C.dur, ease: "sine.inOut" }, 0);
  return B;
}

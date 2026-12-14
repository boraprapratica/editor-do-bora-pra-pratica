function desenhar(B, W, H) {
  var i, frente = B.grupo(), a = B.grupo(), b = B.grupo(), c = B.grupo(), d = B.grupo(), e = B.grupo(), tudo = B.grupo();
  // a animação sobe e encolhe um pouco: sobra uma faixa livre pra legenda, perto de y = 1500
  tudo.style.cssText += ";transform-origin:540px 470px;transform:scale(.84)"; [a, b, c, d, e].forEach(function (g) { tudo.appendChild(g); });
  var hl = B.imagem("headline.png", 540, 262, 780, { em: frente }); frente.style.zIndex = 30;
  function publico(g, y, k) { return ["claro", "destaque", "cinza"].map(function (cor, n) { return B.pessoa(290 + n * 250, y, k, { cor: cor, em: g }); }); }

  // 1. varios videos da hora, mas o YouTube nao entrega: a barreira desce
  var pub = publico(a, 560, 130), eu = B.personagem(540, 1360, 380, { em: a }), vids = [];
  for (i = 0; i < 5; i++) { var v = B.video(540 + (i - 2) * 165, 1050 + Math.abs(i - 2) * 34, 200, { em: a }); vids.push(v); B.surge(v, B.em("varios") + i * 0.11, { giro: (i - 2) * 14, vol: 0.7 }); B.pulo(v, B.em("postar") + i * 0.05, 40); }
  var gate = B.barreira(540, 730, 860, { em: a }); B.bate(gate, B.em("youtube"), { vol: 0.5 });
  vids.forEach(function (v, n) { var t = B.em("entregando") + n * 0.04; B.move(v, 540 + (n - 2) * 165, 850, t, 0.2); B.sai(v, t + 0.22, "baixo", { giro: (n - 2) * 50, dur: 0.7 }); });
  B.treme(gate, B.em("entregando") + 0.22); B.humor(eu, "triste", B.em("entregando") + 0.3);
  var selo = B.selo("NOVO", 700, 1175, { tam: 54, em: a }); B.bate(selo, B.em("novo"), { fica: 9 });

  // 2. ele esta certo: chega o seguranca
  pub.forEach(function (p) { B.sai(p, 5.35, "cima", { dur: 0.35 }); }); B.sai(gate, 5.35, "cima", { dur: 0.35 });
  var seg = B.seguranca(540, 800, 560, { em: a }); B.entra(seg, B.em("nao", 2), "cima", { dur: 0.5 });
  B.treme(seg, B.em("certo")); B.pulsa(selo, B.em("novo", 2));

  // 3. o cinema
  B.troca(a, b, 7.95);
  var tela = B.caixa(540, 610, 820, 260, { em: b, estilo: "border-radius:26px;background:linear-gradient(160deg,#fff,#DCDCE2);box-shadow:0 0 130px rgba(255,255,255,.35)" });
  B.icone("play", 410, 130, 140, { em: tela });
  var foco = B.caixa(540, 940, 1030, 360, { em: b, estilo: "border-radius:50px;border:6px solid #fff;background:rgba(255,255,255,.10);opacity:0" });
  var xs = [165, 415, 665, 915], vet = [], assento = "border-radius:46px 46px 24px 24px;background:linear-gradient(180deg,#3D3D42,#1E1E21);box-shadow:0 18px 34px rgba(0,0,0,.5)";
  xs.forEach(function (x, n) { B.caixa(x, 960, 226, 230, { em: b, estilo: assento }); vet.push(B.personagem(x, 890, 190, { velho: true, cor: n % 2 ? "escuro" : "cinza", em: b })); B.caixa(x, 1035, 226, 110, { em: b, estilo: assento }); });
  [1270, 1520].forEach(function (y, n) { xs.forEach(function (x) { B.caixa(x, y, 226, 200, { em: b, estilo: assento + ";opacity:" + (n ? 0.3 : 0.5) }); }); });
  var novo = B.grupo(); b.appendChild(novo); var nb = B.personagem(540, 1500, 220, { em: novo }), ns = B.selo("NOVO", 650, 1400, { tam: 32, em: novo });
  B.entra(nb, B.em("voce", 4), "esquerda", { dur: 0.45, giro: 0 }); B.entra(ns, B.em("voce", 4), "esquerda", { dur: 0.45, giro: 0 });
  B.pulo(novo, B.em("chegar"), 50); B.desloca(novo, 0, -120, B.em("sentar"), 0.35); B.desloca(novo, 0, -285, B.em("primeira") - 0.35, 0.35);
  B.aparece(foco, B.em("primeira")); B.pulo(nb, B.em("fila"), 45);
  vet.forEach(function (p, n) { B.pulo(p, B.em("caras") + n * 0.13, 46); var s = B.selo("5 ANOS", xs[n], 1040, { tam: 38, em: b }); B.surge(s, B.em("cinco") + n * 0.07); });
  B.humor(nb, "triste", B.em("caras")); B.desloca(novo, 0, 60, B.em("anos"), 0.5);

  // 4. os primeiros videos travam
  B.troca(b, c, 14.5);
  publico(c, 560, 130); var eu2 = B.personagem(540, 1400, 340, { em: c }), tres = [], selo2 = B.selo("NOVO", 690, 1240, { tam: 50, em: c });
  [230, 540, 850].forEach(function (x, n) { var g = B.grupo(); c.appendChild(g); var bom = B.video(x, 1060, 260, { em: g }), ruim = B.video(x, 1060, 260, { cor: "cinza", em: g }); tres.push(g); B.surge(bom, B.em("videos", 2) + n * 0.12); B.desloca(g, 0, -120 - n * 25, B.em("entregar") + n * 0.05, 0.6); B.vira(bom, ruim, B.em("travar") + n * 0.1); });
  var gate2 = B.barreira(540, 740, 860, { em: c }); B.bate(gate2, B.em("travar"), { vol: 0.8 }); tres.forEach(function (g) { B.treme(g, B.em("travar") + 0.2); });
  B.humor(eu2, "triste", B.em("travar")); B.pulsa(selo2, B.em("novo", 3)); B.pulo(eu2, B.em("novo", 3), 30);

  // 5. 30 dias
  B.troca(c, d, 19.1);
  var cal = B.cartao(540, 840, 620, 620, { em: d }); B.caixa(308, 68, 616, 140, { em: cal, estilo: "border-radius:30px 30px 0 0;background:linear-gradient(100deg,var(--destaque),var(--destaque2))" });
  [170, 450].forEach(function (x) { B.caixa(x, 0, 26, 92, { em: cal, estilo: "border-radius:14px;background:#eee;box-shadow:0 6px 12px rgba(0,0,0,.5)" }); });
  B.contador(308, 375, 320, 1, 30, 19.62, B.em("30"), { em: cal, w: 600, desdeInicio: true }); B.som("impacto", B.em("30"), 0.9); B.treme(cal, B.em("30") + 0.16);
  var dias = B.enfase("DIAS", B.em("dias"), B.em("assim") + 0.3, { y: 1270, tam: 200, cor: "claro" }); dias.style.color = "#fff";
  B.move(cal, 540, 590, B.em("que", 5), 0.5); B.tamanho(cal, 0.4, B.em("que", 5), 0.5);
  var eu3 = B.personagem(540, 1150, 400, { em: d }); B.entra(eu3, B.em("postou"), "baixo", { giro: 0 }); B.pulsa(eu3, B.em("canal", 3));
  [[-360, -330], [360, -330], [-390, 30], [390, 30], [-330, 330], [330, 330]].forEach(function (q, n) { var v = B.video(540 + q[0], 1150 + q[1], 210, { em: d }); v.style.zIndex = -1; B.surge(v, B.em("entregando", 2) + n * 0.05, { vol: 0.6 }); B.pulo(v, B.em("entregar", 2) + n * 0.04, 50); });
  B.pulo(eu3, B.em("entregar", 2), 80);

  // 6. volta no video, so se ele for bom: nao listado, privado, refaz e posta
  B.troca(d, e, 27.25);
  var pub3 = publico(e, 545, 120), gate3 = B.barreira(540, 690, 860, { em: e });
  var carta = B.grupo(); e.appendChild(carta); var ruim = B.video(540, 980, 660, { cor: "cinza", em: carta }), bom = B.video(540, 980, 660, { em: carta });
  B.vira(ruim, bom, B.em("refaz")); B.pulsa(ruim, B.em("naquele", 2)); B.faisca(540, 980, B.em("refaz") + 0.18, { em: e });
  var s1 = B.selo("SÓ SE O VÍDEO FOR BOM", 540, 1265, { tam: 66, em: e }), s2 = B.selo("BOAS MÉTRICAS, MAS TRAVOU", 540, 1395, { tam: 52, cor: "destaque", em: e });
  B.surge(s1, 27.85); B.surge(s2, 28.5); B.some(s1, 30.75); B.some(s2, 30.75);
  var nl = B.selo("NÃO LISTADO", 540, 800, { tam: 52, em: e }); B.bate(nl, B.em("nao", 4), { fica: -4 }); B.some(nl, 31.1);
  var cad = B.cadeado(540, 975, 250, { em: e }); B.bate(cad, B.em("priva")); B.sai(cad, B.em("refaz") - 0.25, "baixo", { giro: 60 });
  var rf = B.selo("REFAZ, NÃO REPOSTA", 540, 1285, { tam: 70, em: e }); B.surge(rf, B.em("aquele") + 0.1); B.some(rf, 35.2);
  B.pulsa(bom, B.em("entende"));
  B.sai(gate3, B.em("posta") - 0.15, "esquerda", { dur: 0.25 }); B.desloca(carta, 0, -130, B.em("posta"), 0.45); B.som("pop", B.em("posta"), 1);
  pub3.forEach(function (p, n) { B.pulo(p, B.em("posta") + 0.2 + n * 0.07, 60); B.pulo(p, B.em("novo", 4) + 0.05 + n * 0.05, 40); });
  var eu4 = B.personagem(540, 1370, 300, { em: e }); B.entra(eu4, B.em("posta"), "baixo", { dur: 0.4, giro: 0 });
}

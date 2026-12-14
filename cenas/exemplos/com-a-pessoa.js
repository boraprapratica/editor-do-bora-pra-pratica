// Fala: "E isso daqui tá escrito no próprio YouTube. Então, o YouTube também poderá reter ganhos e reembolsar
// anunciantes ou espectadores por compras, quando necessário e possível. Isso é o que tá escrito."
// A ideia: o dinheiro cai no cartão da pessoa, o cadeado prende, e ele vai embora pra dois lugares.
function desenhar(B, W, H) {
  var t = B.em("youtube", 2), i;
  B.encolhe(t, { forma: "circulo", x: 1570 });

  // 1. o dinheiro está com a pessoa
  var ganhos = B.cartao(310, 540, 440, 460, { titulo: "SEUS GANHOS", tamTitulo: 40 });
  B.caixa(220, 271, 380, 318, { em: ganhos, estilo: "border-radius:24px;background:rgba(0,0,0,.34);border:2px solid rgba(255,255,255,.08)" });
  B.entra(ganhos, t + 0.15, "esquerda", { fica: -1 });
  var fio1 = B.fio(545, 480, 785, 320, B.em("anunciantes") + 0.03), fio2 = B.fio(545, 600, 785, 760, B.em("espectadores") + 0.03, { cor: "segunda" });
  var a1 = B.cartao(1000, 320, 400, 320), a2 = B.cartao(1000, 760, 400, 320);
  B.icone("megafone", 200, 86, 140, { em: a1 }); B.caixa(200, 280, 380, 50, { em: a1, texto: "ANUNCIANTES", tam: 38 });
  B.icone("pessoas", 200, 86, 140, { em: a2, cor: "segunda" }); B.caixa(200, 280, 380, 50, { em: a2, texto: "ESPECTADORES", tam: 38 });
  var moedas = [];
  for (i = 0; i < 9; i++) {
    var m = B.moeda(183 + (i % 3) * 128, 477 + Math.floor(i / 3) * 98, 66);
    B.entra(m, t + 0.42 + i * 0.035, "cima", { dur: 0.42, giro: 0 }); moedas.push(m);
  }

  // 2. "reter": o cadeado bate e o cartão sente
  var cad = B.cadeado(310, 575, 220);
  B.bate(cad, B.em("reter")); B.treme(ganhos, B.em("reter") + 0.15);

  // 3. "reembolsar": o cadeado vai pro canto e o dinheiro sai
  B.move(cad, 515, 325, B.em("reembolsar"), 0.45); B.tamanho(cad, 0.5, B.em("reembolsar"), 0.45);
  B.surge(a1, B.em("anunciantes")); B.surge(a2, B.em("espectadores"));
  [2, 1, 5, 4, 0].forEach(function (k, n) { B.voa(moedas[k], 858 + n * 71, 353, B.em("anunciantes") + 0.25 + n * 0.12, 0.55); });
  [8, 7, 6, 3].forEach(function (k, n) { B.voa(moedas[k], 894 + n * 71, 793, B.em("espectadores") + 0.25 + n * 0.12, 0.55); });

  // 4. o cartão vazio treme, e a pessoa volta
  B.treme(ganhos, B.em("necessario"));
  B.cresce(B.em("isso", 2));
}

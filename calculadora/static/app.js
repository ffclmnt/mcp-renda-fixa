"use strict";

const BRL = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const BRL0 = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 });
const QTD = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 6 });
const NUM = (casas) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas });
const NS = "http://www.w3.org/2000/svg";
const $ = (id) => document.getElementById(id);

const COM_VNA = { "NTN-B": "NTN-B", "NTN-B-PRINCIPAL": "NTN-B", "LFT": "LFT" };
let dados = null;
let titulos = [];
let atual = null; // título escolhido na lista (taxas de compra e venda)
let sequencia = 0;
let temporizador = null;

function lerNumero(texto) {
  let t = String(texto).trim().replace(/\s/g, "");
  if (!t) return null;
  if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
  const n = Number(t);
  return Number.isFinite(n) ? n : NaN;
}

function dataBR(iso) {
  const [a, m, d] = iso.split("-");
  return `${d}/${m}/${a}`;
}

function pct(decimal, casas = 2) {
  return NUM(casas).format(decimal * 100) + "%";
}

function textoNumero(n, casas) {
  return NUM(casas).format(n).replace(/\./g, "");
}

function nomeCurto(nome) {
  return nome.replace(/^Tesouro /, "").replace("com Juros Semestrais", "c/ juros");
}

function faixaChoque(tipo) {
  return tipo === "LFT" ? 0.5 : 3;
}

function ajustarRotulos() {
  const lft = $("tipo").value === "LFT";
  document.querySelector('label[for="taxa"]').textContent = lft ? "Ágio sobre a Selic (% ao ano)" : "Taxa de mercado (% ao ano)";
  $("rotulo-compra").textContent = lft ? "Ágio que você pagou (% ao ano)" : "Taxa que você pagou (% ao ano)";
  $("nota-taxa").hidden = !lft;
}

function ajustarChoque() {
  const faixa = faixaChoque($("tipo").value);
  const c = $("choque");
  c.min = -faixa;
  c.max = faixa;
  c.step = faixa / 12;
  if (Math.abs(Number(c.value)) > faixa) c.value = 0;
  $("choque-valor").textContent = NUM(2).format(Number(c.value)) + " p.p.";
}

function atualizarCampoVna() {
  const chave = COM_VNA[$("tipo").value];
  $("campo-vna").hidden = !chave;
  if (!chave) return;
  const item = dados && dados.vna && dados.vna.titulos[chave];
  if (item) {
    $("vna").value = textoNumero(item.vna, 6);
    const aviso = dados.vna.dias_de_defasagem > 3 ? ` Arquivo com ${dados.vna.dias_de_defasagem} dias: baixe o do dia.` : "";
    $("nota-vna").textContent = `ANBIMA, referência ${dataBR(dados.vna.data_referencia)}${chave === "NTN-B" ? " (projeção)" : ""}.${aviso}`;
  } else {
    $("nota-vna").textContent = "Arquivo de VNA não encontrado: digite o valor.";
  }
}

function escolherTitulo() {
  const i = $("titulo").value;
  atual = i === "" ? null : titulos[Number(i)];
  if (atual) {
    $("tipo").value = atual.tipo_calculadora;
    $("vencimento").value = atual.vencimento;
    $("taxa").value = textoNumero(atual.taxa_venda_aa * 100, 2);
  }
  $("taxa-compra").value = "";
  $("usar-venda").hidden = !atual;
  $("usar-compra").hidden = !atual;
  if (atual) {
    $("usar-venda").textContent = `Venda ${pct(atual.taxa_venda_aa)}`;
    $("usar-compra").textContent = `Compra ${pct(atual.taxa_compra_aa)}`;
  }
  $("choque").value = 0;
  ajustarRotulos();
  ajustarChoque();
  atualizarCampoVna();
  calcular();
}

function usarTaxa(chave) {
  if (!atual) return;
  const v = atual[chave];
  if (v == null) return;
  $("taxa").value = textoNumero(v * 100, 2);
  calcular();
}

function agendar() {
  clearTimeout(temporizador);
  temporizador = setTimeout(calcular, 250);
}

function mostrarErro(msg) {
  $("erro").hidden = !msg;
  $("erro").textContent = msg || "";
  if (msg) $("resultado").hidden = true;
}

async function calcular() {
  const minha = ++sequencia;
  const taxa = lerNumero($("taxa").value);
  const compra = lerNumero($("taxa-compra").value);
  const qtd = lerNumero($("quantidade").value);
  const vna = lerNumero($("vna").value);
  if (!$("vencimento").value) return mostrarErro("Escolha o vencimento.");
  if (taxa === null || Number.isNaN(taxa)) return mostrarErro("Digite a taxa de mercado, por exemplo 13,84.");
  if (Number.isNaN(compra) || Number.isNaN(qtd) || Number.isNaN(vna)) return mostrarErro("Há um número inválido nos campos.");
  const corpo = {
    tipo: $("tipo").value,
    data_vencimento: $("vencimento").value,
    taxa_base_aa: taxa / 100,
    choque_pp: Number($("choque").value),
    quantidade: qtd === null ? 1 : qtd,
  };
  if (compra !== null) corpo.taxa_compra_aa = compra / 100;
  if (!$("campo-vna").hidden && vna !== null) corpo.vna = vna;
  if ($("liquidacao").value) corpo.data_liquidacao = $("liquidacao").value;

  try {
    const resp = await fetch("/api/calcular", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corpo),
    });
    const json = await resp.json();
    if (minha !== sequencia) return; // chegou uma resposta mais nova
    if (!resp.ok) return mostrarErro(json.erro || "Erro no cálculo.");
    mostrarErro("");
    mostrar(json);
  } catch (e) {
    if (minha === sequencia) mostrarErro("Não consegui falar com o dashboard. Ele ainda está rodando?");
  }
}

function sinal(valor) {
  return (valor > 0 ? "+" : valor < 0 ? "−" : "") + BRL.format(Math.abs(valor));
}

function mostrar(d) {
  const r = d.resultado;
  $("resultado").hidden = false;
  $("r-total").textContent = BRL.format(r.valor_total_mercado);
  const dif = r.valor_total_mercado - d.valor_total_base;
  const rotuloTaxa = d.tipo === "LFT" ? `Selic + ${pct(d.taxa_simulada_aa)}` : `taxa ${pct(d.taxa_simulada_aa)} ao ano`;
  let sub = `${QTD.format(d.quantidade)} ${d.quantidade === 1 ? "título" : "títulos"}, ${rotuloTaxa}`;
  if (Math.abs(dif) > 0.004) sub += `. Em relação à taxa informada: ${sinal(dif)}`;
  $("r-sub").textContent = sub;
  $("r-pu").textContent = BRL.format(r.pu_mercado);

  const temMtm = r.ganho_perda_marcacao !== undefined;
  $("cartao-mtm").hidden = !temMtm;
  if (temMtm) {
    const v = r.ganho_perda_marcacao;
    const el = $("r-mtm");
    el.textContent = sinal(v);
    el.className = v > 0 ? "ganho" : v < 0 ? "perda" : "";
    $("r-mtm-sub").textContent = `${NUM(2).format(r.variacao_pct)}% sobre o valor na curva (${BRL.format(r.valor_total_curva)})`;
  }

  $("r-dur").textContent = NUM(2).format(r.duration_modificada);
  $("r-dur-sub").textContent = `1 p.p. na taxa muda o preço em cerca de ${NUM(1).format(r.duration_modificada)}%`;

  desenharGrafico(d);
  tabelaCurva(d);
  tabelaPagamentos(d);
}

function linha(tbody, celulas, classes) {
  const tr = document.createElement("tr");
  celulas.forEach((texto, i) => {
    const td = document.createElement("td");
    td.textContent = texto;
    if (classes && classes[i]) td.className = classes[i];
    tr.appendChild(td);
  });
  tbody.appendChild(tr);
}

function tabelaCurva(d) {
  const corpo = $("tabela-curva").tBodies[0];
  corpo.textContent = "";
  d.curva.forEach((p) => linha(corpo, [NUM(2).format(p.taxa_aa * 100), BRL.format(p.valor_total)], ["num", "num"]));
}

function tabelaPagamentos(d) {
  const corpo = $("tabela-pagamentos").tBodies[0];
  const rodape = $("tabela-pagamentos").tFoot;
  corpo.textContent = "";
  rodape.textContent = "";
  d.cronograma.pagamentos.forEach((p) =>
    linha(corpo, [dataBR(p.data_pagamento), p.tipo === "cupom" ? "Cupom de juros" : "Vencimento", BRL.format(p.valor_por_titulo), BRL.format(p.valor_total)], ["", "", "num", "num"])
  );
  linha(rodape, ["Total", "", BRL.format(d.cronograma.total_por_titulo), BRL.format(d.cronograma.total_geral)], ["", "", "num", "num"]);
  $("nota-cronograma").textContent = d.cronograma.observacao;
  const n = d.cronograma.pagamentos.length;
  $("resumo-pagamentos").textContent = `Pagamentos futuros (${n})`;
}

function svg(nome, atributos, texto) {
  const e = document.createElementNS(NS, nome);
  for (const [k, v] of Object.entries(atributos || {})) e.setAttribute(k, v);
  if (texto !== undefined) e.textContent = texto;
  return e;
}

function desenharGrafico(d) {
  const W = 640, H = 280, ml = 72, mr = 20, mt = 24, mb = 32;
  const raiz = $("grafico");
  raiz.textContent = "";
  $("dica").hidden = true;
  const pts = d.curva;
  const xs = pts.map((p) => p.taxa_aa * 100);
  const ys = pts.map((p) => p.valor_total);
  const xmin = Math.min(...xs), xmax = Math.max(...xs);
  let ymin = Math.min(...ys), ymax = Math.max(...ys);
  const folga = (ymax - ymin) * 0.08 || 1;
  ymin -= folga; ymax += folga;
  const X = (x) => ml + ((x - xmin) / (xmax - xmin)) * (W - ml - mr);
  const Y = (y) => mt + (1 - (y - ymin) / (ymax - ymin)) * (H - mt - mb);

  for (let i = 0; i <= 3; i++) {
    const y = ymin + ((ymax - ymin) * i) / 3;
    raiz.appendChild(svg("line", { class: "grade", x1: ml, x2: W - mr, y1: Y(y), y2: Y(y) }));
    raiz.appendChild(svg("text", { x: ml - 8, y: Y(y) + 4, "text-anchor": "end" }, BRL0.format(y)));
  }
  for (let i = 0; i <= 3; i++) {
    const x = xmin + ((xmax - xmin) * i) / 3;
    raiz.appendChild(svg("text", { x: X(x), y: H - 10, "text-anchor": i === 0 ? "start" : i === 3 ? "end" : "middle" }, NUM(2).format(x) + "%"));
  }
  raiz.appendChild(svg("path", { class: "linha", d: pts.map((p, i) => `${i ? "L" : "M"}${X(p.taxa_aa * 100).toFixed(1)},${Y(p.valor_total).toFixed(1)}`).join(" ") }));

  const r = d.resultado;
  const marcas = [];
  if (Math.abs(d.taxa_simulada_aa - d.taxa_base_aa) > 1e-9) {
    marcas.push({ x: d.taxa_base_aa * 100, y: d.valor_total_base, ref: true, rotulo: "taxa informada", abaixo: true });
  }
  if (r.valor_total_curva !== undefined && r.pu_curva !== undefined) {
    const xc = lerNumero($("taxa-compra").value);
    if (xc !== null && !Number.isNaN(xc) && xc >= xmin && xc <= xmax) {
      marcas.push({ x: xc, y: r.valor_total_curva, ref: true, rotulo: "sua compra", abaixo: true });
    }
  }
  marcas.push({ x: d.taxa_simulada_aa * 100, y: r.valor_total_mercado, ref: false, rotulo: "simulada", abaixo: false });
  marcas.forEach((m) => {
    raiz.appendChild(svg("circle", { class: m.ref ? "ponto-ref" : "ponto", cx: X(m.x), cy: Y(m.y), r: 5 }));
    raiz.appendChild(svg("text", { class: "rotulo-ponto", x: X(m.x) + 9, y: Y(m.y) - 10, "text-anchor": "start" }, m.rotulo));
  });

  const mira = svg("line", { class: "mira", y1: mt, y2: H - mb, visibility: "hidden" });
  raiz.appendChild(mira);
  const area = svg("rect", { x: ml, y: mt, width: W - ml - mr, height: H - mt - mb, fill: "transparent" });
  raiz.appendChild(area);
  const dica = $("dica");
  area.addEventListener("pointermove", (ev) => {
    const caixa = raiz.getBoundingClientRect();
    const esc = W / caixa.width;
    const px = (ev.clientX - caixa.left) * esc;
    let melhor = 0;
    pts.forEach((p, i) => { if (Math.abs(X(p.taxa_aa * 100) - px) < Math.abs(X(pts[melhor].taxa_aa * 100) - px)) melhor = i; });
    const p = pts[melhor];
    const cx = X(p.taxa_aa * 100);
    mira.setAttribute("x1", cx); mira.setAttribute("x2", cx); mira.setAttribute("visibility", "visible");
    dica.textContent = "";
    const forte = document.createElement("strong");
    forte.textContent = BRL.format(p.valor_total);
    dica.appendChild(forte);
    dica.appendChild(document.createTextNode(`taxa ${NUM(2).format(p.taxa_aa * 100)}% ao ano`));
    dica.hidden = false;
    const pai = $("grafico-caixa").getBoundingClientRect();
    const esq = caixa.left - pai.left + cx / esc + 12;
    dica.style.left = Math.min(esq, pai.width - dica.offsetWidth - 8) + "px";
    dica.style.top = (caixa.top - pai.top + mt / esc) + "px";
  });
  area.addEventListener("pointerleave", () => { mira.setAttribute("visibility", "hidden"); dica.hidden = true; });
}

async function iniciar() {
  $("liquidacao").value = "";
  try {
    const resp = await fetch("/api/dados");
    dados = await resp.json();
  } catch (e) {
    dados = { tesouro: null, erro_tesouro: "sem resposta", vna: null };
  }
  const avisos = $("avisos");
  const partes = [];
  if (dados.tesouro) {
    $("data-base").textContent = dataBR(dados.tesouro.data_base);
    titulos = dados.tesouro.titulos.filter((t) => t.tipo_calculadora);
    titulos.forEach((t, i) => {
      const o = document.createElement("option");
      o.value = String(i);
      o.textContent = `${nomeCurto(t.tipo_titulo)} · ${dataBR(t.vencimento)}`;
      $("titulo").appendChild(o);
    });
    if (dados.tesouro.data_base < dados.hoje) partes.push(`Taxas de referência de ${dataBR(dados.tesouro.data_base)} (o dado de hoje ainda não saiu).`);
  } else {
    partes.push("Não consegui carregar as taxas do Tesouro: digite o título e a taxa manualmente.");
  }
  if (!dados.vna) partes.push("Sem arquivo de VNA: para IPCA+ e Selic, digite o VNA.");
  avisos.textContent = partes.join(" ");
  ajustarRotulos();
  ajustarChoque();
  atualizarCampoVna();
}

$("titulo").addEventListener("change", escolherTitulo);
$("tipo").addEventListener("change", () => { ajustarRotulos(); ajustarChoque(); atualizarCampoVna(); calcular(); });
["vencimento", "taxa", "taxa-compra", "quantidade", "vna", "liquidacao"].forEach((id) => $(id).addEventListener("input", agendar));
$("choque").addEventListener("input", () => { $("choque-valor").textContent = NUM(2).format(Number($("choque").value)) + " p.p."; calcular(); });
$("usar-venda").addEventListener("click", () => usarTaxa("taxa_venda_aa"));
$("usar-compra").addEventListener("click", () => usarTaxa("taxa_compra_aa"));
iniciar();

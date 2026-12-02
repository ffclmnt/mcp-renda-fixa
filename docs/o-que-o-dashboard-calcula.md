# O que o dashboard calcula (e o que ele não calcula)

Este documento descreve **exatamente** o que o dashboard faz hoje, campo por campo, com as fórmulas e um exemplo com números. Tudo aqui foi escrito a partir do código (`calculos.py`, `dashboard_logic.py`, `dashboard.py` e `static/app.js`).

---

## 1. Em uma frase

Dado um título do Tesouro Direto, uma taxa de mercado e uma quantidade, o dashboard calcula **quanto esse título vale hoje se fosse vendido** (marcação a mercado), compara com o valor pela taxa que você pagou, mostra **como o valor muda se a taxa subir ou cair** e lista **os pagamentos futuros** do título.

É uma simulação **bruta**: não desconta imposto de renda, IOF nem taxas de custódia.

---

## 2. O que você informa (entradas)

| Campo na tela | O que é | Observações |
|---|---|---|
| **Título** | Lista dos títulos do Tesouro com taxa do dia | Ao escolher, preenche tipo, vencimento e taxa de mercado. Só entram os tipos que a calculadora sabe fazer (Prefixado, Prefixado com juros, IPCA+, IPCA+ com juros e Selic). Educa+, Renda+ e IGP-M+ ficam de fora. |
| **Taxa de mercado (% ao ano)** | A taxa usada para calcular o valor de hoje | Vem preenchida com a taxa de **venda** do Tesouro. Os botões "Venda" e "Compra" trocam por uma das duas. Você pode digitar outra. |
| **Quantos títulos você tem** | Quantidade | Aceita fração (como no Tesouro Direto). Padrão: 1. |
| **Taxa que você pagou (% ao ano)** | Taxa da sua compra | **Opcional.** Só serve para calcular a marcação a mercado (ganho ou perda). Sem ela, o cartão de marcação não aparece. |
| **E se a taxa mudar?** (controle deslizante) | Um deslocamento da taxa, em pontos percentuais (p.p.) | De −3 a +3 p.p. (na Selic, de −0,5 a +0,5). Soma-se à taxa de mercado. |
| **Tipo de título** (ajustes finos) | LTN, NTN-F, NTN-B Principal, NTN-B ou LFT | Preenchido sozinho ao escolher o título. |
| **Vencimento** (ajustes finos) | Data de vencimento do título | Preenchido sozinho. |
| **VNA (R$)** (ajustes finos) | Valor nominal atualizado | Só aparece para IPCA+ e Selic. Vem do arquivo da ANBIMA, e você pode editar. |
| **Data da simulação** (ajustes finos) | Dia em que o valor é calculado | Em branco, usa **hoje, no horário de Brasília**. |

Taxas na tela são em **porcentagem** (13,84). Por dentro, o cálculo usa **decimal** (0,1384).

---

## 3. Como o cálculo é feito

### 3.1 Dias úteis

A calculadora conta os **dias úteis** entre a data da simulação e a data do pagamento, pelo calendário de feriados nacionais da ANBIMA (Confraternização, Carnaval, Sexta-feira Santa, Tiradentes, Dia do Trabalho, Corpus Christi, Independência, Nossa Senhora Aparecida, Finados, Proclamação da República, Natal e, a partir de 2024, Consciência Negra).

- O dia da simulação **não conta**; o dia do pagamento **conta**.
- Se um pagamento cai em dia não útil, ele é **adiado para o próximo dia útil**. Exemplo: um título que vence em 01/01/2029 (feriado) é pago em 02/01/2029, e é essa data que entra no cálculo.
- Feriados estaduais, municipais ou decretados de última hora **não** estão no calendário.
- O ano tem **252 dias úteis** (convenção do mercado).

### 3.2 Os pagamentos de cada título

| Tipo | Como o título paga | Base dos valores |
|---|---|---|
| **LTN** (Tesouro Prefixado) | Um pagamento de **R$ 1.000** no vencimento | Valor de face de R$ 1.000 |
| **NTN-F** (Prefixado com juros semestrais) | Cupom a cada 6 meses e, no vencimento, cupom + R$ 1.000 | Cupom de 10% ao ano, equivalente a **R$ 48,808848 por semestre** por título de R$ 1.000 |
| **NTN-B Principal** (IPCA+) | Um pagamento no vencimento | **VNA** |
| **NTN-B** (IPCA+ com juros semestrais) | Cupom a cada 6 meses e, no vencimento, cupom + VNA | Cupom de 6% ao ano, equivalente a **2,956301% do VNA** por semestre |
| **LFT** (Tesouro Selic) | Um pagamento no vencimento | **VNA** |

As datas dos cupons são contadas **de trás para a frente**, de 6 em 6 meses a partir do vencimento, e só entram os que ainda não passaram.

### 3.3 Preço (PU) e valor de mercado

O preço de um título é a soma de cada pagamento futuro **trazido a valor presente** pela taxa de mercado:

```
PU = soma de [ base × fração do pagamento ÷ (1 + taxa) ^ (dias úteis até o pagamento ÷ 252) ]
```

- **Valor de 1 título** = PU.
- **Valor total** = PU × quantidade.
- Uma única taxa é aplicada a todos os pagamentos do título (inclusive aos cupons).
- Na **LFT** (Tesouro Selic), a "taxa" **não é o rendimento**: é o **ágio ou deságio** sobre a Selic. Uma taxa de 0,06% significa "Selic + 0,06% ao ano". Por isso a tela, nesse caso, escreve "Selic + 0,06%" e chama o campo de "Ágio sobre a Selic". O VNA já carrega a Selic acumulada, e é por isso que 1 título vale cerca de R$ 20 mil, perto do VNA, e não R$ 1.000.

### 3.4 A taxa simulada e o controle deslizante

```
taxa simulada = taxa de mercado informada + deslocamento do controle (em p.p. ÷ 100)
```

O valor mostrado em destaque usa a **taxa simulada**. Com o controle no zero, taxa simulada = taxa informada. O dashboard também guarda o valor na taxa informada para mostrar a diferença ("Em relação à taxa informada: …").

### 3.5 Marcação a mercado (só aparece se você informar a taxa que pagou)

```
valor na curva   = PU calculado com a SUA taxa × quantidade
valor de mercado = PU calculado com a taxa simulada × quantidade
ganho ou perda   = valor de mercado − valor na curva
variação (%)     = ganho ou perda ÷ valor na curva × 100
```

Ou seja: compara o **mesmo título, com o mesmo prazo restante**, avaliado pela taxa que você contratou contra a taxa de mercado de hoje. Taxa de mercado **acima** da sua → valor menor → perda. Taxa **abaixo** → ganho.

### 3.6 Duration

- **Duration de Macaulay**: prazo médio ponderado dos pagamentos, medido em anos de 252 dias úteis. Quanto mais longo o título, e quanto menores os cupons, maior ela é. Num título sem cupom, é o próprio prazo até o vencimento.
- **Duration modificada** = Macaulay ÷ (1 + taxa).
- Leitura prática mostrada na tela: **1 p.p. de variação na taxa muda o preço em aproximadamente "duration modificada" %**. É uma estimativa; o valor exato é o que o cálculo de preço dá.

A duration é calculada com a **taxa simulada**.

### 3.7 O gráfico

O gráfico mostra o **valor total** do seu investimento para 25 taxas diferentes, de **3 p.p. abaixo a 3 p.p. acima** da taxa de mercado informada (na LFT, ±0,5 p.p.). Cada ponto é um cálculo de preço completo, não uma aproximação por duration.

- **Bolinha cheia ("simulada")**: a taxa simulada e o valor total.
- **Bolinha vazada "taxa informada"**: aparece quando o controle está fora do zero.
- **Bolinha vazada "sua compra"**: aparece se você informou a taxa que pagou **e** ela está dentro da faixa do gráfico. O valor ali é o valor na curva.
- Ao passar o mouse, aparece a taxa e o valor total daquele ponto. A tabela "Dados do gráfico" traz os mesmos 25 pontos.

### 3.8 Pagamentos futuros

Uma linha por pagamento restante: data, tipo (cupom de juros ou vencimento), valor **por título** e valor **total** (× quantidade), mais a soma no rodapé.

- **LTN e NTN-F**: os valores em reais são exatos e foram definidos na compra.
- **NTN-B, NTN-B Principal e LFT**: o valor em reais depende do IPCA e da Selic **futuros**. O dashboard mostra os pagamentos calculados com o **VNA de hoje**, sem a correção que ainda vai acontecer. O valor real recebido tende a ser **maior**. Um aviso na própria tela diz isso.

---

## 4. O que a tela mostra, item por item

| Na tela | O que é |
|---|---|
| **Valor hoje** (número grande) | Valor total de mercado na taxa simulada: PU × quantidade |
| Linha abaixo | Quantidade, taxa simulada e, se o controle estiver fora do zero, a diferença para o valor na taxa informada |
| **1 título** | PU (valor de mercado de um título) |
| **Marcação a mercado** | Ganho ou perda em reais e em % sobre o valor na curva (só com a taxa que você pagou) |
| **Duration modificada** | Sensibilidade do preço à taxa, com a regra prática de 1 p.p. |
| **Gráfico** | Valor total para 25 taxas, com as marcações acima |
| **Pagamentos futuros (N)** | O cronograma de pagamentos, com N linhas |
| Aviso no topo | A data base das taxas do Tesouro, e se o dado do dia ainda não saiu |
| **Como ler este número** | Os avisos de bruto, de projeção do VNA e de diferença de centavos |

---

## 5. De onde vêm os dados

| Dado | Fonte | Observação |
|---|---|---|
| Taxas e PU de compra e venda dos títulos | **Tesouro Transparente** (arquivo "preço e taxa do Tesouro Direto") | São as taxas de **referência**, na data base mais recente. O arquivo tem uma linha por título por dia. Podem diferir das taxas de balcão do momento. |
| VNA da NTN-B e da LFT | **ANBIMA** (arquivo CSV que você baixa e salva na pasta `vna`) | O dashboard usa o arquivo de data mais recente. O VNA da NTN-B é uma **projeção** e muda todo dia. Com arquivo velho, o valor fica impreciso, e o dashboard avisa a defasagem. |
| Todo o resto | Calculado pelo próprio `calculos.py` | O servidor do dashboard roda no seu computador e só aceita acessos de `localhost`. |

Se o Tesouro estiver fora do ar, o dashboard avisa e você digita título e taxa à mão. Se não houver arquivo de VNA, avisa e você digita o VNA.

---

## 6. Exemplo completo (com números)

Título: **Tesouro Prefixado (LTN) 01/01/2029**. Data da simulação: 01/12/2026. Quantidade: **5**. Taxa de mercado: **13,84%** (venda). Taxa que você pagou: **12%**.

**Dias úteis**: 01/01/2029 é feriado, então o pagamento é em 02/01/2029. Entre 01/12/2026 e essa data há **521 dias úteis**.

**Com o controle em 0 p.p. (taxa 13,84%):**

| Item | Valor |
|---|---|
| Valor de 1 título (PU) | R$ 764,91 |
| **Valor hoje** (5 títulos) | **R$ 3.824,57** |
| Valor na curva da sua taxa de 12% (5 títulos) | R$ 3.955,61 (R$ 791,12 por título) |
| **Marcação a mercado** | **−R$ 131,04** (−3,31%) |
| Duration de Macaulay | 2,07 anos |
| Duration modificada | 1,82 |

Leitura: como a taxa de mercado (13,84%) está acima da que você contratou (12%), o título vale menos hoje do que valeria pela sua curva. Essa perda é **só no papel**: se você segurar até 02/01/2029, recebe R$ 1.000 por título (**R$ 5.000** no total), sem depender da taxa de mercado.

**Mexendo no controle para +1,00 p.p. (taxa simulada 14,84%):**

| Item | Valor |
|---|---|
| Valor de 1 título | R$ 751,21 |
| **Valor hoje** (5 títulos) | **R$ 3.756,04** |
| Diferença para a taxa informada | −R$ 68,53 |
| Marcação a mercado | −R$ 199,58 (−5,05%) |
| Duration modificada | 1,80 |

Conferindo a regra prática: a duration modificada de ~1,8 diz que +1 p.p. derruba o preço cerca de 1,8%. O valor exato caiu de R$ 3.824,57 para R$ 3.756,04, ou **−1,79%**. Bateu.

**Pagamentos futuros**: um único pagamento, em 02/01/2029, de R$ 1.000,00 por título e R$ 5.000,00 no total.

---

## 7. O que o dashboard NÃO faz

- **Não desconta imposto de renda** (tabela regressiva de 22,5% a 15%), **nem IOF** (que existe nos primeiros 30 dias), **nem a taxa de custódia da B3** nem a taxa do Tesouro. O valor que você recebe de fato é **menor** que o mostrado.
- **Não prevê o futuro.** Para IPCA+ e Selic, o cronograma usa o VNA de hoje e **não projeta** IPCA nem Selic. Os cenários com a expectativa do Focus ainda não estão no dashboard.
- **Não usa a data em que você comprou.** A marcação compara a sua **taxa** com a de hoje, mas não calcula a rentabilidade acumulada desde a data da compra, e **não considera cupons que você já recebeu**.
- **Não reproduz os truncamentos oficiais da ANBIMA.** O valor pode diferir em **centavos** do que o Tesouro Direto mostra. Numa comparação que fizemos com a NTN-B 2035, a diferença foi de R$ 0,52 por título (de R$ 4.367,95 contra R$ 4.367,43), por causa do VNA projetado e dos truncamentos. Isso foi uma única comparação, não um teste sistemático.
- **Não move a curva de juros inteira.** O controle desloca **uma taxa só**, a do título. Na vida real, taxas de prazos diferentes se mexem de formas diferentes.
- **Usa taxas de referência**, e não necessariamente as de balcão do momento. O dado do dia pode ainda não ter saído (o dashboard avisa).
- **Não cobre** Tesouro Educa+, Renda+ e IGP-M+.
- **Não é recomendação de investimento.** É uma ferramenta para entender como o preço de um título reage à taxa.

---

## 8. Como cada número foi conferido

- Os cálculos de preço, cupom, dias úteis, duration e cronograma têm **testes automáticos** (45 para a calculadora, mais testes dos dados e do dashboard: 80 no total), incluindo valores de referência conferidos à mão (por exemplo, a LTN de 12% por um ano vale R$ 892,857143).
- O resultado da NTN-B 2035 foi comparado **uma vez** com o preço de venda divulgado pelo Tesouro.
- O dashboard foi aberto num navegador de teste, com dados simulados do Tesouro, e os resultados na tela bateram com os do cálculo. O funcionamento no seu Docker, com os dados reais, foi confirmado por você.

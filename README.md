# MCP Renda Fixa

Projeto de portfólio que calcula quanto vale hoje um título de renda fixa do Tesouro Direto.

Ele tem três partes, todas rodando em Docker:

- **Calculadora MCP:** faz as contas de preço, marcação a mercado e duration, sem acessar a internet.
- **Servidor de dados MCP:** busca taxas do Tesouro, Selic, IPCA, Boletim Focus e VNA da ANBIMA em fontes públicas.
- **Dashboard local:** mostra o mesmo cálculo numa tela, onde você escolhe o título e simula uma mudança de taxa.

Com os dois servidores MCP conectados a um assistente como o Claude Desktop, dá para perguntar "quanto vale hoje o meu título?" e receber uma resposta calculada com dados reais, e não estimada pela IA.

> **Aviso:** projeto educacional. Os valores são simulações brutas, sem imposto de renda, IOF e taxas. **Não é recomendação de investimento.**

## O que tem aqui

| Peça | O que faz | Rede |
|---|---|---|
| **Calculadora MCP** (`server.py`) | Preço, marcação a mercado, duration, dias úteis e cronograma de pagamentos de LTN, NTN-F, NTN-B, NTN-B Principal e LFT | Nenhuma (`--network none`) |
| **Servidor de dados MCP** (`server_dados.py`) | Taxas e PU do Tesouro Direto, Selic e IPCA (Banco Central), expectativas do Boletim Focus e VNA (arquivo da ANBIMA) | Só leitura de fontes públicas |
| **Dashboard** (`dashboard.py` + `static/`) | Tela local: escolha o título, ajuste a taxa e veja o valor, o ganho ou perda de marcação, a duration, um gráfico e os pagamentos futuros | Lê as taxas do Tesouro; acessível só em `localhost` |

Toda a matemática fica em **um único arquivo**, `calculos.py`, usado pela calculadora MCP e pelo dashboard. Assim, os dois sempre dão o mesmo resultado.

A explicação detalhada de cada número da tela, com fórmulas e um exemplo, está em [`docs/o-que-o-dashboard-calcula.md`](docs/o-que-o-dashboard-calcula.md).

## Ferramentas MCP

**Calculadora (`mcp-calculadora`)**

- `preco_unitario_prefixado`: PU de um prefixado sem cupom.
- `marcacao_a_mercado`: compara o preço na curva com o de mercado, para um prefixado sem cupom.
- `dias_uteis_entre`: dias úteis com o calendário de feriados da ANBIMA.
- `valor_de_mercado_hoje`: quanto o título vale hoje, para qualquer um dos cinco tipos.
- `cronograma_pagamentos`: datas e valores dos pagamentos futuros.
- `marcacao_a_mercado_titulo`: marcação a mercado de qualquer tipo, com duration.

**Dados (`mcp-dados`)**

- `taxas_tesouro_do_dia`: taxas e PU de referência do Tesouro Direto.
- `indicadores_bcb`: Selic meta, IPCA mensal e IPCA em 12 meses.
- `expectativas_focus`: expectativas anuais do Boletim Focus.
- `vna_anbima`: VNA da NTN-B e da LFT, lido de um arquivo CSV da ANBIMA.

## Requisitos

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (ou Docker Engine).
- Para usar com IA: [Claude Desktop](https://claude.ai/download).
- Nada mais: Python e dependências ficam dentro das imagens.

## Como rodar

Todos os comandos abaixo partem da pasta `calculadora/`.

### 1. Testes

```bash
docker build -f Dockerfile.pytest -t mcp-calculadora-pytest .
docker run --rm --network none mcp-calculadora-pytest
```

### 2. Dashboard

```bash
docker build -f Dockerfile.dashboard -t mcp-dashboard .
docker run --rm --read-only --cap-drop ALL --security-opt no-new-privileges \
  -p 127.0.0.1:8080:8080 \
  -v /caminho/para/vna:/vna:ro \
  mcp-dashboard
```

Abra <http://localhost:8080>. O `127.0.0.1:` na frente da porta mantém o dashboard acessível só no seu computador.

### 3. Servidores MCP no Claude Desktop

```bash
docker build -t mcp-calculadora .
docker build -f Dockerfile.dados -t mcp-dados .
```

Edite o `claude_desktop_config.json` (no Claude Desktop: Configurações → Desenvolvedor → Editar configuração) e adicione dentro de `mcpServers`:

```json
"calculadora-renda-fixa": {
  "command": "docker",
  "args": ["run", "-i", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL",
           "--security-opt", "no-new-privileges", "mcp-calculadora"]
},
"dados-renda-fixa": {
  "command": "docker",
  "args": ["run", "-i", "--rm", "--read-only", "--cap-drop", "ALL",
           "--security-opt", "no-new-privileges",
           "-v", "C:/CAMINHO/PARA/vna:/vna:ro", "mcp-dados"]
}
```

Feche o Claude Desktop por completo e abra de novo, com o Docker Desktop já aberto. Depois é só perguntar, por exemplo: "Quanto vale hoje uma NTN-B 2035 se a taxa de mercado está em 7,5%? Use o VNA da ANBIMA."

### 4. VNA (opcional, para IPCA+ e Selic)

O VNA vem de um arquivo CSV que você baixa em [anbima.com.br/informacoes/vna](https://www.anbima.com.br/informacoes/vna/vna.asp) e salva na pasta `vna/`. O servidor usa o arquivo de data mais recente. **Os arquivos da ANBIMA não são publicados neste repositório** (veja os termos de uso da ANBIMA).

## Segurança

- A calculadora roda **sem rede**, com sistema de arquivos somente leitura, sem capacidades extras do Linux, sem elevação de privilégio e como usuário comum.
- O servidor de dados e o dashboard têm as mesmas travas, mas precisam de rede (e a pasta `vna` entra como somente leitura).
- O dashboard só aceita requisições cujo `Host` e `Origin` sejam `localhost`, limita o tamanho dos pedidos, valida todas as entradas e envia cabeçalhos de segurança (CSP restritiva, `nosniff`).
- Os dados externos são tratados como não confiáveis: tudo o que vem de fora é lido como número ou texto simples e exibido com `textContent`.

## Fontes de dados

| Dado | Fonte |
|---|---|
| Taxas e PU do Tesouro Direto | [Tesouro Transparente](https://www.tesourotransparente.gov.br/) (taxas e preços de referência) |
| Selic meta e IPCA | Banco Central do Brasil, SGS (séries 432, 433 e 13522) |
| Boletim Focus | Banco Central do Brasil, Expectativas de Mercado (API Olinda) |
| VNA (NTN-B e LFT) | ANBIMA, arquivo baixado manualmente pelo usuário |

Nenhuma delas exige chave de API.

O VNA vem de um arquivo da ANBIMA que cada usuário baixa por conta própria no site dela e salva na pasta `vna/`. Este repositório não inclui nem redistribui esses arquivos. Consulte os termos de uso da ANBIMA.

## Aviso

Projeto educacional e de portfólio. Não é recomendação de investimento. Os cálculos não consideram imposto de renda, IOF nem taxas de custódia, e podem diferir em centavos dos valores oficiais.

## Limites conhecidos

- Valores **brutos**: sem imposto de renda, IOF, taxa de custódia da B3 ou taxa do Tesouro.
- Sem os truncamentos oficiais da ANBIMA, então o valor pode diferir em **centavos** do Tesouro Direto.
- As taxas do Tesouro são de **referência**, e não necessariamente as de balcão do momento.
- O VNA da NTN-B é uma **projeção** e muda todo dia.
- Para IPCA+ e Selic, o cronograma usa o VNA de hoje e **não projeta** IPCA nem Selic futuros.
- O calendário de feriados é o nacional da ANBIMA: sem feriados locais.
- Não cobre Tesouro Educa+, Renda+ e IGP-M+.

## Próximos passos

- Imposto de renda regressivo e IOF, para comparar o valor líquido.
- Projeção dos pós-fixados com cenários a partir do Boletim Focus.
- Docker Compose para subir tudo com um comando.

## Estrutura

```
.
├── calculadora/          código, testes e Dockerfiles
│   ├── calculos.py       toda a matemática (funções puras)
│   ├── server.py         servidor MCP da calculadora
│   ├── dados.py          leitura das fontes públicas
│   ├── server_dados.py   servidor MCP de dados
│   ├── dashboard.py      servidor do dashboard
│   ├── dashboard_logic.py
│   ├── static/           tela do dashboard
│   └── test_*.py         testes automatizados
├── docs/                 documentação
├── vna/                  arquivos de VNA (não versionados)
└── .github/workflows/    testes automáticos
```

## Licença

MIT. Veja [`LICENSE`](LICENSE).

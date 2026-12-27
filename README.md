![FechaCaixa: cada venda no seu pagamento. O que não bate, aparece.](docs/imagens/capa.png)

[![Testes](https://github.com/klingermachado/fechacaixa/actions/workflows/testes.yml/badge.svg)](https://github.com/klingermachado/fechacaixa/actions/workflows/testes.yml)
[![Versão](https://img.shields.io/github/v/release/klingermachado/fechacaixa?label=vers%C3%A3o&color=176b3a)](https://github.com/klingermachado/fechacaixa/releases/latest)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-176b3a)](pyproject.toml)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-176b3a)](LICENSE)

O FechaCaixa cruza as vendas do ERP com o que entrou por Pix, cartão, boleto e banco. Em segundos, mostra o que foi pago, o que falta receber, o que veio com valor errado e o que entrou sem venda.

Tudo roda no seu computador. Não tem cadastro, não envia dados e não grava os arquivos que você abre.

**[Baixar](#baixar)** · **[Primeiro fechamento](#primeiro-fechamento)** · **[Preparar os arquivos](#preparar-os-arquivos)** · **[Linha de comando](#linha-de-comando)** · **[Segurança](#segurança)**

## O resultado

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/imagens/resultado-escuro.png">
  <img alt="Tela de resultado: três vendas conciliadas, quatro a revisar, uma divergente e uma em aberto, cada uma com o motivo" src="docs/imagens/resultado-claro.png">
</picture>
</p>

Cada linha traz o motivo da decisão. Neste exemplo, o programa encontrou um boleto pago com R$ 200 a menos, juntou três vendas de cartão em um depósito da maquininha e deixou para revisão um Pix de José Silva numa venda de João Silva. Os dados são fictícios e estão em [`examples/demonstracao`](examples/demonstracao).

## Baixar

| Sistema | Arquivo |
|---|---|
| Windows | [FechaCaixa-windows.exe](https://github.com/klingermachado/fechacaixa/releases/latest/download/FechaCaixa-windows.exe) |
| Mac com Apple Silicon (M1 ou mais novo) | [FechaCaixa-macos](https://github.com/klingermachado/fechacaixa/releases/latest/download/FechaCaixa-macos) |
| Linux | [FechaCaixa-linux](https://github.com/klingermachado/fechacaixa/releases/latest/download/FechaCaixa-linux) |

Os executáveis não têm assinatura digital, então o sistema pode mostrar um aviso na primeira abertura. Compare o arquivo com o hash em [SHA256SUMS.txt](https://github.com/klingermachado/fechacaixa/releases/latest/download/SHA256SUMS.txt). No Mac e no Linux, libere a execução com `chmod +x`.

<details>
<summary>Usar com Python, inclusive em Mac com processador Intel</summary>

Precisa do Python 3.10 ou mais novo e de nenhuma outra biblioteca.

```bash
git clone https://github.com/klingermachado/fechacaixa.git
cd fechacaixa
python FechaCaixa.py
```

</details>

## Primeiro fechamento

1. Abra o FechaCaixa. O navegador mostra a tela em `http://127.0.0.1:8765`.
2. Escolha o CSV de vendas e o CSV ou OFX de pagamentos.
3. Clique em **Fechar o caixa** e comece pelas linhas divergentes e a revisar.

Para testar antes com dados prontos, use os arquivos de [`examples/demonstracao`](examples/demonstracao).

## Como ele decide

```mermaid
flowchart LR
    V[Vendas] --> R{Mesma<br/>referência?}
    P[Pagamentos] --> R
    R -- sim --> B{Valor<br/>confere?}
    B -- sim --> C([Conciliado])
    B -- não --> D([Divergente])
    R -- não --> N{Valor, nome e<br/>data conferem?}
    N -- sim --> C
    N -- em parte --> E([Revisar])
    N -- não --> L{Fecha um lote<br/>de cartão?}
    L -- sim --> E
    L -- não --> A([Em aberto ou<br/>sem identificação])
```

| Situação | O que significa |
|---|---|
| **Conciliado** | A referência e o valor conferem. Sem referência, o valor precisa ser igual, o nome ou CPF/CNPJ o mesmo, com até 3 dias de distância e nenhum outro candidato igual. |
| **Revisar** | Há um provável par, mas falta certeza: nome só parecido, taxa descontada, data distante, empate, lote de cartão ou possível estorno. |
| **Divergente** | A referência é a mesma, mas foi pago a mais, a menos ou houve estorno. |
| **Em aberto** | Venda sem pagamento. |
| **Sem identificação** | Pagamento sem venda. |

**Pagamento em partes.** Vendas e pagamentos com a mesma referência são somados. Isso cobre parcelas e um pagamento para vários pedidos.

**Cartão.** Com a mesma referência, a taxa de até 5% é aceita e mostrada. Sem referência, o programa compara o depósito com a soma das vendas de até 5 dias seguidos, para cobrir fim de semana e feriado. Esse lote é uma sugestão e vai sempre para revisão.

**Split payment.** O imposto retido é descontado uma única vez, mesmo quando aparece nos dois arquivos.

## Preparar os arquivos

| Arquivo | Colunas obrigatórias | Colunas opcionais |
|---|---|---|
| Vendas | `data`, `valor` | `id`, `cliente`, `cpf/cnpj`, `forma`, `referencia`, `imposto split` |
| Pagamentos | `data`, `valor` (ou `credito` e `debito`) | `id`, `pagador`, `cpf/cnpj`, `forma`, `referencia`, `imposto split` |
| Impostos | `tipo` (venda ou compra), `data`, `valor bruto` | `cbs`, `ibs`, `imposto seletivo`, `pis`, `cofins`, `icms`, `iss`, `ipi`, `split retido` |
| Produtos | `produto`, `ncm`, `valor` | `cclasstrib` |

Três colunas opcionais fazem muita diferença:

- `referencia`, com TXID, NSU ou número do boleto, é o que mais aumenta o número de vendas conciliadas.
- `forma`, preenchida com cartão, crédito ou débito, permite reconhecer os lotes da maquininha.
- `cpf/cnpj` separa pessoas com o mesmo nome e reconhece empresas que pagam com a razão social.

<details>
<summary>Formatos aceitos e o que é recusado</summary>

O CSV pode usar ponto e vírgula, vírgula, tabulação ou barra vertical, em UTF-8 ou Latin-1. Linhas de título antes do cabeçalho são puladas. O extrato do banco também pode ser OFX.

- Linha com data ou valor inválido fica fora do cálculo e aparece com o número e o motivo.
- Valor como `1,234` é recusado, porque pode ser 1,234 ou 1.234.
- Data em mês/dia/ano é recusada. Use dia/mês/ano ou ano-mês-dia.
- Linha de saldo do extrato é ignorada com aviso, e a coluna `D/C` separa entrada de saída.
- Referência que a planilha transformou em `1,23E+11` não é usada.
- Valor negativo com a mesma referência da venda entra na conta. Os demais aparecem à parte, como estorno ou saída.

</details>

## Impostos e reforma tributária

Com o arquivo de impostos, o programa resume débito, crédito e saldo de cada tributo. Com o de produtos, classifica cada item por NCM e cClassTrib e calcula CBS e IBS.

| Ano das vendas | CBS | IBS |
|---|---|---|
| 2026 | 0,9% | 0,1% |
| 2027 | 10,4% | 0,1% |

A tabela segue os Anexos I, VII, VIII e XV da LC 214/2025 e a Resolução do Senado 61/2026, conferidos em 27/12/2026. O programa avisa quando ela passa de 180 dias sem conferência.

O que é deduzido só pela NCM sai como "revisar". Quando a lei depende da descrição do produto, como em carnes e peixes, ou quando não há alíquota cadastrada para o ano, o imposto não é calculado.

> **Atenção:** o resultado apoia a conferência e não substitui a contabilidade.

## Linha de comando

```bash
python -m fechacaixa examples/demonstracao/vendas.csv examples/demonstracao/pagamentos.csv
```

```text
Vendas          9  R$ 5.535,00
Recebidos       7  R$ 5.016,00
Conciliadas     3  R$ 2.370,00
A revisar       4  R$ 790,00
Divergentes     1  R$ 2.000,00
Em aberto       1  R$ 375,00
Sem venda       1  R$ 77,00
```

| Opção | Uso |
|---|---|
| `--impostos arquivo.csv` | Resume os tributos |
| `--produtos arquivo.csv` | Classifica os produtos |
| `--taxa-cartao 5` | Maior taxa de cartão aceita, em % |
| `--cbs 10,4` `--ibs 0,1` | Troca as alíquotas do ano |
| `--saida arquivo.json` | Grava o resultado para BI e integrações |
| `--json` | Mostra o resultado em JSON no terminal |

## Segurança

- O servidor só aceita conexões do próprio computador e recusa pedidos vindos de outros sites.
- Os arquivos enviados pela tela ficam na memória e não são gravados. O limite é de 10 MB por envio.
- CPF e CNPJ servem só para comparar e não aparecem no resultado.

## Limitações

- Não lê CNAB nem Excel.
- Um lote de cartão só é reconhecido inteiro. Se a maquininha paga por bandeira, informe-a na coluna `forma`, como `Cartão Visa`.
- Sem CPF/CNPJ nem referência, duas pessoas com o mesmo nome, valor e data não podem ser distinguidas.
- Fora do cartão, pagamento em partes ou agrupado só é reconhecido com uma referência em comum.

## Desenvolvimento

```bash
python -m pip install -e ".[dev]"
python -m pytest
ruff check .
```

| Arquivo | Responsabilidade |
|---|---|
| [`leitura.py`](fechacaixa/leitura.py) | Lê e valida CSV e OFX |
| [`conciliacao.py`](fechacaixa/conciliacao.py) | Cruza vendas e pagamentos |
| [`impostos.py`](fechacaixa/impostos.py) | Classifica produtos e resume tributos |
| [`fechamento.py`](fechacaixa/fechamento.py) | Reúne os resultados |
| [`web.py`](fechacaixa/web.py) e [`cli.py`](fechacaixa/cli.py) | Tela e linha de comando |

Encontrou um erro? [Abra uma issue](https://github.com/klingermachado/fechacaixa/issues) com um exemplo fictício. Não envie dados reais de clientes.

## Autor e licença

Criado por [Klinger Machado Henrique](https://github.com/klingermachado). Distribuído sob a [licença MIT](LICENSE).

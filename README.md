# FechaCaixa

Concilia as vendas do ERP com os recebimentos de Pix, cartão, boleto e banco. Mostra o que foi pago, o que está em aberto, o que veio com valor errado e o que entrou sem venda.

Roda no seu computador, sem conta e sem enviar dados para fora. Não usa nenhuma biblioteca além do Python.

![Resultado do fechamento, com vendas conciliadas, a revisar e em aberto](docs/tela.png)

## Como usar

Baixe o programa na página de [releases](https://github.com/klingermachado/fechacaixa/releases/latest) e abra. Há versões para Windows, Linux e Mac com Apple Silicon (M1 ou mais novo). Em Mac com processador Intel, use o Python.

Com o Python 3.10 ou mais novo:

```bash
git clone https://github.com/klingermachado/fechacaixa.git
cd fechacaixa
python FechaCaixa.py
```

O navegador abre em `http://127.0.0.1:8765`. Envie os arquivos e clique em **Fechar o caixa**.

Pela linha de comando:

```bash
python -m fechacaixa examples/vendas.csv examples/pagamentos.csv
```

```text
Vendas          4  R$ 2.630,00
Recebidos       4  R$ 1.782,60
Conciliadas     2  R$ 1.250,00
A revisar       1  R$ 480,00
Divergentes     0  R$ 0,00
Em aberto       1  R$ 900,00
Sem venda       1  R$ 77,00
```

| Opção | Uso |
|---|---|
| `--impostos arquivo.csv` | Resume débito, crédito e saldo por tributo |
| `--produtos arquivo.csv` | Classifica produtos por NCM e cClassTrib |
| `--cbs 10,4` `--ibs 0,1` | Alíquotas usadas nos produtos. O padrão segue o ano das vendas, com 2026 e 2027 cadastrados |
| `--taxa-cartao 5` | Maior taxa de cartão aceita, em % |
| `--saida arquivo.json` | Grava o resultado em UTF-8, para BI e integrações |
| `--json` | Mostra o resultado em JSON no terminal |

## Situações

| Situação | Quando acontece |
|---|---|
| Conciliado | Mesma referência e valor certo; ou valor certo, mesmo nome e até 3 dias de distância, sem outro candidato igual; ou cartão com a mesma referência e só a taxa de diferença |
| Revisar | Há um provável par, mas falta certeza: nome só parecido ou diferente, taxa descontada, data distante, empate, lote de cartão ou possível estorno |
| Divergente | A referência é a mesma, mas o valor pago não bate, ou houve estorno |
| Em aberto | Venda sem pagamento |
| Sem identificação | Pagamento sem venda |

Vendas e pagamentos com a mesma referência são somados, o que cobre pagamento parcelado e um pagamento para vários pedidos. O split payment é descontado uma única vez, mesmo quando aparece nos dois arquivos.

### Cartão

A venda precisa ter a coluna `forma` preenchida com cartão, crédito ou débito. Quando o depósito é de uma maquininha conhecida, ou também está marcado como cartão, o programa compara o valor com a soma das vendas do mesmo dia, ou de até 5 dias seguidos para cobrir fim de semana e feriado, menos a taxa. O resultado é uma sugestão e vai sempre para revisão.

## Arquivos

CSV separado por ponto e vírgula, vírgula ou tabulação, em UTF-8 ou Latin-1. Linhas de título antes do cabeçalho são ignoradas. O extrato do banco também pode ser OFX. Há modelos na pasta [`examples`](examples).

| Arquivo | Obrigatórias | Opcionais |
|---|---|---|
| Vendas | `data`, `valor` | `id`, `cliente`, `cpf/cnpj`, `forma`, `referencia`, `imposto split` |
| Pagamentos | `data`, `valor` (ou `credito` e `debito`) | `id`, `pagador`, `cpf/cnpj`, `forma`, `referencia`, `imposto split` |
| Impostos | `tipo` (venda ou compra), `data`, `valor bruto` | `cbs`, `ibs`, `imposto seletivo`, `pis`, `cofins`, `icms`, `iss`, `ipi`, `split retido` |
| Produtos | `produto`, `ncm`, `valor` | `cclasstrib` |

Linhas com data ou valor inválido ficam fora do cálculo e são listadas com o número da linha. Um valor como `1,234` é recusado, porque pode ser 1,234 ou 1.234. No extrato, linhas de saldo são ignoradas com aviso, e a coluna `D/C` separa entrada de saída. Datas em mês/dia/ano são recusadas. Referência que a planilha transformou em `1,23E+11` não é usada. Estornos e saídas, com valor negativo, entram na conta quando têm a mesma referência da venda; os demais aparecem à parte.

## Classificação de produtos

A tabela segue os Anexos I, VII, VIII e XV da LC 214/2025 e foi conferida em 27/12/2026. Só o cClassTrib informado no arquivo, sem conflito com a NCM, recebe confiança alta. O que é deduzido pela NCM sai como "revisar", e quando a lei depende da descrição do produto, como em carnes e peixes, o imposto não é calculado.

A CBS de 2027 vem da Resolução do Senado 61/2026: 10,5% de referência, menos 0,1 ponto da transição. Para um ano sem alíquota cadastrada, o imposto não é calculado e o programa avisa. Ele também avisa quando a tabela passa de 180 dias sem conferência.

O resultado apoia a conferência e não substitui a contabilidade.

## Segurança

- O CPF/CNPJ é usado só na comparação e não aparece no resultado. Aceita número mascarado pelo banco.
- O servidor só aceita conexões do próprio computador e recusa pedidos vindos de outros sites.
- Os arquivos enviados pela tela ficam em memória e não são gravados. O limite é de 10 MB por envio.
- Os executáveis das releases não têm assinatura digital. Confira o hash em `SHA256SUMS.txt`.

## Limitações

- Não lê CNAB nem Excel.
- Um lote de cartão só é reconhecido inteiro. Se a maquininha separa por bandeira, informe a bandeira na coluna `forma`, como `Cartão Visa`.
- Sem CPF/CNPJ nem referência, duas pessoas com o mesmo nome, valor e data não podem ser distinguidas.
- Pagamento parcial ou agrupado só é reconhecido quando há uma referência em comum.

## Desenvolvimento

```bash
python -m pip install -e ".[dev]"
python -m pytest
ruff check .
```

## Licença

[MIT](LICENSE). Autor: Klinger Machado Henrique.

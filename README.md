# FechaCaixa

Concilia as vendas do ERP com os recebimentos de Pix, cartão, boleto e banco. Mostra o que foi pago, o que está em aberto, o que veio com valor errado e o que entrou sem venda.

Roda no seu computador, sem conta e sem enviar dados para fora. Não usa nenhuma biblioteca além do Python.

*Local sales and payment reconciliation for Brazilian businesses. Documentation in Portuguese.*

## Como usar

Precisa do Python 3.10 ou mais novo.

```bash
git clone https://github.com/klingermachado/fechacaixa.git
cd fechacaixa
python FechaCaixa.py
```

O navegador abre em `http://127.0.0.1:8765`. Envie os arquivos CSV e clique em **Fechar o caixa**.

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
| `--cbs 0,9` `--ibs 0,1` | Alíquotas usadas nos produtos. O padrão é o do ano de teste, 2026 |
| `--json` | Saída para BI e integrações |

## Situações

| Situação | Quando acontece |
|---|---|
| Conciliado | Mesma referência e valor certo; ou valor certo, nome parecido e até 3 dias de distância, sem outro candidato igual |
| Revisar | Há um provável par, mas falta certeza: nome diferente, taxa descontada, data distante ou empate |
| Divergente | A referência é a mesma, mas o valor pago não bate |
| Em aberto | Venda sem pagamento |
| Sem identificação | Pagamento sem venda |

Vendas e pagamentos com a mesma referência são somados, o que cobre pagamento parcelado e um pagamento para vários pedidos. O split payment é descontado uma única vez, mesmo quando aparece nos dois arquivos.

## Arquivos

CSV separado por ponto e vírgula, vírgula ou tabulação, em UTF-8 ou Latin-1. Há modelos na pasta [`examples`](examples).

| Arquivo | Obrigatórias | Opcionais |
|---|---|---|
| Vendas | `data`, `valor` | `id`, `cliente`, `forma`, `referencia`, `imposto split` |
| Pagamentos | `data`, `valor` | `id`, `pagador`, `forma`, `referencia`, `imposto split` |
| Impostos | `tipo` (venda ou compra), `data`, `valor bruto` | `cbs`, `ibs`, `imposto seletivo`, `pis`, `cofins`, `icms`, `iss`, `ipi`, `split retido` |
| Produtos | `produto`, `ncm`, `valor` | `cclasstrib` |

Linhas com data ou valor inválido ficam fora do cálculo e são listadas com o número da linha. Um valor como `1,234` é recusado, porque pode ser 1,234 ou 1.234. Estornos e saídas, com valor negativo, aparecem à parte.

## Classificação de produtos

A tabela segue os Anexos I, VII, VIII e XV da LC 214/2025 e foi conferida em 27/12/2026. Só o cClassTrib informado no arquivo, sem conflito com a NCM, recebe confiança alta. O que é deduzido pela NCM sai como "revisar", e quando a lei depende da descrição do produto, como em carnes e peixes, o imposto não é calculado.

O resultado apoia a conferência e não substitui a contabilidade.

## Segurança

- O servidor só aceita conexões do próprio computador e recusa pedidos vindos de outros sites.
- Os arquivos enviados pela tela ficam em memória e não são gravados. O limite é de 10 MB por envio.
- Os executáveis das releases não têm assinatura digital. Confira o hash em `SHA256SUMS.txt`.

## Limitações

- Não lê OFX, CNAB nem Excel.
- Pagamento parcial ou agrupado só é reconhecido quando há uma referência em comum.

## Desenvolvimento

```bash
python -m pip install -e ".[dev]"
python -m pytest
ruff check .
```

## Licença

[MIT](LICENSE). Autor: Klinger Machado Henrique.

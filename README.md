# FechaCaixa

**Find which sales were paid, which payments are unidentified, and why the cash register does not close. Locally, in one command.**

FechaCaixa is an open source reconciliation auditor for Brazilian small and medium businesses. It matches ERP or spreadsheet sales against Pix, card, boleto and bank payment exports, including the tax amount separated by split payment.

No account. No upload. No SaaS seat. Your financial data stays on your computer.

## The problem

Finance teams lose hours every day matching:

- Pix paid from a spouse, partner or personal account
- One payment covering several orders
- Partial payments and small fee differences
- Card settlements lower than the sale amount
- Split payment, where CBS and IBS are separated before money reaches the seller
- Payments with no order and orders with no payment

FechaCaixa explains every suggested match. It never settles an accounting entry silently.

## Quick start

```bash
git clone https://github.com/klingermachado/fechacaixa.git
cd fechacaixa
python -m fechacaixa examples/vendas.csv examples/pagamentos.csv
```

Output:

```text
FechaCaixa: 3/4 sales matched
Open sales: 1 | Unidentified payments: 1
MATCH 1001 -> P1 score=120.0 diff=R$ 0.00 (same reference, amount matches after split tax, same day, similar payer name)
```

Use `--json` for BI and automation.

## Input

Sales CSV columns: `id`, `data`, `cliente`, `valor`, `forma`, `referencia`, `imposto split`.

Payments CSV columns: `id`, `data`, `pagador`, `valor`, `forma`, `referencia`.

Comma or semicolon. Brazilian money format supported.

## Roadmap

- OFX and CNAB import
- Excel import and HTML report
- Combined and partial payment matching
- Duplicate and fraud signals
- ERP adapters for TOTVS Winthor, Bling, Tiny, Conta Azul and Omie
- MCP server for audit automation with evidence
- WhatsApp daily summary for the owner, generated locally

## Why open source

Reconciliation is too important to lock inside another monthly SaaS. Run it locally, inspect the rules, adapt it to your ERP and keep your data.

MIT licensed. Built in Brazil, for the Pix era.

---

## Português

FechaCaixa encontra quais vendas foram pagas, quais pagamentos estão sem identificação e por que o caixa não fecha. Roda local, em um comando, sem enviar dados financeiros para fora da empresa.

Feito para pequenas e médias empresas brasileiras que conciliam Pix, cartão, boleto, extrato bancário e ERP na mão. Considera imposto separado no split payment e explica o motivo de cada casamento sugerido.

## Tax view for the owner

FechaCaixa also reads sales and purchases with taxes separated by name: CBS, IBS, Imposto Seletivo, PIS, COFINS, ICMS, ISS and IPI.

```bash
python -m fechacaixa examples/vendas.csv examples/pagamentos.csv --taxes examples/impostos.csv
```

The owner sees gross sales, gross purchases, tax debit on sales, possible credit on purchases, net by tax, effective tax rate and split payment amount already retained. This prevents the classic mistake of paying again a tax that was already separated at payment.

## Product tax regimes

Tax is calculated by product regime, not by a single company rate. FechaCaixa classifies by NCM and cClassTrib, because the same shelf can contain zero rate, 60 percent reduction, full rate and Imposto Seletivo products.

Starter rules cover Cesta Básica Nacional, hortícolas frutas e ovos, alimentos do Anexo VII such as iogurte e óleo de soja, higiene e limpeza do Anexo VIII and produtos in natura. The full official annex tables are a versioned data file in the roadmap, with source and effective date on every rule.


Autor: Klinger Machado Henrique

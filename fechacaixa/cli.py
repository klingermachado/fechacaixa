# FechaCaixa
# Autor: Klinger Machado Henrique
# Copyright (c) 2026 Klinger Machado Henrique
# Licença MIT

import argparse, json
from .core import read_entries, reconcile, read_tax_ledger, tax_summary

def main():
    parser=argparse.ArgumentParser(prog="fechacaixa", description="Reconcile sales against Pix, card and bank payments locally.")
    parser.add_argument("sales", help="Sales CSV exported from ERP or spreadsheet")
    parser.add_argument("payments", help="Payments CSV exported from bank, Pix or acquirer")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    parser.add_argument("--taxes", help="Optional sales and purchases tax CSV")
    args=parser.parse_args()
    result=reconcile(read_entries(args.sales,"sale"), read_entries(args.payments,"payment"))
    if args.taxes:
        result["taxes"]=tax_summary(read_tax_ledger(args.taxes))
    if args.json:
        print(json.dumps(result,ensure_ascii=False,indent=2)); return
    s=result["summary"]
    print(f"FechaCaixa: {s['matched']}/{s['sales']} sales matched")
    print(f"Open sales: {s['unmatched_sales']} | Unidentified payments: {s['unmatched_payments']}")
    for m in result["matches"]:
        print(f"MATCH {m['sale_id']} -> {m['payment_id']} score={m['score']} diff=R$ {m['difference']} ({m['reason']})")
    for x in result["unmatched_sales"]:
        print(f"OPEN SALE {x['id']} {x['day']} R$ {x['amount']} {x['name']}")
    if "taxes" in result:
        t=result["taxes"]
        print(f"TAXES sales=R$ {t['sales_gross']} purchases=R$ {t['purchases_gross']} effective={t['effective_tax_rate_percent']}% split retained=R$ {t['split_retained']}")
        for name,v in t["taxes"].items():
            if v["sales_debit"]!="0" or v["purchase_credit"]!="0":
                print(f"TAX {name.upper()} debit=R$ {v['sales_debit']} credit=R$ {v['purchase_credit']} net=R$ {v['net']}")
    for x in result["unmatched_payments"]:
        print(f"UNIDENTIFIED PAYMENT {x['id']} {x['day']} R$ {x['amount']} {x['name']}")
if __name__=="__main__": main()

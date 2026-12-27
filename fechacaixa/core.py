# FechaCaixa
# Autor: Klinger Machado Henrique
# Copyright (c) 2026 Klinger Machado Henrique
# Licença MIT

from __future__ import annotations
import csv, re, unicodedata
from dataclasses import dataclass, asdict
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from pathlib import Path

@dataclass
class Entry:
    id: str
    day: date
    amount: Decimal
    name: str
    method: str = ""
    reference: str = ""
    tax_split: Decimal = Decimal("0")

@dataclass
class Match:
    sale_id: str
    payment_id: str
    score: float
    reason: str
    difference: Decimal

def money(value: str) -> Decimal:
    text = (value or "0").strip().replace("R$", "").replace(" ", "")
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return Decimal(text)
    except InvalidOperation:
        return Decimal("0")

def parse_day(value: str) -> date:
    value = (value or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    return date.today()

def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(c for c in value if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9 ]", " ", value.lower()).strip()

def read_entries(path: str | Path, kind: str) -> list[Entry]:
    rows=[]
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader=csv.DictReader(f, delimiter=";" if ";" in f.readline() else ",")
        f.seek(0); next(f)
    with open(path, newline="", encoding="utf-8-sig") as f:
        sample=f.read(2048); f.seek(0)
        dialect=csv.Sniffer().sniff(sample, delimiters=",;") if sample else csv.excel
        reader=csv.DictReader(f, dialect=dialect)
        for i,row in enumerate(reader,1):
            low={normalize(k):(v or "") for k,v in row.items() if k}
            def pick(*names):
                for n in names:
                    if low.get(n): return low[n]
                return ""
            amount=money(pick("valor","amount","total","valor bruto","gross"))
            tax=money(pick("imposto split","split tax","cbs ibs","tax split"))
            rows.append(Entry(
                id=pick("id","pedido","order","titulo","documento") or f"{kind}-{i}",
                day=parse_day(pick("data","date","vencimento","pagamento")),
                amount=amount,
                name=pick("cliente","pagador","nome","name","descricao","description"),
                method=pick("forma","metodo","method","meio"),
                reference=pick("referencia","txid","reference","endtoendid"),
                tax_split=tax,
            ))
    return rows

def reconcile(sales: list[Entry], payments: list[Entry], tolerance=Decimal("0.05")) -> dict:
    used=set(); matches=[]
    for sale in sales:
        best=None
        for payment in payments:
            if payment.id in used: continue
            expected=sale.amount-sale.tax_split-payment.tax_split
            diff=payment.amount-expected
            score=0.0; reasons=[]
            if sale.reference and sale.reference == payment.reference:
                score+=60; reasons.append("same reference")
            if abs(diff) <= tolerance:
                score+=30; reasons.append("amount matches after split tax")
            elif abs(diff) <= max(Decimal("2"), sale.amount*Decimal("0.05")):
                score+=15; reasons.append("amount close")
            days=abs((payment.day-sale.day).days)
            if days==0: score+=10; reasons.append("same day")
            elif days<=3: score+=6; reasons.append("within 3 days")
            name_score=SequenceMatcher(None,normalize(sale.name),normalize(payment.name)).ratio()
            if name_score>=0.55:
                score+=round(name_score*20,1); reasons.append("similar payer name")
            if best is None or score>best[0]: best=(score,payment,diff,reasons)
        if best and best[0]>=40:
            score,payment,diff,reasons=best
            used.add(payment.id)
            matches.append(Match(sale.id,payment.id,score,", ".join(reasons),diff))
    matched_sales={m.sale_id for m in matches}
    return {
        "matches":[asdict(m) | {"difference":str(m.difference)} for m in matches],
        "unmatched_sales":[asdict(s) | {"day":s.day.isoformat(),"amount":str(s.amount),"tax_split":str(s.tax_split)} for s in sales if s.id not in matched_sales],
        "unmatched_payments":[asdict(p) | {"day":p.day.isoformat(),"amount":str(p.amount),"tax_split":str(p.tax_split)} for p in payments if p.id not in used],
        "summary":{"sales":len(sales),"payments":len(payments),"matched":len(matches),"unmatched_sales":len(sales)-len(matches),"unmatched_payments":len(payments)-len(used)}
    }

TAX_FIELDS = ("cbs", "ibs", "imposto seletivo", "pis", "cofins", "icms", "iss", "ipi")

def read_tax_ledger(path: str | Path) -> list[dict]:
    rows=[]
    with open(path, newline="", encoding="utf-8-sig") as f:
        sample=f.read(2048); f.seek(0)
        dialect=csv.Sniffer().sniff(sample, delimiters=",;") if sample else csv.excel
        for i,row in enumerate(csv.DictReader(f,dialect=dialect),1):
            low={normalize(k):(v or "") for k,v in row.items() if k}
            kind=normalize(low.get("tipo") or low.get("kind") or "venda")
            direction="entrada" if kind in ("compra","entrada","purchase","in") else "saida"
            taxes={tax:money(low.get(tax,"0")) for tax in TAX_FIELDS}
            rows.append({
                "id":low.get("id") or str(i),
                "day":parse_day(low.get("data") or low.get("date") or ""),
                "direction":direction,
                "partner":low.get("cliente") or low.get("fornecedor") or low.get("nome") or "",
                "gross":money(low.get("valor bruto") or low.get("valor") or low.get("gross") or "0"),
                "taxes":taxes,
                "split_retained":money(low.get("split retido") or low.get("imposto split") or "0"),
            })
    return rows

def tax_summary(rows: list[dict]) -> dict:
    taxes={}
    for tax in TAX_FIELDS:
        debit=sum((r["taxes"][tax] for r in rows if r["direction"]=="saida"),Decimal("0"))
        credit=sum((r["taxes"][tax] for r in rows if r["direction"]=="entrada"),Decimal("0"))
        taxes[tax]={"sales_debit":str(debit),"purchase_credit":str(credit),"net":str(debit-credit)}
    sales=sum((r["gross"] for r in rows if r["direction"]=="saida"),Decimal("0"))
    purchases=sum((r["gross"] for r in rows if r["direction"]=="entrada"),Decimal("0"))
    total_tax=sum((sum(r["taxes"].values(),Decimal("0")) for r in rows if r["direction"]=="saida"),Decimal("0"))
    split=sum((r["split_retained"] for r in rows),Decimal("0"))
    rate=(total_tax/sales*Decimal("100")) if sales else Decimal("0")
    return {
        "sales_gross":str(sales),"purchases_gross":str(purchases),
        "sales_tax_total":str(total_tax),"effective_tax_rate_percent":str(rate.quantize(Decimal("0.01"))),
        "split_retained":str(split),"taxes":taxes,
        "alerts":[
            "Split retained is cash already separated at payment. Do not pay it again without checking the tax guide.",
            "Purchase credits only count when the fiscal document and tax rules allow credit. Confirm with accounting.",
        ],
    }

# FechaCaixa
# Autor: Klinger Machado Henrique
# Copyright (c) 2026 Klinger Machado Henrique
# Licença MIT

from decimal import Decimal
from fechacaixa.core import Entry, reconcile
from datetime import date

def test_split_tax_match():
    sale=Entry("1",date(2026,12,20),Decimal("1000"),"Padaria Sol",reference="TX1",tax_split=Decimal("10"))
    pay=Entry("P1",date(2026,12,20),Decimal("990"),"Padaria Sol",reference="TX1")
    result=reconcile([sale],[pay])
    assert result["summary"]["matched"]==1
    assert result["matches"][0]["difference"]=="0"

from fechacaixa.tax_rules import classify_product, product_tax

def test_iogurte_reducao_60():
    rule=classify_product("0403.20.00","200034")
    assert rule["reduction_percent"]==Decimal("60")
    tax=product_tax(Decimal("100"),Decimal("10.5"),Decimal("0"),rule["reduction_percent"])
    assert tax["cbs"]==Decimal("4.20")

def test_cesta_zero():
    rule=classify_product("1006.30.21","200003")
    assert rule["reduction_percent"]==Decimal("100")

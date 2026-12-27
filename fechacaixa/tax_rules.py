# FechaCaixa
# Autor: Klinger Machado Henrique
# Copyright (c) 2026 Klinger Machado Henrique
# Licença MIT

from __future__ import annotations
from decimal import Decimal
import re

ZERO_CESTA_PREFIXES = ("1006.20","1006.30","1006.40","0401.","0402.","1517.10","0713.33","0713.35")
ZERO_HORTI_PREFIXES = ("0407.2","07.01","07.02","07.03","07.04","07.05","07.06","07.07","07.08","07.09","07.10","07.14","08.03","08.04","08.05","08.06","08.07","08.08","08.09","08.10","08.11")
REDUCTION_60_NCM = {
    "0403.20.00":"Iogurte e leite fermentado, Anexo VII",
    "1507.90":"Óleo de soja, Anexo VII",
    "1905.90.10":"Pão de forma, Anexo VII",
    "3306.10.00":"Creme dental, Anexo VIII",
    "3401.11.90":"Sabão de toucador, Anexo VIII",
    "3401.19.00":"Sabão em barra, Anexo VIII",
    "9619.00.00":"Fraldas, Anexo VIII",
}
CCLASS = {
    "200003":("Cesta Básica Nacional",Decimal("100")),
    "200014":("Hortícolas, frutas e ovos",Decimal("100")),
    "200034":("Alimentos Anexo VII",Decimal("60")),
    "200035":("Higiene e limpeza Anexo VIII",Decimal("60")),
    "200036":("Produto in natura",Decimal("60")),
    "200013":("Saúde menstrual",Decimal("100")),
}

def classify_product(ncm: str = "", cclass: str = "", selective: bool = False) -> dict:
    code=(cclass or "").strip()
    if code in CCLASS:
        label,reduction=CCLASS[code]
        return {"category":label,"reduction_percent":reduction,"basis":f"cClassTrib {code}","selective_tax":selective,"confidence":"high"}
    ncm=(ncm or "").strip()
    if any(ncm.startswith(p) for p in ZERO_CESTA_PREFIXES):
        return {"category":"Cesta Básica Nacional","reduction_percent":Decimal("100"),"basis":"NCM starter rule, Anexo I","selective_tax":selective,"confidence":"review"}
    if any(ncm.startswith(p) for p in ZERO_HORTI_PREFIXES):
        return {"category":"Hortícolas, frutas e ovos","reduction_percent":Decimal("100"),"basis":"NCM starter rule, Anexo XV","selective_tax":selective,"confidence":"review"}
    for prefix,label in REDUCTION_60_NCM.items():
        if ncm.startswith(prefix):
            return {"category":label,"reduction_percent":Decimal("60"),"basis":"NCM starter rule","selective_tax":selective,"confidence":"review"}
    return {"category":"Alíquota cheia ou regime não identificado","reduction_percent":Decimal("0"),"basis":"No starter rule matched","selective_tax":selective,"confidence":"review"}

def product_tax(amount: Decimal, cbs_rate: Decimal, ibs_rate: Decimal, reduction_percent: Decimal) -> dict:
    factor=(Decimal("100")-reduction_percent)/Decimal("100")
    cbs=(amount*cbs_rate/Decimal("100")*factor).quantize(Decimal("0.01"))
    ibs=(amount*ibs_rate/Decimal("100")*factor).quantize(Decimal("0.01"))
    return {"cbs":cbs,"ibs":ibs,"total":cbs+ibs,"effective_rate_percent":(cbs_rate+ibs_rate)*factor}

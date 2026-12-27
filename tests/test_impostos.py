# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

from decimal import Decimal

import pytest

from fechacaixa.impostos import analisar_produtos, calcular, classificar, resumir_impostos
from fechacaixa.leitura import ler_impostos


@pytest.mark.parametrize("ncm, reducao", [
    ("1006.30.21", 100), ("10063021", 100), ("0701.90.00", 100), ("0803.90.00", 100), ("0407.21.00", 100),
    ("0403.20.00", 60), ("1507.90.11", 60), ("3306.10.00", 60), ("2202.10.00", 0),
    ("0709.51.00", None), ("0201.10.00", None), ("1905.90.90", None), ("0701", None), ("", None),
])
def test_ncm(ncm, reducao):
    regra = classificar(ncm)
    assert regra["reducao"] == reducao
    assert regra["confianca"] == "revisar"


def test_cclasstrib_tem_prioridade():
    assert classificar("0403.20.00", "200034")["confianca"] == "alta"
    conflito = classificar("1006.30.21", "200034")
    assert conflito["confianca"] == "revisar" and "100%" in conflito["observacao"]
    assert classificar("1006.30.21", "999999")["reducao"] is None


def test_calculo():
    r = calcular(Decimal("100"), Decimal("60"))
    assert (r["cbs"], r["ibs"]) == (Decimal("0.36"), Decimal("0.04"))
    assert calcular(Decimal("0.50"), Decimal(0), Decimal(1), Decimal(1))["cbs"] == Decimal("0.01")


def test_produto_indefinido_nao_recebe_imposto():
    p = analisar_produtos([{"produto": "Picanha", "ncm": "0201.30.00", "cclasstrib": "", "valor": Decimal(100)}])
    assert p[0]["cbs"] is None


def test_resumo():
    r = resumir_impostos(ler_impostos(
        b"tipo;data;valor;CBS;split retido\nvenda;20/12/2026;1.000,00;9,00;10,00\ncompra;20/12/2026;500,00;4,50;5,00\n"
    ).itens)
    assert r["tributos"] == {"cbs": {"debito": 9, "credito": Decimal("4.5"), "saldo": Decimal("4.5")}}
    assert (r["split_retido"], r["carga_percentual"]) == (10, Decimal("0.90"))

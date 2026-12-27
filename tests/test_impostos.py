# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

from datetime import date
from decimal import Decimal

import pytest

from fechacaixa.impostos import analisar_produtos, calcular, classificar, escolher_aliquotas, resumir_impostos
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
    r = calcular(Decimal("100"), Decimal("60"), Decimal("0.9"), Decimal("0.1"))
    assert (r["cbs"], r["ibs"]) == (Decimal("0.36"), Decimal("0.04"))
    assert calcular(Decimal("0.50"), Decimal(0), Decimal(1), Decimal(1))["cbs"] == Decimal("0.01")


def test_produto_indefinido_nao_recebe_imposto():
    p = analisar_produtos([{"produto": "Picanha", "ncm": "0201.30.00", "cclasstrib": "", "valor": Decimal(100)}], Decimal(1), Decimal(1))
    assert p[0]["cbs"] is None


def test_resumo():
    r = resumir_impostos(ler_impostos(
        b"tipo;data;valor;CBS;split retido\nvenda;20/12/2026;1.000,00;9,00;10,00\ncompra;20/12/2026;500,00;4,50;5,00\n"
    ).itens)
    assert r["tributos"] == {"cbs": {"debito": 9, "credito": Decimal("4.5"), "saldo": Decimal("4.5")}}
    assert (r["split_retido"], r["carga_percentual"]) == (10, Decimal("0.90"))


@pytest.mark.parametrize("ano, cbs", [(2026, "0.9"), (2027, "10.4")])
def test_aliquota_segue_o_ano_das_vendas(ano, cbs):
    aliquotas, avisos = escolher_aliquotas([date(ano, 1, 2)], hoje=date(2027, 1, 3))
    assert (aliquotas["cbs"], aliquotas["ibs"], avisos) == (Decimal(cbs), Decimal("0.1"), [])


def test_ano_sem_aliquota_nao_inventa_valor():
    aliquotas, avisos = escolher_aliquotas([date(2028, 1, 2)], hoje=date(2028, 1, 3))
    assert aliquotas["cbs"] is None and len(avisos) == 2
    produto = {"produto": "X", "ncm": "2202.10.00", "cclasstrib": "", "valor": Decimal(10)}
    assert analisar_produtos([produto], aliquotas["cbs"], aliquotas["ibs"])[0]["cbs"] is None
    assert escolher_aliquotas([date(2028, 1, 2)], Decimal(9), Decimal(1), date(2027, 1, 1))[1] == []


def test_virada_do_ano_avisa():
    aliquotas, avisos = escolher_aliquotas([date(2026, 12, 31), date(2027, 1, 1)], hoje=date(2027, 1, 2))
    assert aliquotas["ano"] == 2027 and "anos diferentes" in avisos[0]

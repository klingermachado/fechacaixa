# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

from datetime import date
from decimal import Decimal

import pytest

from fechacaixa.leitura import ArquivoInvalido, ler_data, ler_impostos, ler_lancamentos, ler_valor


@pytest.mark.parametrize("texto, esperado", [
    ("1000", "1000.00"), ("1.000", "1000.00"), ("1.234.567", "1234567.00"),
    ("1.234,56", "1234.56"), ("1,234.56", "1234.56"), ("R$\u00a01.500,00", "1500.00"),
    ("1234.5", "1234.50"), ("0.900", "0.90"), ("10,8350", "10.84"),
    ("(50,00)", "-50.00"), ("-50,00", "-50.00"), ("50,00-", "-50.00"), ("50,00 D", "-50.00"),
])
def test_valor(texto, esperado):
    assert ler_valor(texto) == Decimal(esperado)


@pytest.mark.parametrize("texto", ["", "abc", "NaN", "Infinity", "1e9", "1,234", "1.23.4", "-", "9" * 40])
def test_valor_recusado(texto):
    with pytest.raises(ValueError):
        ler_valor(texto)


@pytest.mark.parametrize("texto", ["2026-12-20", "20/12/2026", "20-12-2026", "20/12/26", "20/12/2026 14:30", "2026-12-20T08:00:00"])
def test_data(texto):
    assert ler_data(texto) == date(2026, 12, 20)


@pytest.mark.parametrize("texto", ["", "31/02/2026", "ontem"])
def test_data_recusada(texto):
    with pytest.raises(ValueError):
        ler_data(texto)


def test_latin1_e_cabecalho_com_unidade():
    dados = "ID;Data;Descrição;Valor (R$)\n1;20/12/2026;João;10,00\n".encode("latin-1")
    item = ler_lancamentos(dados, "venda").itens[0]
    assert (item.nome, item.valor) == ("João", Decimal("10.00"))


def test_linha_ruim_nao_vira_zero_nem_hoje():
    dados = b"id;data;valor\n1;20/12/2026;abc\n2;99/99/2026;10,00\n3;20/12/2026;10,00\n"
    leitura = ler_lancamentos(dados, "venda")
    assert [x.id for x in leitura.itens] == ["3"]
    assert [x.linha for x in leitura.rejeitadas] == [2, 3]


def test_virgula_decimal_em_csv_com_virgula():
    leitura = ler_lancamentos(b"id,data,valor\n1,20/12/2026,1000,50\n", "venda")
    assert not leitura.itens
    assert "separador" in leitura.rejeitadas[0].motivo


@pytest.mark.parametrize("dados", [b"", b"\n\n", b"id;cliente\n1;Ana\n", b"PK\x03\x04\x00\x00", b"id;data;valor;valor\n"])
def test_arquivo_invalido(dados):
    with pytest.raises(ArquivoInvalido):
        ler_lancamentos(dados, "venda")


def test_tipo_desconhecido_nao_vira_venda():
    leitura = ler_impostos("tipo;data;valor\ndevolução;20/12/2026;10,00\n".encode())
    assert not leitura.itens and len(leitura.rejeitadas) == 1

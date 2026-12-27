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


def test_titulo_antes_do_cabecalho():
    dados = "Extrato, conta 123\r\nPeríodo;dezembro\r\n\r\nData;Histórico;Valor\r\n20/12/2026;Ana;10,00\r\nxx;Bia;5,00\r\n"
    leitura = ler_lancamentos(dados.encode("latin-1"), "pagamento")
    assert (leitura.itens[0].nome, leitura.itens[0].valor) == ("Ana", 10)
    assert leitura.rejeitadas[0].linha == 6


OFX = """OFXHEADER:100
<OFX><BANKTRANLIST>
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261220120000[-3:BRT]<TRNAMT>1234.50<FITID>A1<MEMO>PIX JOSÉ &amp; FILHOS
</STMTTRN>
<STMTTRN>
<DTPOSTED>20261221</DTPOSTED>
<TRNAMT>-5,90</TRNAMT>
<FITID>A2</FITID>
<NAME>Tarifa</NAME>
</STMTTRN>
<STMTTRN><DTPOSTED>20261399<TRNAMT>1.00<FITID>A3</STMTTRN>
</BANKTRANLIST></OFX>"""


def test_ofx():
    leitura = ler_lancamentos(OFX.encode("cp1252"), "pagamento")
    assert [(x.id, x.dia.day, x.valor, x.nome) for x in leitura.itens] == [
        ("A1", 20, Decimal("1234.50"), "PIX JOSÉ & FILHOS"), ("A2", 21, Decimal("-5.90"), "Tarifa"),
    ]
    assert len(leitura.rejeitadas) == 1


def test_ofx_no_lugar_errado():
    with pytest.raises(ArquivoInvalido, match="Pagamentos"):
        ler_lancamentos(OFX.encode(), "venda")
    with pytest.raises(ArquivoInvalido):
        ler_lancamentos(b"<OFX></OFX>", "pagamento")


def test_extrato_com_saldo_e_coluna_dc():
    dados = b"data;historico;valor;D/C\n20/12/2026;Ana;100,00;C\n20/12/2026;Tarifa;5,00;D\n20/12/2026;SALDO DO DIA;900,00;C\n"
    leitura = ler_lancamentos(dados, "pagamento")
    assert [x.valor for x in leitura.itens] == [100, -5]
    assert len(leitura.avisos) == 1


def test_referencia_em_notacao_cientifica():
    leitura = ler_lancamentos(b"id;data;valor;nsu\n1;20/12/2026;10,00;1,23E+11\n", "venda")
    assert leitura.itens[0].referencia == "" and len(leitura.avisos) == 1


@pytest.mark.parametrize("linhas", [
    '1;20/12/2026;"Ana;10,00\n2;20/12/2026;Bia;10,00\n',
    '1;20/12/2026;"Ana;10,00\n2;20/12/2026;"Bia;10,00\n',
    "1;01/02/2026;Ana;10,00\n2;12/20/2026;Bia;10,00\n",
])
def test_arquivo_que_engana_e_recusado(linhas):
    with pytest.raises(ArquivoInvalido):
        ler_lancamentos(("id;data;cliente;valor\n" + linhas).encode(), "venda")


def test_mil_ambiguo_em_arquivo_com_ponto_decimal():
    leitura = ler_lancamentos(b"id;data;valor\n1;20/12/2026;10.50\n2;20/12/2026;10.000\n", "venda")
    assert len(leitura.itens) == len(leitura.rejeitadas) == 1


def test_ano_absurdo():
    with pytest.raises(ValueError, match="ano"):
        ler_data("20/12/0026")


def test_ofx_junta_nome_e_memo_e_respeita_debito():
    texto = b"<OFX><STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261220<TRNAMT>7.00<FITID>1<NAME>PIX ENVIADO<MEMO>ANA</STMTTRN></OFX>"
    x = ler_lancamentos(texto, "pagamento").itens[0]
    assert (x.nome, x.valor) == ("PIX ENVIADO ANA", -7)


def test_credito_e_debito_em_colunas_separadas():
    dados = "data;histórico;crédito;débito\n20/12/2026;Ana;100,00;\n20/12/2026;Tarifa;0,00;5,00\n20/12/2026;X;1,00;1,00\n20/12/2026;Y;;\n"
    leitura = ler_lancamentos(dados.encode(), "pagamento")
    assert [x.valor for x in leitura.itens] == [100, -5]
    assert len(leitura.rejeitadas) == 2

# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

import random
from datetime import date, timedelta
from decimal import Decimal

import pytest

from fechacaixa.conciliacao import conciliar, semelhanca
from fechacaixa.leitura import Lancamento

DIA = date(2026, 12, 20)


def item(id, valor, nome="", ref="", split="0", dias=0):
    return Lancamento(id, DIA + timedelta(dias), Decimal(valor), nome, "", ref, Decimal(split))


def unico(vendas, pagamentos):
    vinculos = conciliar(vendas, pagamentos)["vinculos"]
    assert len(vinculos) == 1
    return vinculos[0]


@pytest.mark.parametrize("split_venda, split_pagamento", [("10", "0"), ("0", "10"), ("10", "10")])
@pytest.mark.parametrize("ref", ["TX1001", ""])
def test_split_descontado_uma_vez(split_venda, split_pagamento, ref):
    v = unico([item("1", "1000", "Padaria Sol", ref, split_venda)],
              [item("P1", "990", "PADARIA SOL LTDA", ref, split_pagamento)])
    assert (v.situacao, v.diferenca) == ("conciliado", 0)


def test_mesma_referencia_com_valor_menor_e_divergente():
    v = unico([item("1", "1000", "Ana", "TX1001")], [item("P1", "10", "Ana", "TX1001")])
    assert (v.situacao, v.diferenca) == ("divergente", Decimal("-990"))


def test_nome_diferente_exige_revisao():
    v = unico([item("1", "100", "Padaria Sol")], [item("P1", "100", "Zeca Tintas")])
    assert v.situacao == "revisar"


def test_dois_pagamentos_para_uma_venda():
    v = unico([item("1", "1000", ref="TX1001")],
              [item("P1", "400", ref="TX1001"), item("P2", "600", ref="tx-1001")])
    assert v.situacao == "conciliado" and len(v.pagamentos) == 2


def test_pagamento_em_dobro_aparece():
    v = unico([item("1", "100", ref="TX1001")],
              [item("P1", "100", ref="TX1001"), item("P2", "100", ref="TX1001")])
    assert (v.situacao, v.diferenca) == ("divergente", 100)


def test_ids_repetidos_nao_somem():
    r = conciliar([item("1", "100", "Ana Lima"), item("1", "999", "Bia Souza")], [item("X", "100", "Ana Lima")])
    assert r["resumo"]["conciliado"] == 1
    assert [v.valor for v in r["vendas_em_aberto"]] == [999]
    assert r["ids_repetidos"]["vendas"] == ["1"]


def test_ordem_do_arquivo_nao_rouba_pagamento():
    v = unico([item("1", "100", "Zeta"), item("2", "100", "Loja Rio", "TX77")], [item("P", "100", "Loja Rio", "TX77")])
    assert v.vendas[0].id == "2"


def test_empate_exige_revisao():
    r = conciliar([item("1", "100", "Ana Lima"), item("2", "100", "Ana Lima")], [item("P", "100", "Ana Lima")])
    assert (r["resumo"]["revisar"], r["resumo"]["em_aberto"]) == (1, 1)


def test_referencias_diferentes_exigem_revisao():
    v = unico([item("1", "100", "Ana Lima", "TX11")], [item("P", "100", "Ana Lima", "TX99")])
    assert v.situacao == "revisar"


def test_taxa_de_cartao_vai_para_revisao():
    v = unico([item("1", "480", "Loja Rio")], [item("P", "465.60", "Loja Rio", dias=1)])
    assert (v.situacao, v.diferenca) == ("revisar", Decimal("-14.40"))


def test_referencia_generica_e_ignorada():
    r = conciliar([item("1", "100", "Ana", "000")], [item("P", "900", "Bia", "000")])
    assert not r["vinculos"]


def test_estorno_fica_fora():
    r = conciliar([], [item("T", "-5", "Tarifa")])
    assert r["resumo"]["pagamentos"] == 0
    assert len(r["estornos_e_saidas"]["pagamentos"]) == 1


def test_totais_fecham():
    vendas = [item(str(i), str(10 + i % 7), f"Cliente {i % 5}", dias=i % 20) for i in range(60)]
    pagamentos = [item(f"P{i}", str(10 + i % 6), f"Cliente {i % 4}", dias=i % 25) for i in range(50)]
    s = conciliar(vendas, pagamentos)["resumo"]
    assert s["valor_vendas"] == sum(s[f"valor_{k}"] for k in ("conciliado", "revisar", "divergente", "em_aberto"))


def test_semelhanca():
    assert semelhanca("Padaria Sol", "PADARIA SOL LTDA") == 1
    assert semelhanca("Maria Souza", "Maria Oliveira Souza") > 0.9
    assert semelhanca("Padaria Sol", "Padaria Lua") < 0.9
    assert semelhanca("", "") == 0


def cartao(id, valor, nome="", ref="", dias=0, forma="Cartão de crédito"):
    return Lancamento(id, DIA + timedelta(dias), Decimal(valor), nome, forma, ref)


def test_estorno_com_mesma_referencia():
    r = conciliar([item("1", "100", "Ana", "TX1001")],
                  [item("P", "100", "Ana", "TX1001"), item("E", "-100", "Ana", "TX1001", dias=1)])
    v = r["vinculos"][0]
    assert (v.situacao, v.diferenca) == ("divergente", -100)
    assert "estorno de R$ 100,00" in v.motivos
    assert not r["estornos_e_saidas"]["pagamentos"]


def test_venda_cancelada_e_estornada_fecha():
    r = conciliar([item("1", "100", ref="TX1001"), item("D", "-100", ref="TX1001")],
                  [item("P", "100", ref="TX1001"), item("E", "-100", ref="TX1001")])
    assert r["vinculos"][0].situacao == "conciliado"
    assert r["resumo"]["valor_conciliado"] == r["resumo"]["valor_vendas"] == 100


def test_venda_cancelada_sem_estorno_e_divergente():
    v = unico([item("1", "100", ref="TX1001"), item("D", "-100", ref="TX1001")], [item("P", "100", ref="TX1001")])
    assert (v.situacao, v.diferenca) == ("divergente", 100)


def test_estorno_sem_referencia_tira_do_conciliado():
    vendas = [item("1", "100", "Ana Lima"), item("2", "80", "Bia Souza")]
    pagamentos = [item("P1", "100", "Ana Lima"), item("P2", "80", "Bia Souza"), item("E", "-100", "Ana Lima", dias=5)]
    situacoes = {v.vendas[0].id: v.situacao for v in conciliar(vendas, pagamentos)["vinculos"]}
    assert situacoes == {"1": "revisar", "2": "conciliado"}


def test_taxa_de_cartao_com_mesmo_nsu():
    v = unico([cartao("1", "480", ref="NSU123")], [cartao("P", "465.60", "CIELO", "NSU123", 1)])
    assert v.situacao == "conciliado" and "taxa de cartão de 3,00%" in v.motivos
    assert unico([cartao("1", "480", ref="NSU123")], [cartao("P", "400", ref="NSU123")]).situacao == "divergente"
    assert unico([item("1", "480", ref="TX1234")], [item("P", "465.60", ref="TX1234")]).situacao == "divergente"


def test_taxa_configuravel():
    args = [cartao("1", "100", ref="NSU123")], [cartao("P", "92", ref="NSU123")]
    assert conciliar(*args)["vinculos"][0].situacao == "divergente"
    assert conciliar(*args, Decimal(10))["vinculos"][0].situacao == "conciliado"


def test_lote_de_cartao_vai_para_revisao():
    vendas = [cartao("1", "100", "Ana"), cartao("2", "50", "Bia"), item("3", "30", "Caio"), cartao("4", "70", dias=5)]
    r = conciliar(vendas, [item("P", "145.50", "CIELO SA", dias=1)])
    v = r["vinculos"][0]
    assert {x.id for x in v.vendas} == {"1", "2"}
    assert (v.situacao, v.diferenca) == ("revisar", Decimal("-4.50"))
    assert [x.id for x in r["vendas_em_aberto"]] == ["3", "4"]


def test_lote_separa_debito_de_credito():
    vendas = [cartao("1", "100"), cartao("2", "50"), cartao("3", "40", forma="Cartão de débito")]
    r = conciliar(vendas, [item("P1", "145.50", "STONE", dias=1), item("P2", "39.20", "STONE", dias=1)])
    assert sorted(len(v.vendas) for v in r["vinculos"]) == [1, 2]


def test_deposito_da_maquininha_nao_quita_pix():
    vendas = [Lancamento("1", DIA, Decimal(150), "Ana", "Pix")]
    assert not conciliar(vendas, [item("P", "150", "CIELO")])["vinculos"]


def test_credito_em_conta_nao_aceita_taxa_de_cartao():
    vendas, pagamentos = [cartao("1", "480", ref="TX1234", forma="Crédito em conta")], [item("P", "465.60", ref="TX1234")]
    assert unico(vendas, pagamentos).situacao == "divergente"


@pytest.mark.parametrize("a, b", [
    ("João Silva", "José Silva"), ("Loja Centro 1", "Loja Centro 2"), ("Loja Rio", "Loja Rio 2"),
    ("Consumidor Final", "Consumidor Final"), ("", ""),
])
def test_nome_sem_certeza_exige_revisao(a, b):
    assert unico([item("1", "100", a)], [item("P", "100", b)]).situacao == "revisar"


def test_referencia_sem_zeros_a_esquerda():
    assert unico([item("1", "100", ref="000123")], [item("P", "100", ref="123")]).situacao == "conciliado"


def test_lote_com_vendas_que_tem_nsu():
    v = unico([cartao("1", "100", ref="NSU111"), cartao("2", "50", ref="NSU222")], [item("P", "145.50", "CIELO", dias=1)])
    assert len(v.vendas) == 2 and v.situacao == "revisar"


@pytest.mark.parametrize("nome", ["", "Ana Lima"])
def test_muitas_vendas_iguais(nome):
    itens = [item(str(i), "10", nome) for i in range(20_000)]
    assert conciliar(itens, itens)["resumo"]["revisar"] == 20_000


def sortear(prefixo, sorteio):
    return [
        Lancamento(
            f"{prefixo}{i}", DIA + timedelta(sorteio.randrange(12)), Decimal(sorteio.choice([10, 20, -10, 0, 97, 100, 150])),
            sorteio.choice(["Ana Lima", "Ana Lira", "Bia Souza", "", "CIELO", "Loja 1"]),
            sorteio.choice(["", "Pix", "Cartão", "Boleto"]), sorteio.choice(["", "", "TX100", "TX200", "NSU300"]),
        )
        for i in range(25)
    ]


@pytest.mark.parametrize("semente", range(40))
def test_nada_se_perde_e_a_ordem_nao_importa(semente):
    sorteio = random.Random(semente)  # noqa: S311
    vendas, pagamentos = sortear("V", sorteio), sortear("P", sorteio)
    r = conciliar(vendas, pagamentos)
    fora = r["estornos_e_saidas"]
    vistas = [x.id for v in r["vinculos"] for x in v.vendas] + [x.id for x in r["vendas_em_aberto"] + fora["vendas"]]
    vistos = [x.id for v in r["vinculos"] for x in v.pagamentos]
    vistos += [x.id for x in r["pagamentos_sem_identificacao"] + fora["pagamentos"]]
    assert sorted(vistas) == sorted(x.id for x in vendas)
    assert sorted(vistos) == sorted(x.id for x in pagamentos)
    sorteio.shuffle(vendas)
    sorteio.shuffle(pagamentos)
    assert conciliar(vendas, pagamentos) == r


def com_doc(id, valor, nome, doc, dias=0):
    return Lancamento(id, DIA + timedelta(dias), Decimal(valor), nome, cpf_cnpj=doc)


@pytest.mark.parametrize("nome_v, doc_v, nome_p, doc_p, situacao", [
    ("Ana Lima", "11122233344", "Ana Lima", "99988877766", "revisar"),
    ("Ana Lima", "11122233344", "Ana Lima", "***222333**", "conciliado"),
    ("Ana Lima", "11122233344", "Ana Lima", "***999888**", "revisar"),
    ("Padaria Sol", "11222333000144", "JM Alimentos", "11222333000144", "conciliado"),
    ("Ana Lima", "", "Ana Lima", "11122233344", "conciliado"),
])
def test_cpf_cnpj(nome_v, doc_v, nome_p, doc_p, situacao):
    assert unico([com_doc("1", "100", nome_v, doc_v)], [com_doc("P", "100", nome_p, doc_p)]).situacao == situacao


def test_cpf_escolhe_o_homonimo_certo():
    vendas = [com_doc("1", "100", "Ana Lima", "11122233344"), com_doc("2", "100", "Ana Lima", "99988877766")]
    v = unico(vendas, [com_doc("P", "100", "Ana Lima", "99988877766")])
    assert (v.vendas[0].id, v.situacao) == ("2", "conciliado")


def test_estorno_parcial_sem_referencia():
    pagamentos = [item("P", "100", "Ana Lima"), item("E1", "-30", "ESTORNO Ana Lima", dias=2), item("E2", "-80", "Ana Lima", dias=3)]
    v = unico([item("1", "100", "Ana Lima")], pagamentos)
    assert v.situacao == "revisar"
    assert [m for m in v.motivos if "estorno" in m] == ["possível estorno parcial de R$ 30,00 em 22/12/2026 (E1)"]


def test_lote_do_fim_de_semana():
    vendas = [cartao("1", "100"), cartao("2", "50", dias=1), cartao("3", "70", dias=2), cartao("4", "500", dias=9)]
    v = unico(vendas, [item("P", "213.40", "STONE", dias=3)])
    assert {x.id for x in v.vendas} == {"1", "2", "3"}
    assert v.situacao == "revisar" and "20/12 a 22/12/2026" in v.motivos[0]


def test_lote_de_um_dia_tem_preferencia():
    vendas = [cartao("1", "100"), cartao("2", "100", dias=1), cartao("3", "2", dias=2)]
    v = unico(vendas, [item("P", "99", "STONE", dias=2)])
    assert len(v.vendas) == 1 and "há outro lote possível" in v.motivos

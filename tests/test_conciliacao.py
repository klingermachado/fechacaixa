# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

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

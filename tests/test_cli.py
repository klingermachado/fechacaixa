# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

import json
from pathlib import Path

from fechacaixa.cli import main

EXEMPLOS = Path(__file__).parent.parent / "examples"
BASE = [str(EXEMPLOS / "vendas.csv"), str(EXEMPLOS / "pagamentos.csv")]


def test_json(capsys):
    extras = ["--impostos", str(EXEMPLOS / "impostos.csv"), "--produtos", str(EXEMPLOS / "produtos.csv"), "--json"]
    assert main(BASE + extras) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["resumo"]["conciliado"] == 2
    assert r["resumo"]["valor_em_aberto"] == "900.00"
    assert r["impostos"]["tributos"]["cbs"]["saldo"] == "16.20"
    assert len(r["produtos"]) == 5


def test_texto(capsys):
    assert main(BASE) == 0
    assert "EM ABERTO   1004" in capsys.readouterr().out


def test_arquivo_inexistente(capsys):
    assert main(["nao-existe.csv", "tambem-nao.csv"]) == 2
    assert "Erro" in capsys.readouterr().err

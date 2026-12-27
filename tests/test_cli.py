# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

import json
import os
import subprocess
import sys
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


def test_saida_em_arquivo(tmp_path, capsys):
    destino = tmp_path / "resultado.json"
    assert main([*BASE, "--saida", str(destino)]) == 0
    assert "referência" in destino.read_bytes().decode("utf-8")
    assert "EM ABERTO" in capsys.readouterr().out


def test_terminal_do_windows(tmp_path):
    vendas = tmp_path / "vendas.csv"
    vendas.write_text("id;data;cliente;valor\n1;20/12/2026;José \U0001f600;99,00\n", encoding="utf-8")
    for extra in ([], ["--json"]):
        r = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "fechacaixa", str(vendas), BASE[1], *extra],
            capture_output=True, cwd=EXEMPLOS.parent, env={**os.environ, "PYTHONIOENCODING": "cp1252"}, check=False,
        )
        assert r.returncode == 0, r.stderr
        assert "José" in r.stdout.decode("utf-8" if extra else "cp1252")


def test_nao_sobrescreve_entrada_nem_aceita_arquivo_repetido(tmp_path, capsys):
    vendas = tmp_path / "vendas.csv"
    vendas.write_bytes(Path(BASE[0]).read_bytes())
    antes = vendas.read_bytes()
    assert main([str(vendas), BASE[1], "--saida", str(vendas)]) == 2
    assert vendas.read_bytes() == antes
    assert main([str(vendas), BASE[0]]) == 2
    assert "mesmo arquivo" in capsys.readouterr().err


def test_cpf_nao_aparece_no_json(tmp_path, capsys):
    vendas = tmp_path / "vendas.csv"
    vendas.write_text("id;data;cliente;CPF/CNPJ;valor\n1;20/12/2026;Ana;111.222.333-44;5,00\n", encoding="utf-8")
    assert main([str(vendas), BASE[1], "--json"]) == 0
    saida = capsys.readouterr().out
    assert "111" not in saida and "cpf" not in saida

# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

import socket
import threading
from http.client import HTTPConnection

import pytest

from fechacaixa.web import LIMITE, Servidor, Tela

VENDAS = "id;data;cliente;valor\n1;20/12/2026;<script>x</script> João;10,00\n".encode("latin-1")
PAGAMENTOS = b"id;data;pagador;valor\r\nP1;20/12/2026;Joao;10,00\r\n"


@pytest.fixture
def porta():
    servidor = Servidor(("127.0.0.1", 0), Tela)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield servidor.server_address[1]
    servidor.shutdown()
    servidor.server_close()


def pedir(porta, metodo="GET", caminho="/", corpo=None, **cabecalhos):
    con = HTTPConnection("127.0.0.1", porta, timeout=5)
    con.request(metodo, caminho, corpo, {k.replace("_", "-"): v for k, v in cabecalhos.items()})
    resposta = con.getresponse()
    texto = resposta.read().decode()
    con.close()
    return resposta, texto


def enviar(porta, arquivos, **cabecalhos):
    corpo = b"".join(
        f'--lim\r\nContent-Disposition: form-data; name="{n}"; filename="{n}.csv"\r\n'
        "Content-Type: text/csv\r\n\r\n".encode() + d + b"\r\n" for n, d in arquivos.items()
    ) + b"--lim--\r\n"
    return pedir(porta, "POST", "/", corpo, Content_Type="multipart/form-data; boundary=lim", **cabecalhos)


def test_pagina_abre(porta):
    resposta, texto = pedir(porta)
    assert resposta.status == 200 and "<form" in texto
    assert "unsafe" not in resposta.getheader("Content-Security-Policy")
    assert pedir(porta, caminho="/estilo.css")[0].status == 200
    assert pedir(porta, caminho="/../etc/passwd")[0].status == 404


def test_envio_escapa_html(porta):
    resposta, texto = enviar(porta, {"vendas": VENDAS, "pagamentos": PAGAMENTOS})
    assert resposta.status == 200
    assert "<script>" not in texto and "&lt;script&gt;" in texto and "João" in texto


def test_erros_de_envio(porta):
    assert enviar(porta, {"vendas": VENDAS})[0].status == 400
    resposta, texto = enviar(porta, {"vendas": b"a;b\n1;2\n", "pagamentos": PAGAMENTOS})
    assert resposta.status == 400 and "Vendas: falta a coluna" in texto
    assert pedir(porta, "POST", "/", b"", Content_Length="-1")[0].status == 400
    assert pedir(porta, "POST", "/", b"x" * (LIMITE + 1))[0].status == 413


def test_outro_site_e_bloqueado(porta):
    assert pedir(porta, Host="malicioso.example")[0].status == 403
    arquivos = {"vendas": VENDAS, "pagamentos": PAGAMENTOS}
    assert enviar(porta, arquivos, Origin="https://malicioso.example")[0].status == 403
    assert enviar(porta, arquivos, Origin=f"http://127.0.0.1:{porta}")[0].status == 200


def test_conexao_parada_nao_trava(porta):
    with socket.create_connection(("127.0.0.1", porta)):
        assert pedir(porta)[0].status == 200

# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

import sys
import webbrowser
from email.parser import BytesParser
from email.policy import default
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .fechamento import fechar, percentual, reais
from .leitura import ArquivoInvalido

PORTA = 8765
LIMITE = 10 * 1024 * 1024
CAMPOS = ("vendas", "pagamentos", "impostos", "produtos")

CSS = """
:root{--fundo:#f6f7f5;--papel:#fff;--texto:#1d2420;--suave:#5d6761;--linha:#dde2de;--verde:#176b3a;--ambar:#8a5a00;--vermelho:#a32a1c}
@media(prefers-color-scheme:dark){:root{--fundo:#141816;--papel:#1d2320;--texto:#e8ece9;--suave:#a3ada7;--linha:#333c37;--verde:#6cc48f;--ambar:#e0b04c;--vermelho:#ee8a7c}}
*{box-sizing:border-box}
body{margin:0;background:var(--fundo);color:var(--texto);font:16px/1.5 system-ui,sans-serif}
main{max-width:1040px;margin:0 auto;padding:32px 20px 64px}
h1{margin:0;font-size:28px}h2{margin:36px 0 10px;font-size:19px}p{margin:6px 0;color:var(--suave)}
form{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px;margin-top:22px;padding:20px;background:var(--papel);border:1px solid var(--linha);border-radius:8px}
label{font-weight:600}label small{display:block;font-weight:400;color:var(--suave)}input{display:block;width:100%;margin-top:8px;color:inherit;font:inherit;font-size:14px}
button{place-self:end start;padding:11px 20px;border:0;border-radius:6px;background:#176b3a;color:#fff;font:inherit;font-weight:600;cursor:pointer}
button:focus-visible,input:focus-visible{outline:3px solid var(--ambar);outline-offset:2px}
dl{display:flex;flex-wrap:wrap;gap:1px;margin:0;background:var(--linha);border:1px solid var(--linha)}
dl div{flex:1 1 auto;min-width:130px;padding:12px 14px;background:var(--papel)}dt{font-size:14px;color:var(--suave)}dd{margin:0;white-space:nowrap;font-size:18px;font-weight:600;font-variant-numeric:tabular-nums}dd small{display:block;font-size:14px;font-weight:400}
.rolagem{overflow-x:auto;background:var(--papel);border:1px solid var(--linha)}
table{width:100%;border-collapse:collapse;font-size:15px}th,td{padding:9px 12px;border-bottom:1px solid var(--linha);text-align:left;vertical-align:top}tr:last-child td{border-bottom:0}th.n{text-align:right}th{font-size:14px;color:var(--suave)}
.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.conciliado,.alta{color:var(--verde);font-weight:600}.revisar{color:var(--ambar);font-weight:600}.divergente,.erro{color:var(--vermelho);font-weight:600}
"""

PAGINA = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>FechaCaixa</title><link rel="stylesheet" href="/estilo.css"></head><body><main>
<h1>FechaCaixa</h1><p>Os arquivos são processados neste computador e não são gravados.</p>
<form method="post" action="/" enctype="multipart/form-data">
<label>Vendas<small>CSV do ERP ou planilha</small><input type="file" name="vendas" accept=".csv" required></label>
<label>Pagamentos<small>CSV ou OFX do banco, ou CSV da maquininha</small><input type="file" name="pagamentos" accept=".csv,.ofx" required></label>
<label>Impostos<small>Opcional</small><input type="file" name="impostos" accept=".csv"></label>
<label>Produtos<small>Opcional, com NCM</small><input type="file" name="produtos" accept=".csv"></label>
<button>Fechar o caixa</button></form>
%s
</main></body></html>"""


COLUNAS_DE_VALOR = {"Diferença", "Valor", "Débito", "Crédito possível", "Saldo", "CBS", "IBS"}


class Html(str):
    pass


def _celula(valor):
    if isinstance(valor, Html):
        return f"<td>{valor}</td>"
    texto = escape(str(valor))
    return f'<td class="n">{texto}</td>' if texto.startswith(("R$", "-R$")) else f"<td>{texto}</td>"


def _tabela(titulo, colunas, linhas):
    if not linhas:
        return ""
    cabeca = "".join(
        f'<th class="n">{escape(c)}</th>' if c in COLUNAS_DE_VALOR else f"<th>{escape(c)}</th>" for c in colunas
    )
    corpo = "".join("<tr>" + "".join(map(_celula, linha)) + "</tr>" for linha in linhas)
    return (f'<h2>{escape(titulo)}</h2><div class="rolagem"><table><thead><tr>{cabeca}</tr></thead>'
            f"<tbody>{corpo}</tbody></table></div>")


def _marca(situacao):
    return Html(f'<span class="{escape(situacao)}">{escape(situacao.capitalize())}</span>')


def _juntar(itens, campo):
    return ", ".join(dict.fromkeys(str(getattr(x, campo)) for x in itens if getattr(x, campo)))


def montar_resultado(r):
    s = r["resumo"]
    blocos = "".join(
        f"<div><dt>{rotulo}</dt><dd>{escape(reais(s[valor]))}<small>{s[qtd]}</small></dd></div>"
        for rotulo, qtd, valor in (
            ("Vendas", "vendas", "valor_vendas"),
            ("Recebidos", "pagamentos", "valor_pagamentos"),
            ("Conciliadas", "conciliado", "valor_conciliado"),
            ("A revisar", "revisar", "valor_revisar"),
            ("Divergentes", "divergente", "valor_divergente"),
            ("Em aberto", "em_aberto", "valor_em_aberto"),
            ("Sem identificação", "sem_identificacao", "valor_sem_identificacao"),
        )
    )
    partes = [f"<h2>Resumo</h2><dl>{blocos}</dl>"]

    avisos = [(a, x.linha, x.motivo) for origem in ("linhas_rejeitadas", "avisos")
              for a, xs in r[origem].items() for x in xs]
    avisos += [(lado, "", f"id repetido: {i}") for lado, ids in r["ids_repetidos"].items() for i in ids]
    partes.append(_tabela("Atenção nos arquivos", ("Arquivo", "Linha", "Motivo"), avisos))

    ordem = {"divergente": 0, "revisar": 1, "conciliado": 2}
    partes.append(_tabela(
        "Vendas com pagamento",
        ("Situação", "Venda", "Cliente", "Pagamento", "Pagador", "Diferença", "Motivo"),
        [(_marca(v.situacao), _juntar(v.vendas, "id"), _juntar(v.vendas, "nome"),
          _juntar(v.pagamentos, "id"), _juntar(v.pagamentos, "nome"), reais(v.diferenca), ", ".join(v.motivos))
         for v in sorted(r["vinculos"], key=lambda v: ordem[v.situacao])],
    ))
    colunas = ("Id", "Data", "Nome", "Forma", "Valor")

    def lancamentos(itens):
        return [(x.id, f"{x.dia:%d/%m/%Y}", x.nome, x.forma, reais(x.valor)) for x in itens]

    fora = r["estornos_e_saidas"]
    partes.append(_tabela("Vendas em aberto", colunas, lancamentos(r["vendas_em_aberto"])))
    partes.append(_tabela("Pagamentos sem identificação", colunas, lancamentos(r["pagamentos_sem_identificacao"])))
    partes.append(_tabela("Estornos e saídas sem referência", colunas,
                          lancamentos(fora["vendas"] + fora["pagamentos"])))

    if "impostos" in r:
        i = r["impostos"]
        partes.append(_tabela(
            "Impostos", ("Tributo", "Débito", "Crédito possível", "Saldo"),
            [(n.upper(), reais(t["debito"]), reais(t["credito"]), reais(t["saldo"]))
             for n, t in i["tributos"].items()],
        ))
        partes.append(f"<p>Carga sobre vendas: {percentual(i['carga_percentual'])}. Split já retido: "
                      f"{escape(reais(i['split_retido']))}. Confirme os créditos com a contabilidade.</p>")
    if "produtos" in r:
        partes.append(_tabela(
            "Produtos", ("Produto", "NCM", "Categoria", "Redução", "CBS", "IBS", "Confiança", "Observação"),
            [(p["produto"], p["ncm"], p["categoria"], "?" if p["reducao"] is None else f"{p['reducao']}%",
              reais(p["cbs"]), reais(p["ibs"]), _marca(p["confianca"]), p["observacao"]) for p in r["produtos"]],
        ))
        a = r["aliquotas"]
        if a["cbs"] is not None and a["ibs"] is not None:
            partes.append(f"<p>Alíquotas de {a['ano']}: CBS {percentual(a['cbs'])} e IBS {percentual(a['ibs'])}. "
                          f"Tabela conferida em {a['tabela_conferida_em']:%d/%m/%Y}.</p>")
    return "".join(partes)


def extrair_arquivos(tipo, corpo):
    if not tipo.lower().startswith("multipart/form-data") or "\n" in tipo or "\r" in tipo:
        return {}
    cabecalho = b"Content-Type: " + tipo.encode("latin-1", "replace") + b"\r\n\r\n"
    mensagem = BytesParser(policy=default).parsebytes(cabecalho + corpo)
    arquivos = {}
    for parte in mensagem.iter_parts():
        nome = parte.get_param("name", header="content-disposition")
        if nome in CAMPOS and parte.get_filename():
            arquivos[nome] = parte.get_payload(decode=True) or b""
    return arquivos


class Tela(BaseHTTPRequestHandler):
    timeout = 15
    server_version = "FechaCaixa"
    sys_version = ""

    def _responder(self, corpo, status=200, tipo="text/html"):
        dados = corpo.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{tipo}; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(dados)

    def _erro(self, mensagem, status):
        self._responder(PAGINA % f'<p class="erro" role="alert">{escape(mensagem)}</p>', status)

    def _origem_local(self):
        porta = self.server.server_address[1]
        hosts = {f"127.0.0.1:{porta}", f"localhost:{porta}"}
        origem = self.headers.get("Origin")
        return self.headers.get("Host") in hosts and (origem is None or origem in {f"http://{h}" for h in hosts})

    def _descartar(self, tamanho):
        restante = min(tamanho, 10 * LIMITE)
        while restante > 0:
            bloco = self.rfile.read(min(65536, restante))
            if not bloco:
                break
            restante -= len(bloco)

    def do_GET(self):
        if not self._origem_local():
            self._responder("Acesso negado.", 403, "text/plain")
        elif self.path == "/":
            self._responder(PAGINA % "")
        elif self.path == "/estilo.css":
            self._responder(CSS, tipo="text/css")
        else:
            self._erro("Página não encontrada.", 404)

    def do_POST(self):
        if not self._origem_local():
            self._responder("Acesso negado.", 403, "text/plain")
            return
        tamanho = self.headers.get("Content-Length", "")
        if not (tamanho.isascii() and tamanho.isdigit()):
            self._erro("Envio inválido.", 400)
            return
        tamanho = int(tamanho)
        if tamanho > LIMITE:
            self._descartar(tamanho)
            self._erro("Os arquivos passam do limite total de 10 MB.", 413)
            return

        arquivos = extrair_arquivos(self.headers.get("Content-Type", ""), self.rfile.read(tamanho))
        if not arquivos.get("vendas") or not arquivos.get("pagamentos"):
            self._erro("Envie os arquivos de vendas e de pagamentos.", 400)
            return
        try:
            resultado = fechar(**arquivos)
        except ArquivoInvalido as erro:
            self._erro(str(erro), 400)
            return
        self._responder(PAGINA % montar_resultado(resultado))

    def log_message(self, *args):
        pass


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


def main():
    try:
        servidor = Servidor(("127.0.0.1", PORTA), Tela)
    except OSError:
        print(f"A porta {PORTA} está em uso. Feche a outra janela do FechaCaixa.", file=sys.stderr)
        return 1
    endereco = f"http://127.0.0.1:{PORTA}"
    print(f"FechaCaixa em {endereco}\nPara sair, pressione Ctrl+C ou feche esta janela.")
    webbrowser.open(endereco)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

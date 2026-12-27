# FechaCaixa
# Autor: Klinger Machado Henrique
# Copyright (c) 2026 Klinger Machado Henrique
# Licença MIT

from http.server import BaseHTTPRequestHandler, HTTPServer
from email.parser import BytesParser
from email.policy import default
import html
import json
import os
import tempfile
from .core import read_entries, reconcile, read_tax_ledger, tax_summary

MAX_UPLOAD = 10 * 1024 * 1024
PAGE = '''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>FechaCaixa</title>
<style>body{font-family:system-ui;max-width:760px;margin:40px auto;padding:20px;line-height:1.5}label{display:block;margin:18px 0 6px;font-weight:700}button{font-size:18px;padding:12px 22px;border:0;border-radius:10px;background:#176b3a;color:white}pre{white-space:pre-wrap;background:#f3f4f6;padding:16px;border-radius:12px}</style>
<h1>FechaCaixa</h1><p>Envie as planilhas. Nada sai do seu computador.</p>
<form method="post" enctype="multipart/form-data">
<label>Vendas do ERP ou planilha</label><input type="file" name="sales" accept=".csv,text/csv" required>
<label>Pagamentos Pix, cartão ou banco</label><input type="file" name="payments" accept=".csv,text/csv" required>
<label>Impostos de vendas e compras, opcional</label><input type="file" name="taxes" accept=".csv,text/csv">
<p><button>Fechar o caixa</button></p></form>{result}</html>'''

def parse_upload(content_type, body):
    header = b"Content-Type: " + content_type.encode() + b"\r\nMIME-Version: 1.0\r\n\r\n"
    message = BytesParser(policy=default).parsebytes(header + body)
    files = {}
    for part in message.iter_parts():
        name = part.get_param("name", header="content-disposition")
        filename = part.get_filename()
        if name and filename:
            files[name] = part.get_payload(decode=True) or b""
    return files

def save_temp(data):
    fd, path = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(fd, "wb") as file:
        file.write(data)
    return path

class Handler(BaseHTTPRequestHandler):
    def send_page(self, result="", status=200):
        body = PAGE.format(result=result).encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.send_page()

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_UPLOAD:
            self.send_page("<p>Arquivo muito grande. O limite total é 10 MB.</p>", 413)
            return
        paths = []
        try:
            files = parse_upload(self.headers.get("Content-Type", ""), self.rfile.read(length))
            if "sales" not in files or "payments" not in files:
                self.send_page("<p>Envie vendas e pagamentos.</p>", 400)
                return
            sales = save_temp(files["sales"])
            payments = save_temp(files["payments"])
            paths.extend([sales, payments])
            result = reconcile(read_entries(sales, "sale"), read_entries(payments, "payment"))
            if files.get("taxes"):
                taxes = save_temp(files["taxes"])
                paths.append(taxes)
                result["taxes"] = tax_summary(read_tax_ledger(taxes))
            body = "<h2>Resultado</h2><pre>" + html.escape(json.dumps(result, ensure_ascii=False, indent=2)) + "</pre>"
            self.send_page(body)
        except Exception:
            self.send_page("<p>Não consegui ler os arquivos. Confira o formato CSV.</p>", 400)
        finally:
            for path in paths:
                try:
                    os.remove(path)
                except OSError:
                    pass

    def log_message(self, *args):
        pass

def main():
    print("FechaCaixa aberto em http://127.0.0.1:8765")
    HTTPServer(("127.0.0.1", 8765), Handler).serve_forever()

if __name__ == "__main__":
    main()

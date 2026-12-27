# FechaCaixa
# Autor: Klinger Machado Henrique
# Copyright (c) 2026 Klinger Machado Henrique
# Licença MIT

from http.server import BaseHTTPRequestHandler, HTTPServer
import cgi, html, json
from .core import read_entries, reconcile, read_tax_ledger, tax_summary
import tempfile, os

PAGE='''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>FechaCaixa</title>
<style>body{font-family:system-ui;max-width:760px;margin:40px auto;padding:20px;line-height:1.5}label{display:block;margin:18px 0 6px;font-weight:700}button{font-size:18px;padding:12px 22px;border:0;border-radius:10px;background:#176b3a;color:white}pre{white-space:pre-wrap;background:#f3f4f6;padding:16px;border-radius:12px}</style>
<h1>FechaCaixa</h1><p>Envie as planilhas. Nada sai do seu computador.</p>
<form method="post" enctype="multipart/form-data">
<label>Vendas do ERP ou planilha</label><input type="file" name="sales" required>
<label>Pagamentos Pix, cartão ou banco</label><input type="file" name="payments" required>
<label>Impostos de vendas e compras, opcional</label><input type="file" name="taxes">
<p><button>Fechar o caixa</button></p></form>{result}</html>'''

def save(field):
    if field is None or not field.filename: return None
    fd,path=tempfile.mkstemp(suffix='.csv'); os.write(fd,field.file.read()); os.close(fd); return path

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.end_headers()
        self.wfile.write(PAGE.format(result='').encode())
    def do_POST(self):
        form=cgi.FieldStorage(fp=self.rfile,headers=self.headers,environ={'REQUEST_METHOD':'POST','CONTENT_TYPE':self.headers['Content-Type']})
        paths=[save(form.getfirst(name)) if False else None for name in []]
        sales=save(form['sales']); payments=save(form['payments']); taxes=save(form['taxes']) if 'taxes' in form else None
        result=reconcile(read_entries(sales,'sale'),read_entries(payments,'payment'))
        if taxes: result['taxes']=tax_summary(read_tax_ledger(taxes))
        body='<h2>Resultado</h2><pre>'+html.escape(json.dumps(result,ensure_ascii=False,indent=2))+'</pre>'
        self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.end_headers()
        self.wfile.write(PAGE.format(result=body).encode())
    def log_message(self,*args): pass

def main():
    print('FechaCaixa aberto em http://127.0.0.1:8765')
    HTTPServer(('127.0.0.1',8765),Handler).serve_forever()
if __name__=='__main__': main()

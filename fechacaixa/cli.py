# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

import argparse
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

from . import __version__
from .conciliacao import TAXA_CARTAO
from .fechamento import fechar, para_json, percentual, reais
from .leitura import ArquivoInvalido


def _percentual(texto):
    if not re.fullmatch(r"\d{1,3}([.,]\d{1,6})?", texto) or Decimal(texto.replace(",", ".")) > 100:
        raise argparse.ArgumentTypeError("use um percentual entre 0 e 100")
    return Decimal(texto.replace(",", "."))


def _argumentos():
    p = argparse.ArgumentParser(prog="fechacaixa", description="Concilia vendas com Pix, cartão, boleto e banco.")
    p.add_argument("vendas", help="CSV de vendas do ERP ou planilha")
    p.add_argument("pagamentos", help="CSV ou OFX de recebimentos do banco ou adquirente")
    p.add_argument("--impostos", help="CSV de vendas e compras com impostos destacados")
    p.add_argument("--produtos", help="CSV de produtos com NCM e cClassTrib")
    p.add_argument("--cbs", type=_percentual, help="alíquota da CBS em %% (padrão: a do ano das vendas)")
    p.add_argument("--ibs", type=_percentual, help="alíquota do IBS em %% (padrão: a do ano das vendas)")
    p.add_argument("--taxa-cartao", type=_percentual, default=TAXA_CARTAO,
                   help="maior taxa de cartão aceita, em %% (padrão: %(default)s)")
    p.add_argument("--json", action="store_true", help="mostra o resultado em JSON")
    p.add_argument("--saida", metavar="ARQUIVO", help="grava o resultado em JSON, em UTF-8")
    p.add_argument("--version", action="version", version=__version__)
    return p


def _ids(itens):
    return "+".join(x.id for x in itens)


def imprimir(r):
    s = r["resumo"]
    print(f"Vendas      {s['vendas']:>5}  {reais(s['valor_vendas'])}")
    print(f"Recebidos   {s['pagamentos']:>5}  {reais(s['valor_pagamentos'])}")
    for chave, rotulo in (
        ("conciliado", "Conciliadas"), ("revisar", "A revisar"),
        ("divergente", "Divergentes"), ("em_aberto", "Em aberto"),
    ):
        print(f"{rotulo:<11} {s[chave]:>5}  {reais(s[f'valor_{chave}'])}")
    print(f"Sem venda   {s['sem_identificacao']:>5}  {reais(s['valor_sem_identificacao'])}\n")

    for v in r["vinculos"]:
        print(f"{v.situacao.upper():<11} {_ids(v.vendas)} <- {_ids(v.pagamentos)}  "
              f"diferença {reais(v.diferenca)}  ({', '.join(v.motivos)})")
    for v in r["vendas_em_aberto"]:
        print(f"EM ABERTO   {v.id}  {v.dia:%d/%m/%Y}  {reais(v.valor)}  {v.nome}")
    for p in r["pagamentos_sem_identificacao"]:
        print(f"SEM VENDA   {p.id}  {p.dia:%d/%m/%Y}  {reais(p.valor)}  {p.nome}")
    for lado, itens in r["estornos_e_saidas"].items():
        for x in itens:
            print(f"FORA        {lado}: {x.id}  {reais(x.valor)}  {x.nome}")

    if "impostos" in r:
        i = r["impostos"]
        print(f"\nImposto sobre vendas {reais(i['imposto_vendas'])} ({percentual(i['carga_percentual'])}), "
              f"split já retido {reais(i['split_retido'])}")
        for nome, t in i["tributos"].items():
            print(f"  {nome.upper():<17} débito {reais(t['debito'])}  "
                  f"crédito {reais(t['credito'])}  saldo {reais(t['saldo'])}")
    if "produtos" in r:
        print("\nProdutos")
        for p in r["produtos"]:
            reducao = "?" if p["reducao"] is None else f"{p['reducao']}%"
            obs = f"  {p['observacao']}" if p["observacao"] else ""
            print(f"  {p['produto']}: {p['categoria']}, redução {reducao}, "
                  f"CBS {reais(p['cbs'])}, IBS {reais(p['ibs'])} [{p['confianca']}]{obs}")


def imprimir_avisos(r):
    for origem in ("linhas_rejeitadas", "avisos"):
        for arquivo, linhas in r[origem].items():
            for x in linhas:
                linha = f", linha {x.linha}" if x.linha else ""
                print(f"AVISO {arquivo}{linha}: {x.motivo}", file=sys.stderr)
    for lado, ids in r["ids_repetidos"].items():
        if ids:
            print(f"AVISO ids repetidos em {lado}: {', '.join(ids)}", file=sys.stderr)


def _preparar_saida(em_json):
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(errors="replace")
    if em_json and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


def main(argv=None):
    args = _argumentos().parse_args(argv)
    _preparar_saida(args.json)
    entradas = [Path(a).resolve() for a in (args.vendas, args.pagamentos, args.impostos, args.produtos) if a]
    if args.saida and Path(args.saida).resolve() in entradas:
        print("Erro: --saida não pode ser um dos arquivos de entrada", file=sys.stderr)
        return 2
    try:
        r = fechar(args.vendas, args.pagamentos, args.impostos, args.produtos, args.cbs, args.ibs, args.taxa_cartao)
        texto = json.dumps(para_json(r), ensure_ascii=False, indent=2) if args.json or args.saida else ""
        if args.saida:
            Path(args.saida).write_text(texto + "\n", encoding="utf-8")
    except (ArquivoInvalido, OSError) as erro:
        print(f"Erro: {erro}", file=sys.stderr)
        return 2
    if args.json:
        print(texto)
    else:
        imprimir(r)
    imprimir_avisos(r)
    return 0

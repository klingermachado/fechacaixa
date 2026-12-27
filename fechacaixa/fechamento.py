# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

from dataclasses import asdict, is_dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from .conciliacao import TAXA_CARTAO, conciliar
from .impostos import analisar_produtos, escolher_aliquotas, resumir_impostos
from .leitura import ArquivoInvalido, Rejeitada, ler_impostos, ler_lancamentos, ler_produtos


def _abrir(rotulo, leitor, *args):
    try:
        return leitor(*args)
    except ArquivoInvalido as erro:
        raise ArquivoInvalido(f"{rotulo}: {erro}") from erro


def _conteudo(origem):
    return origem if isinstance(origem, bytes) else Path(origem).read_bytes()


def fechar(vendas, pagamentos, impostos=None, produtos=None, cbs=None, ibs=None, taxa_cartao=TAXA_CARTAO):
    if _conteudo(vendas) == _conteudo(pagamentos):
        raise ArquivoInvalido("o mesmo arquivo foi enviado em Vendas e em Pagamentos")
    lidas = {
        "vendas": _abrir("Vendas", ler_lancamentos, vendas, "venda"),
        "pagamentos": _abrir("Pagamentos", ler_lancamentos, pagamentos, "pagamento"),
    }
    resultado = conciliar(lidas["vendas"].itens, lidas["pagamentos"].itens, taxa_cartao)
    if impostos:
        lidas["impostos"] = _abrir("Impostos", ler_impostos, impostos)
        resultado["impostos"] = resumir_impostos(lidas["impostos"].itens)
    if produtos:
        lidas["produtos"] = _abrir("Produtos", ler_produtos, produtos)
        aliquotas, avisos = escolher_aliquotas([v.dia for v in lidas["vendas"].itens], cbs, ibs)
        lidas["produtos"].avisos.extend(Rejeitada("", a) for a in avisos)
        resultado["aliquotas"] = aliquotas
        resultado["produtos"] = analisar_produtos(lidas["produtos"].itens, aliquotas["cbs"], aliquotas["ibs"])
    resultado["linhas_rejeitadas"] = {k: v.rejeitadas for k, v in lidas.items() if v.rejeitadas}
    resultado["avisos"] = {k: v.avisos for k, v in lidas.items() if v.avisos}
    return resultado


def para_json(valor):
    if is_dataclass(valor):
        return para_json(asdict(valor))
    if isinstance(valor, dict):
        return {k: para_json(v) for k, v in valor.items() if k != "cpf_cnpj"}
    if isinstance(valor, (list, tuple)):
        return [para_json(v) for v in valor]
    if isinstance(valor, Decimal):
        return str(valor)
    if isinstance(valor, date):
        return valor.isoformat()
    return valor


def reais(valor):
    if valor is None:
        return "-"
    texto = f"{abs(valor):,.2f}".translate(str.maketrans(",.", ".,"))
    return f"{'-' if valor < 0 else ''}R$ {texto}"


def percentual(valor):
    return f"{valor}%".replace(".", ",")

# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

from dataclasses import asdict, is_dataclass
from datetime import date
from decimal import Decimal

from .conciliacao import conciliar
from .impostos import CBS_2026, IBS_2026, analisar_produtos, resumir_impostos
from .leitura import ArquivoInvalido, ler_impostos, ler_lancamentos, ler_produtos


def _abrir(rotulo, leitor, *args):
    try:
        return leitor(*args)
    except ArquivoInvalido as erro:
        raise ArquivoInvalido(f"{rotulo}: {erro}") from erro


def fechar(vendas, pagamentos, impostos=None, produtos=None, cbs=CBS_2026, ibs=IBS_2026):
    lidas = {
        "vendas": _abrir("Vendas", ler_lancamentos, vendas, "venda"),
        "pagamentos": _abrir("Pagamentos", ler_lancamentos, pagamentos, "pagamento"),
    }
    resultado = conciliar(lidas["vendas"].itens, lidas["pagamentos"].itens)
    if impostos:
        lidas["impostos"] = _abrir("Impostos", ler_impostos, impostos)
        resultado["impostos"] = resumir_impostos(lidas["impostos"].itens)
    if produtos:
        lidas["produtos"] = _abrir("Produtos", ler_produtos, produtos)
        resultado["produtos"] = analisar_produtos(lidas["produtos"].itens, cbs, ibs)
    resultado["linhas_rejeitadas"] = {k: v.rejeitadas for k, v in lidas.items() if v.rejeitadas}
    return resultado


def para_json(valor):
    if is_dataclass(valor):
        return para_json(asdict(valor))
    if isinstance(valor, dict):
        return {k: para_json(v) for k, v in valor.items()}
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

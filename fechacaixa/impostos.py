# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from .leitura import CENTAVO, TRIBUTOS, ZERO

FONTE = "LC 214/2025, Anexos I, VII, VIII e XV"
CONFERIDO_EM = date(2026, 12, 27)
VALIDADE_DIAS = 180

# 2026: LC 214/2025, ano de teste. 2027: Resolução do Senado 61/2026, já com a redução de 0,1 ponto.
ALIQUOTAS = {
    2026: (Decimal("0.9"), Decimal("0.1")),
    2027: (Decimal("10.4"), Decimal("0.1")),
}

CCLASSTRIB = {
    "000001": ("Tributação integral", 0),
    "200003": ("Cesta básica nacional", 100),
    "200013": ("Saúde menstrual", 100),
    "200014": ("Hortícolas, frutas e ovos", 100),
    "200034": ("Alimentos do Anexo VII", 60),
    "200035": ("Higiene e limpeza do Anexo VIII", 60),
    "200036": ("Produto in natura", 60),
}

EXCECOES_ANEXO_XV = ("07095", "07108000")

ANEXO_I = """
100620 100630 10064000 04011010 04011090 04012010 04012090 04014010 04015010
04021010 04021090 04022110 04022120 04022910 04022920 04051000 15171000
07133319 07133329 07133399 07133590 0901 21011110 21011190 21011200 15132120
11062000 19030000 11022000 11031300 11041900 11042300 11010010 17011400 17019900
19021100 19021900 11041200 11042200 11029000 04061010 04061090 04062000
04069010 04069020 04069030 25010020 25010090 09030010 09030090
""".split()

ANEXO_XV = """
04072 0701 0702 0703 0704 0705 0706 0707 0708 0709 0710 0714
0803 0804 0805 0806 0807 0808 0809 0810 0811 08011 06
""".split()

ANEXO_VII = """
04032000 04039000 22029900 04090000 110100 1102 1105 1106 1208 11031100 11031900
11041 11042 11081200 150790 1508 1511 1512 1513 1514 1515 19022000 19023000
2009 2008 19059010 20029000 2004 2005 20021000
""".split()

ANEXO_VIII = "34011190 33061000 96032100 48181000 38089419 34011900 96190000".split()

REGRAS = (
    ("Cesta básica nacional", 100, "Anexo I", ANEXO_I),
    ("Hortícolas, frutas e ovos", 100, "Anexo XV", ANEXO_XV),
    ("Alimentos com redução", 60, "Anexo VII", ANEXO_VII),
    ("Higiene e limpeza", 60, "Anexo VIII", ANEXO_VIII),
)

# Posições em que a lei separa itens por descrição ou exceção; a NCM sozinha não decide.
DEPENDE_DA_DESCRICAO = {
    "02": "carnes: parte está no Anexo I",
    "0302": "peixes: parte está no Anexo I",
    "0303": "peixes: parte está no Anexo I",
    "0304": "peixes: parte está no Anexo I",
    "0306": "crustáceos: parte está no Anexo VII",
    "0307": "moluscos: parte está no Anexo VII",
    "07": "vegetais: parte está no Anexo VII",
    "08": "frutas: parte está no Anexo VII",
    "10": "cereais: parte está no Anexo VII",
    "12": "sementes e oleaginosas: parte está no Anexo VII",
    "19012": "pré-mistura de pão francês está no Anexo I",
    "19059090": "pão francês está no Anexo I; os demais, não",
    "19011": "fórmulas infantis estão no Anexo I",
    "19019090": "farinha com baixo teor de proteína está no Anexo I",
    "21069090": "fórmulas especiais estão no Anexo I",
}


def _resultado(categoria, reducao, fundamento, confianca, observacao=""):
    return {
        "categoria": categoria,
        "reducao": None if reducao is None else Decimal(reducao),
        "fundamento": fundamento,
        "confianca": confianca,
        "observacao": observacao,
    }


def _por_ncm(ncm):
    if not ncm.startswith(EXCECOES_ANEXO_XV):
        for categoria, reducao, anexo, prefixos in REGRAS:
            if ncm.startswith(tuple(prefixos)):
                obs = "absorventes têm redução de 100%" if ncm == "96190000" else ""
                return _resultado(categoria, reducao, f"NCM, {anexo}", "revisar", obs)
    for tamanho in range(8, 1, -1):
        motivo = DEPENDE_DA_DESCRICAO.get(ncm[:tamanho])
        if motivo:
            return _resultado("Depende da descrição", None, "NCM", "revisar", motivo)
    return _resultado("Sem redução identificada", 0, "NCM fora dos anexos cadastrados", "revisar")


def classificar(ncm="", cclasstrib=""):
    ncm = re.sub(r"\D", "", ncm or "")
    codigo = re.sub(r"\D", "", cclasstrib or "")
    codigo = codigo.zfill(6) if codigo else ""
    ncm_ok = len(ncm) == 8

    if codigo in CCLASSTRIB:
        categoria, reducao = CCLASSTRIB[codigo]
        pela_ncm = _por_ncm(ncm) if ncm_ok else None
        if pela_ncm and pela_ncm["reducao"] not in (None, reducao):
            return _resultado(
                categoria, reducao, f"cClassTrib {codigo}", "revisar",
                f"a NCM indica redução de {pela_ncm['reducao']}%",
            )
        return _resultado(categoria, reducao, f"cClassTrib {codigo}", "alta")
    if codigo:
        return _resultado("cClassTrib não cadastrado", None, f"cClassTrib {codigo}", "revisar")
    if not ncm_ok:
        return _resultado("NCM inválida", None, "", "revisar", "a NCM precisa ter 8 dígitos")
    return _por_ncm(ncm)


def calcular(valor, reducao, cbs, ibs):
    fator = (100 - reducao) / Decimal(100)

    def imposto(aliquota):
        return (valor * aliquota / 100 * fator).quantize(CENTAVO, ROUND_HALF_UP)

    return {"cbs": imposto(cbs), "ibs": imposto(ibs), "aliquota": (cbs + ibs) * fator}


def escolher_aliquotas(datas, cbs=None, ibs=None, hoje=None):
    avisos = []
    anos = sorted({d.year for d in datas}) or [(hoje or date.today()).year]
    ano = anos[-1]
    padrao = ALIQUOTAS.get(ano, (None, None))
    cbs, ibs = padrao[0] if cbs is None else cbs, padrao[1] if ibs is None else ibs
    if cbs is None or ibs is None:
        avisos.append(f"não há alíquota cadastrada para {ano}; informe --cbs e --ibs")
    if len(anos) > 1:
        avisos.append(f"há vendas de anos diferentes; os produtos usam as alíquotas de {ano}")
    if ((hoje or date.today()) - CONFERIDO_EM).days > VALIDADE_DIAS:
        avisos.append(f"tabela fiscal conferida em {CONFERIDO_EM:%d/%m/%Y}; confirme se a lei mudou")
    return {"ano": ano, "cbs": cbs, "ibs": ibs, "tabela_conferida_em": CONFERIDO_EM}, avisos


def analisar_produtos(produtos, cbs, ibs):
    saida = []
    for produto in produtos:
        regra = classificar(produto["ncm"], produto["cclasstrib"])
        imposto = {"cbs": None, "ibs": None, "aliquota": None}
        if regra["reducao"] is not None and cbs is not None and ibs is not None:
            imposto = calcular(produto["valor"], regra["reducao"], cbs, ibs)
        saida.append({**produto, **regra, **imposto})
    return saida


def resumir_impostos(linhas):
    vendas = [x for x in linhas if x["sentido"] == "saida"]
    compras = [x for x in linhas if x["sentido"] == "entrada"]

    def soma(itens, chave):
        return sum((x[chave] for x in itens), ZERO)

    tributos = {}
    for nome in TRIBUTOS:
        debito = sum((x["tributos"][nome] for x in vendas), ZERO)
        credito = sum((x["tributos"][nome] for x in compras), ZERO)
        if debito or credito:
            tributos[nome] = {"debito": debito, "credito": credito, "saldo": debito - credito}

    bruto = soma(vendas, "bruto")
    total = sum((t["debito"] for t in tributos.values()), ZERO)
    carga = (total / bruto * 100).quantize(CENTAVO, ROUND_HALF_UP) if bruto else ZERO
    return {
        "vendas": bruto,
        "compras": soma(compras, "bruto"),
        "imposto_vendas": total,
        "carga_percentual": carga,
        "split_retido": soma(vendas, "split"),
        "tributos": tributos,
    }

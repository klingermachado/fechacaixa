# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

CENTAVO = Decimal("0.01")
ZERO = Decimal("0.00")
TRIBUTOS = ("cbs", "ibs", "imposto seletivo", "pis", "cofins", "icms", "iss", "ipi")

COL_ID = ("id", "pedido", "numero", "titulo", "documento", "order")
COL_DATA = ("data", "data venda", "data pagamento", "emissao", "date", "vencimento")
COL_NOME = ("cliente", "pagador", "fornecedor", "nome", "name", "descricao", "historico")
COL_FORMA = ("forma", "forma de pagamento", "meio", "metodo", "method")
COL_REFERENCIA = ("referencia", "txid", "endtoendid", "nsu", "reference")
COL_SPLIT = ("imposto split", "split retido", "split", "split tax")
COL_VALOR = {
    "venda": ("valor", "valor total", "total", "valor bruto", "amount"),
    "pagamento": ("valor", "valor pago", "valor recebido", "valor liquido", "total", "amount"),
}
TIPOS = {
    "venda": "saida", "saida": "saida", "sale": "saida",
    "compra": "entrada", "entrada": "entrada", "purchase": "entrada",
}


class ArquivoInvalido(ValueError):
    pass


@dataclass(frozen=True)
class Lancamento:
    id: str
    dia: date
    valor: Decimal
    nome: str = ""
    forma: str = ""
    referencia: str = ""
    split: Decimal = ZERO


@dataclass(frozen=True)
class Rejeitada:
    linha: int
    motivo: str


@dataclass
class Leitura:
    itens: list = field(default_factory=list)
    rejeitadas: list = field(default_factory=list)


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texto).split())


def ler_valor(texto):
    original = (texto or "").strip()
    t = re.sub(r"\s|R\$", "", original, flags=re.I)
    if not t:
        raise ValueError("valor vazio")

    negativo = False
    if t.startswith("(") and t.endswith(")"):
        negativo, t = True, t[1:-1]
    elif t[-1] in "-Dd":
        negativo, t = True, t[:-1]
    elif t[-1] in "+Cc":
        t = t[:-1]
    if t[:1] in ("-", "+"):
        negativo, t = negativo or t[0] == "-", t[1:]

    if re.fullmatch(r"\d+", t):
        numero = t
    elif re.fullmatch(r"[1-9]\d{0,2}(\.\d{3})+(,\d+)?", t):
        numero = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"[1-9]\d{0,2}(,\d{3})+\.\d+", t):
        numero = t.replace(",", "")
    elif re.fullmatch(r"\d+[.,]\d+", t):
        inteiro, decimais = re.split(r"[.,]", t)
        if len(decimais) == 3 and int(inteiro):
            raise ValueError(f"valor ambíguo: {original}")
        numero = f"{inteiro}.{decimais}"
    else:
        raise ValueError(f"valor inválido: {original}")

    if len(numero) > 20:
        raise ValueError("valor fora do limite")
    valor = Decimal(numero).quantize(CENTAVO, ROUND_HALF_UP)
    return -valor if negativo else valor


def ler_data(texto):
    original = (texto or "").strip()
    dia = re.split(r"[ T]", original, maxsplit=1)[0]
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(dia, formato).date()
        except ValueError:
            continue
    raise ValueError(f"data inválida: {original}" if original else "data vazia")


def _decodificar(origem):
    dados = origem if isinstance(origem, bytes) else Path(origem).read_bytes()
    for codificacao in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texto = dados.decode(codificacao)
            break
        except UnicodeDecodeError:
            continue
    if "\x00" in texto:
        raise ArquivoInvalido("o arquivo não é um CSV; salve a planilha como CSV antes de enviar")
    return texto


def _coluna(nome):
    return normalizar(re.sub(r"\(.*?\)", "", nome or ""))


def _linhas(origem):
    texto = _decodificar(origem)
    cabecalho = next((l for l in texto.splitlines() if l.strip()), "")
    if not cabecalho:
        raise ArquivoInvalido("arquivo vazio")
    separador = max(";,\t", key=cabecalho.count)

    leitor = csv.reader(io.StringIO(texto, newline=""), delimiter=separador)
    colunas = None
    try:
        for campos in leitor:
            if not any(c.strip() for c in campos):
                continue
            if colunas is None:
                colunas = [_coluna(c) for c in campos]
                repetidas = {c for c in colunas if c and colunas.count(c) > 1}
                if repetidas:
                    raise ArquivoInvalido(f"coluna repetida: {', '.join(sorted(repetidas))}")
                yield 0, colunas, False
                continue
            sobra = any(c.strip() for c in campos[len(colunas):])
            linha = {c: v.strip() for c, v in zip(colunas, campos, strict=False) if c}
            yield leitor.line_num, linha, sobra
    except csv.Error as erro:
        raise ArquivoInvalido(f"CSV malformado perto da linha {leitor.line_num}") from erro


def _pegar(linha, nomes):
    return next((linha[n] for n in nomes if linha.get(n)), "")


def _exigir(colunas, grupos):
    for rotulo, nomes in grupos.items():
        if not any(n in colunas for n in nomes):
            raise ArquivoInvalido(f"falta a coluna '{rotulo}' (aceita: {', '.join(nomes)})")


def _opcional(texto):
    return ler_valor(texto) if texto else ZERO


def _ler(origem, obrigatorias, converter):
    leitura = Leitura()
    linhas = _linhas(origem)
    _, colunas, _ = next(linhas)
    _exigir(colunas, obrigatorias)
    for numero, linha, sobra in linhas:
        try:
            if sobra:
                raise ValueError("mais campos que o cabeçalho; confira separador e vírgula decimal")
            leitura.itens.append(converter(numero, linha))
        except ValueError as erro:
            leitura.rejeitadas.append(Rejeitada(numero, str(erro)))
    return leitura


def ler_lancamentos(origem, tipo):
    valores = COL_VALOR[tipo]

    def converter(numero, linha):
        valor = ler_valor(_pegar(linha, valores))
        split = _opcional(_pegar(linha, COL_SPLIT))
        if split < 0 or split > abs(valor):
            raise ValueError("split negativo ou maior que o valor")
        return Lancamento(
            id=_pegar(linha, COL_ID) or f"{tipo}-{numero}",
            dia=ler_data(_pegar(linha, COL_DATA)),
            valor=valor,
            nome=_pegar(linha, COL_NOME),
            forma=_pegar(linha, COL_FORMA),
            referencia=_pegar(linha, COL_REFERENCIA),
            split=split,
        )

    return _ler(origem, {"data": COL_DATA, "valor": valores}, converter)


def ler_impostos(origem):
    valores = ("valor bruto", "valor", "total")

    def converter(numero, linha):
        tipo = normalizar(linha.get("tipo"))
        if tipo not in TIPOS:
            raise ValueError(f"tipo desconhecido: {linha.get('tipo') or 'vazio'} (use venda ou compra)")
        return {
            "id": _pegar(linha, COL_ID) or str(numero),
            "dia": ler_data(_pegar(linha, COL_DATA)),
            "sentido": TIPOS[tipo],
            "bruto": ler_valor(_pegar(linha, valores)),
            "tributos": {t: _opcional(linha.get(t)) for t in TRIBUTOS},
            "split": _opcional(_pegar(linha, COL_SPLIT)),
        }

    return _ler(origem, {"tipo": ("tipo",), "data": COL_DATA, "valor": valores}, converter)


def ler_produtos(origem):
    nomes = ("produto", "descricao", "nome")
    valores = ("valor", "preco", "total")

    def converter(numero, linha):
        return {
            "produto": _pegar(linha, nomes) or f"linha {numero}",
            "ncm": linha.get("ncm", ""),
            "cclasstrib": linha.get("cclasstrib", ""),
            "valor": ler_valor(_pegar(linha, valores)),
        }

    return _ler(origem, {"produto": nomes, "ncm": ("ncm",), "valor": valores}, converter)

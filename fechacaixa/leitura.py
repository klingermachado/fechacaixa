# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from html import unescape
from pathlib import Path

CENTAVO = Decimal("0.01")
ZERO = Decimal("0.00")
LINHAS_ANTES_DO_CABECALHO = 30
SEPARADORES = ";,\t|"
TRIBUTOS = ("cbs", "ibs", "imposto seletivo", "pis", "cofins", "icms", "iss", "ipi")

COL_ID = ("id", "pedido", "numero", "titulo", "documento", "order")
COL_DATA = ("data", "data venda", "data pagamento", "emissao", "date", "vencimento")
COL_NOME = ("cliente", "pagador", "fornecedor", "nome", "name", "descricao", "historico")
COL_FORMA = ("forma", "forma de pagamento", "meio", "metodo", "method")
COL_REFERENCIA = ("referencia", "txid", "endtoendid", "nsu", "reference")
COL_CPF_CNPJ = ("cpf", "cnpj", "cpf cnpj", "cnpj cpf", "cpf cnpj cliente", "cpf cnpj pagador")
COL_ENTRADA = ("credito", "creditos", "entrada", "entradas", "valor credito")
COL_SAIDA = ("debito", "debitos", "saida", "saidas", "valor debito")
COL_SINAL = ("d c", "c d", "dc", "debito credito", "credito debito", "natureza")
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


class LinhaIgnorada(Exception):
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
    cpf_cnpj: str = ""


@dataclass(frozen=True)
class Rejeitada:
    linha: int
    motivo: str


@dataclass
class Leitura:
    itens: list = field(default_factory=list)
    rejeitadas: list = field(default_factory=list)
    avisos: list = field(default_factory=list)


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texto).split())


def ler_valor(texto, ponto_decimal=False):
    original = (texto or "").strip()
    t = re.sub(r"\s|R\$", "", original, flags=re.I).replace("\u2212", "-")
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

    if ponto_decimal and re.fullmatch(r"\d+\.\d{3}", t):
        raise ValueError(f"valor ambíguo: {original}")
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
            lida = datetime.strptime(dia, formato).date()
        except ValueError:
            continue
        if not 2000 <= lida.year <= 2100:
            raise ValueError(f"ano fora do esperado: {original}")
        return lida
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
        raise ArquivoInvalido("o arquivo não é CSV nem OFX; salve a planilha como CSV antes de enviar")
    return texto


def _coluna(nome):
    return normalizar(re.sub(r"\(.*?\)", "", nome or ""))


def _achar_cabecalho(texto, obrigatorias):
    linhas = [(i, l) for i, l in enumerate(re.split(r"\r\n|\r|\n", texto)) if l.strip()]
    if not linhas:
        raise ArquivoInvalido("arquivo vazio")
    for i, linha in linhas[:LINHAS_ANTES_DO_CABECALHO]:
        separador = max(SEPARADORES, key=linha.count)
        colunas = {_coluna(c) for c in next(csv.reader([linha], delimiter=separador), [])}
        if all(colunas.intersection(nomes) for nomes in obrigatorias.values()):
            return i, separador
    i, linha = linhas[0]
    return i, max(SEPARADORES, key=linha.count)


def _linhas(texto, obrigatorias):
    try:
        puladas, separador = _achar_cabecalho(texto, obrigatorias)
    except csv.Error as erro:
        raise ArquivoInvalido("CSV malformado no início do arquivo") from erro
    fluxo = io.StringIO(texto, newline="")
    if puladas:
        fluxo = io.StringIO(re.split(r"\r\n|\r|\n", texto, maxsplit=puladas)[-1], newline="")

    leitor = csv.reader(fluxo, delimiter=separador, strict=True)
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
            if any("\n" in c and separador in c for c in campos):
                raise ArquivoInvalido(f"aspas sem fechar antes da linha {puladas + leitor.line_num}")
            sobra = any(c.strip() for c in campos[len(colunas):])
            linha = {c: v.strip() for c, v in zip(colunas, campos, strict=False) if c}
            yield puladas + leitor.line_num, linha, sobra
    except csv.Error as erro:
        raise ArquivoInvalido(
            f"CSV malformado até a linha {puladas + leitor.line_num}; confira se há aspas sem fechar"
        ) from erro


def _pegar(linha, nomes):
    return next((linha[n] for n in nomes if linha.get(n)), "")


def _exigir(colunas, grupos):
    for rotulo, nomes in grupos.items():
        if not any(n in colunas for n in nomes):
            raise ArquivoInvalido(f"falta a coluna '{rotulo}' (aceita: {', '.join(nomes)})")


def _opcional(texto, ponto_decimal=False):
    return ler_valor(texto, ponto_decimal) if texto else ZERO


def _usa_ponto_decimal(linhas):
    return any(re.fullmatch(r"-?\d+\.\d{1,2}", v) for _, linha, _ in linhas for v in linha.values())


def _conferir_datas(linhas):
    for numero, linha, _ in linhas:
        data = re.match(r"(\d{1,2})[/-](\d{1,2})[/-]\d{2,4}\b", _pegar(linha, COL_DATA))
        if data and int(data[1]) <= 12 < int(data[2]) <= 31:
            raise ArquivoInvalido(f"a data da linha {numero} está em mês/dia/ano; exporte em dia/mês/ano")


def _ler(texto, obrigatorias, converter):
    leitura = Leitura()
    linhas = _linhas(texto, obrigatorias)
    _, colunas, _ = next(linhas)
    _exigir(colunas, obrigatorias)
    linhas = list(linhas)
    _conferir_datas(linhas)
    ponto_decimal = _usa_ponto_decimal(linhas)
    for numero, linha, sobra in linhas:
        try:
            if sobra:
                raise ValueError("mais campos que o cabeçalho; confira separador e vírgula decimal")
            leitura.itens.append(converter(numero, linha, ponto_decimal))
        except LinhaIgnorada as aviso:
            leitura.avisos.append(Rejeitada(numero, str(aviso)))
        except ValueError as erro:
            leitura.rejeitadas.append(Rejeitada(numero, str(erro)))
    return leitura


def _entrada_ou_saida(linha, ponto_decimal):
    entrada = _opcional(_pegar(linha, COL_ENTRADA), ponto_decimal)
    saida = _opcional(_pegar(linha, COL_SAIDA), ponto_decimal)
    if entrada and saida:
        raise ValueError("crédito e débito preenchidos na mesma linha")
    if not entrada and not saida:
        raise ValueError("valor vazio")
    return abs(entrada) if entrada else -abs(saida)


def _ignorar_saldo(nome):
    if re.match(r"(saldo|sdo|s a l d o)\b", normalizar(nome)):
        raise LinhaIgnorada(f"linha de saldo ignorada: {nome}")


def _campo_ofx(bloco, nome):
    achado = re.search(rf"<{nome}>([^<\r\n]*)", bloco, re.I)
    return unescape(achado[1]).strip() if achado else ""


def _ler_ofx(texto):
    leitura = Leitura()
    blocos = re.split(r"<STMTTRN>", texto, flags=re.I)[1:]
    if not blocos:
        raise ArquivoInvalido("o OFX não tem lançamentos")
    for numero, bloco in enumerate(blocos, 1):
        bloco = re.split(r"</STMTTRN>|</BANKTRANLIST>", bloco, maxsplit=1, flags=re.I)[0]
        try:
            valor = _campo_ofx(bloco, "TRNAMT")
            if not re.fullmatch(r"[+-]?\d{1,15}([.,]\d{1,6})?", valor):
                raise ValueError(f"valor inválido: {valor or 'vazio'}")
            data = _campo_ofx(bloco, "DTPOSTED")[:8]
            if not re.fullmatch(r"\d{8}", data):
                raise ValueError(f"data inválida: {data or 'vazia'}")
            nomes = dict.fromkeys(filter(None, (_campo_ofx(bloco, "NAME"), _campo_ofx(bloco, "MEMO"))))
            nome = " ".join(nomes)
            _ignorar_saldo(nome)
            valor = Decimal(valor.replace(",", ".")).quantize(CENTAVO, ROUND_HALF_UP)
            if _campo_ofx(bloco, "TRNTYPE").upper() == "DEBIT":
                valor = -abs(valor)
            leitura.itens.append(Lancamento(
                id=_campo_ofx(bloco, "FITID") or f"ofx-{numero}",
                dia=ler_data(f"{data[:4]}-{data[4:6]}-{data[6:]}"),
                valor=valor,
                nome=nome,
            ))
        except LinhaIgnorada as aviso:
            leitura.avisos.append(Rejeitada(numero, str(aviso)))
        except ValueError as erro:
            leitura.rejeitadas.append(Rejeitada(numero, f"lançamento do OFX: {erro}"))
    return leitura


def ler_lancamentos(origem, tipo):
    texto = _decodificar(origem)
    if re.search(r"<OFX>", texto[:5000], re.I):
        if tipo != "pagamento":
            raise ArquivoInvalido("OFX é extrato do banco; envie em Pagamentos")
        return _ler_ofx(texto)
    valores = COL_VALOR[tipo]

    aceitas = valores + COL_ENTRADA if tipo == "pagamento" else valores
    avisos = []

    def converter(numero, linha, ponto_decimal):
        nome = _pegar(linha, COL_NOME)
        if tipo == "pagamento":
            _ignorar_saldo(nome)
        if tipo == "pagamento" and not any(n in linha for n in valores):
            valor = _entrada_ou_saida(linha, ponto_decimal)
        else:
            valor = ler_valor(_pegar(linha, valores), ponto_decimal)
        if tipo == "pagamento" and normalizar(_pegar(linha, COL_SINAL)) in ("d", "debito"):
            valor = -abs(valor)
        split = _opcional(_pegar(linha, COL_SPLIT), ponto_decimal)
        referencia = _pegar(linha, COL_REFERENCIA)
        if re.fullmatch(r"\d([.,]\d+)?E\+\d+", referencia, re.I):
            avisos.append(Rejeitada(numero, f"referência estragada pela planilha, não usada: {referencia}"))
            referencia = ""
        if split < 0 or split > abs(valor):
            raise ValueError("split negativo ou maior que o valor")
        return Lancamento(
            id=_pegar(linha, COL_ID) or f"{tipo}-{numero}",
            dia=ler_data(_pegar(linha, COL_DATA)),
            valor=valor,
            nome=nome,
            forma=_pegar(linha, COL_FORMA),
            referencia=referencia,
            split=split,
            cpf_cnpj=re.sub(r"[^0-9A-Z*]", "", _pegar(linha, COL_CPF_CNPJ).upper()),
        )

    leitura = _ler(texto, {"data": COL_DATA, "valor": aceitas}, converter)
    leitura.avisos.extend(avisos)
    return leitura


def ler_impostos(origem):
    valores = ("valor bruto", "valor", "total")

    def converter(numero, linha, ponto_decimal):
        tipo = normalizar(linha.get("tipo"))
        if tipo not in TIPOS:
            raise ValueError(f"tipo desconhecido: {linha.get('tipo') or 'vazio'} (use venda ou compra)")
        return {
            "id": _pegar(linha, COL_ID) or str(numero),
            "dia": ler_data(_pegar(linha, COL_DATA)),
            "sentido": TIPOS[tipo],
            "bruto": ler_valor(_pegar(linha, valores), ponto_decimal),
            "tributos": {t: _opcional(linha.get(t), ponto_decimal) for t in TRIBUTOS},
            "split": _opcional(_pegar(linha, COL_SPLIT), ponto_decimal),
        }

    return _ler(_decodificar(origem), {"tipo": ("tipo",), "data": COL_DATA, "valor": valores}, converter)


def ler_produtos(origem):
    nomes = ("produto", "descricao", "nome")
    valores = ("valor", "preco", "total")

    def converter(numero, linha, ponto_decimal):
        valor = ler_valor(_pegar(linha, valores), ponto_decimal)
        if valor < 0:
            raise ValueError("valor negativo")
        return {
            "produto": _pegar(linha, nomes) or f"linha {numero}",
            "ncm": linha.get("ncm", ""),
            "cclasstrib": linha.get("cclasstrib", ""),
            "valor": valor,
        }

    return _ler(_decodificar(origem), {"produto": nomes, "ncm": ("ncm",), "valor": valores}, converter)

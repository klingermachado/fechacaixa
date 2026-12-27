# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

import re
from bisect import bisect_left
from collections import Counter, defaultdict, deque
from dataclasses import dataclass, replace
from decimal import Decimal
from difflib import SequenceMatcher
from functools import lru_cache

from .leitura import ZERO, normalizar

CONCILIADO = "conciliado"
REVISAR = "revisar"
DIVERGENTE = "divergente"

TOLERANCIA = Decimal("0.05")
TAXA_MAXIMA = Decimal("0.05")
TAXA_CARTAO = Decimal("5")
DIAS_ANTES = 3
DIAS_DEPOIS = 35
DIAS_SEM_NOME = 3
DIAS_REFERENCIA = 90
NOME_PARECIDO = 0.75
DIAS_ESTORNO = 120
DIAS_LOTE = 5
CARTAO = {"cartao", "credito", "debito", "maquininha", "tef", "pos"}
OUTRAS_FORMAS = {"pix", "boleto", "conta", "automatico", "ted", "doc", "loja"}
ADQUIRENTES = {
    "cielo", "rede", "redecard", "stone", "getnet", "pagseguro", "pagbank", "safrapay", "sumup", "vero", "ton",
}
NOMES_GENERICOS = {"consumidor", "consumidor final", "cliente", "cliente final", "cliente balcao", "nao informado"}
SUFIXOS = {"ltda", "me", "epp", "eireli", "sa", "mei", "de", "da", "do", "dos", "das", "e"}


@dataclass(frozen=True)
class Vinculo:
    vendas: tuple
    pagamentos: tuple
    situacao: str
    diferenca: Decimal
    motivos: tuple


def _referencia(texto):
    limpa = re.sub(r"[^A-Z0-9]", "", (texto or "").upper())
    if len(limpa) < 3 or not re.search(r"[1-9]", limpa):
        return ""
    return limpa.lstrip("0") if limpa.isdigit() else limpa


@lru_cache(maxsize=50_000)
def _palavras(nome):
    nome = normalizar(nome)
    return () if nome in NOMES_GENERICOS else tuple(p for p in nome.split() if p not in SUFIXOS)


def mesmo_nome(a, b):
    pa, pb = set(_palavras(a)), set(_palavras(b))
    if not pa or not pb or {p for p in pa if p.isdigit()} != {p for p in pb if p.isdigit()}:
        return False
    menor, maior = sorted((pa, pb), key=len)
    return pa == pb or (len(menor) >= 2 and menor <= maior)


def mesmo_documento(a, b):
    a, b = a.cpf_cnpj, b.cpf_cnpj
    if not a or not b:
        return None
    if len(a) != len(b):
        return None if "*" in a + b else False
    visiveis = [(x, y) for x, y in zip(a, b, strict=True) if "*" not in (x, y)]
    if any(x != y for x, y in visiveis):
        return False
    return True if len(visiveis) >= 6 else None


def _chaves(item):
    chaves = set(_palavras(item.nome))
    if item.cpf_cnpj and "*" not in item.cpf_cnpj:
        chaves.add(f"doc:{item.cpf_cnpj}")
    return chaves


def _de_cartao(item):
    palavras = _palavras(item.forma)
    return not CARTAO.isdisjoint(palavras) and OUTRAS_FORMAS.isdisjoint(palavras)


def _de_adquirente(item):
    return not ADQUIRENTES.isdisjoint(_palavras(item.nome))


def _taxa(diferenca, bruto):
    return f"taxa de cartão de {-diferenca / bruto * 100:.2f}%".replace(".", ",")


@lru_cache(maxsize=200_000)
def semelhanca(a, b):
    pa, pb = _palavras(a), _palavras(b)
    if not pa or not pb:
        return 0.0
    if pa == pb:
        return 1.0
    menor, maior = sorted((set(pa), set(pb)), key=len)
    if len(menor) >= 2 and menor <= maior:
        return 0.95
    comparador = SequenceMatcher(None, " ".join(pa), " ".join(pb), autojunk=False)
    if comparador.real_quick_ratio() < NOME_PARECIDO or comparador.quick_ratio() < NOME_PARECIDO:
        return 0.0
    return comparador.ratio()


def _split(vendas, pagamentos):
    do_pagamento = sum((p.split for p in pagamentos), ZERO)
    return do_pagamento or sum((v.split for v in vendas), ZERO)


def _por_referencia(vendas, pagamentos, taxa_cartao):
    grupos = defaultdict(lambda: ([], []))
    for lado, itens in enumerate((vendas, pagamentos)):
        for i, item in enumerate(itens):
            ref = _referencia(item.referencia)
            if ref:
                grupos[ref][lado].append(i)

    for iv, ip in grupos.values():
        vs, ps = [vendas[i] for i in iv], [pagamentos[i] for i in ip]
        if not any(v.valor > 0 for v in vs) or not any(p.valor > 0 for p in ps):
            continue
        esperado = sum((v.valor for v in vs), ZERO) - _split(vs, ps)
        diferenca = sum((p.valor for p in ps), ZERO) - esperado
        motivos = ["mesma referência"]
        recebidos = [p for p in ps if p.valor > 0]
        estornado = -sum((p.valor for p in ps if p.valor < 0), ZERO)
        if len(vs) > 1:
            motivos.append(f"{len(vs)} vendas")
        if len(recebidos) > 1:
            motivos.append(f"{len(recebidos)} pagamentos")
        if estornado:
            motivos.append(f"estorno de R$ {estornado:.2f}".replace(".", ","))
        if any(v.valor < 0 for v in vs):
            motivos.append("venda cancelada ou devolvida")
        cartao = not estornado and (any(map(_de_cartao, vs + ps)) or any(map(_de_adquirente, ps)))
        dentro_da_taxa = cartao and -esperado * taxa_cartao / 100 <= diferenca < -TOLERANCIA

        dias = max(abs((p.dia - v.dia).days) for v in vs for p in ps)
        if dentro_da_taxa and dias <= DIAS_REFERENCIA:
            situacao = CONCILIADO
            motivos.append(_taxa(diferenca, esperado))
        elif abs(diferenca) > TOLERANCIA:
            situacao = DIVERGENTE
            motivos.append("pago a menos" if diferenca < 0 else "pago a mais")
        elif dias > DIAS_REFERENCIA:
            situacao = REVISAR
            motivos.append(f"{dias} dias de distância")
        else:
            situacao = CONCILIADO
            motivos.append("valor confere")
        yield iv, ip, Vinculo(tuple(vs), tuple(ps), situacao, diferenca, tuple(motivos))


def _alvo(venda, com_split):
    return venda.valor if com_split else venda.valor - venda.split


def _impedido(venda, pagamento):
    return bool(venda.forma) and _de_adquirente(pagamento) and not _de_cartao(venda)


def _distancia(dias):
    if not dias:
        return "mesmo dia"
    return f"{abs(dias)} dia{'s' * (abs(dias) > 1)} {'depois' if dias > 0 else 'antes'}"


def _candidatos_por_nome(vendas, pagamentos, livres_v, livres_p, exato):
    por_palavra = defaultdict(list)
    for ip in livres_p:
        p = pagamentos[ip]
        for palavra in _chaves(p):
            por_palavra[palavra, bool(p.split)].append((p.valor + p.split, ip))
    for itens in por_palavra.values():
        itens.sort()

    for iv in livres_v:
        venda, vistos = vendas[iv], set()
        for com_split in (False, True):
            alvo = _alvo(venda, com_split)
            folga = TOLERANCIA if exato else max(TOLERANCIA, alvo * TAXA_MAXIMA)
            for palavra in _chaves(venda):
                itens = por_palavra.get((palavra, com_split), ())
                for bruto, ip in itens[bisect_left(itens, (alvo - folga, -1)):]:
                    if bruto > alvo + folga:
                        break
                    dias = (pagamentos[ip].dia - venda.dia).days
                    if ip not in vistos and -DIAS_ANTES <= dias <= DIAS_DEPOIS:
                        vistos.add(ip)
                        candidato = _avaliar(venda, pagamentos[ip], bruto - alvo, dias)
                        if candidato:
                            yield (*candidato, iv, ip)


def _avaliar(venda, pagamento, diferenca, dias):
    nome = semelhanca(venda.nome, pagamento.nome)
    documento = mesmo_documento(venda, pagamento)
    if (nome < NOME_PARECIDO and not documento) or _impedido(venda, pagamento):
        return None
    igual = documento is not False and (documento or mesmo_nome(venda.nome, pagamento.nome))
    refs_diferentes = bool(_referencia(venda.referencia) and _referencia(pagamento.referencia))
    pontos = nome * 25 + max(0, 15 - abs(dias))
    pontos += (10 if igual else 0) + (20 if documento else 0) - (20 if refs_diferentes else 0)

    exato = abs(diferenca) <= TOLERANCIA
    motivos = ["valor confere" if exato else "valor próximo", _distancia(dias)]
    if documento is None:
        motivos.append("mesmo nome" if igual else "nome parecido")
    else:
        motivos.append("mesmo CPF/CNPJ" if documento else "nome parecido, mas CPF/CNPJ diferente")
    if refs_diferentes:
        motivos.append("referências diferentes")
    seguro = exato and igual and abs(dias) <= DIAS_SEM_NOME and not refs_diferentes
    return round(pontos, 2), seguro, diferenca, tuple(motivos)


def _agrupar_iguais(itens, livres):
    grupos = defaultdict(deque)
    for i in livres:
        x = itens[i]
        chave = (
            x.dia, x.valor, x.split, x.cpf_cnpj,
            _palavras(x.nome), _palavras(x.forma), bool(_referencia(x.referencia)),
        )
        grupos[chave].append(i)
    return {fila[0]: fila for fila in grupos.values()}


def _por_nome(vendas, pagamentos, livres_v, livres_p, exato):
    filas_v, filas_p = _agrupar_iguais(vendas, livres_v), _agrupar_iguais(pagamentos, livres_p)
    candidatos = sorted(
        _candidatos_por_nome(vendas, pagamentos, filas_v, filas_p, exato),
        key=lambda c: (-c[0], abs(c[2]), c[4], c[5]),
    )
    empates_v, empates_p = Counter(), Counter()
    for pontos, _, _, _, gv, gp in candidatos:
        empates_v[gv, pontos] += len(filas_p[gp])
        empates_p[gp, pontos] += len(filas_v[gv])
    for pontos, seguro, diferenca, motivos, gv, gp in candidatos:
        if empates_v[gv, pontos] > 1 or empates_p[gp, pontos] > 1:
            seguro = False
            motivos += ("há outro candidato igual",)
        situacao = CONCILIADO if seguro else REVISAR
        while filas_v[gv] and filas_p[gp]:
            iv, ip = filas_v[gv].popleft(), filas_p[gp].popleft()
            yield [iv], [ip], Vinculo((vendas[iv],), (pagamentos[ip],), situacao, diferenca, motivos)


def _sem_nome(vendas, pagamentos, livres_v, livres_p):
    filas = defaultdict(deque)
    for ip in livres_p:
        p = pagamentos[ip]
        filas[p.valor + p.split, p.dia.toordinal(), bool(p.split)].append(ip)

    centavos = sorted((Decimal(c) / 100 for c in range(-5, 6)), key=abs)
    usados = set()
    for dias in sorted(range(-DIAS_SEM_NOME, DIAS_SEM_NOME + 1), key=lambda d: (abs(d), -d)):
        for iv in livres_v:
            if iv in usados:
                continue
            venda = vendas[iv]
            chaves = (
                (_alvo(venda, com_split) + c, venda.dia.toordinal() + dias, com_split)
                for c in centavos for com_split in (False, True)
            )
            for chave in chaves:
                fila = filas.get(chave)
                if not fila:
                    continue
                pagamento = pagamentos[fila[0]]
                if _impedido(venda, pagamento):
                    fila.rotate(-1)
                    continue
                ip = fila.popleft()
                usados.add(iv)
                informados = _palavras(venda.nome) and _palavras(pagamento.nome)
                nome = "nome diferente" if informados else "sem nome para comparar"
                motivos = ["valor confere", _distancia(dias), nome]
                if _referencia(venda.referencia) and _referencia(pagamento.referencia):
                    motivos.append("referências diferentes")
                if fila:
                    motivos.append("há outro pagamento de mesmo valor")
                diferenca = pagamento.valor + pagamento.split - _alvo(venda, chave[2])
                yield [iv], [ip], Vinculo((venda,), (pagamento,), REVISAR, diferenca, tuple(motivos))
                break


def _lotes(vendas, livres_v):
    por_forma = defaultdict(lambda: defaultdict(list))
    for iv in livres_v:
        if _de_cartao(vendas[iv]):
            for forma in (None, normalizar(vendas[iv].forma)):
                por_forma[forma][vendas[iv].dia].append(iv)

    lotes = {}
    for por_dia in por_forma.values():
        dias = sorted(por_dia)
        for i, primeiro in enumerate(dias):
            indices = []
            for ultimo in dias[i:]:
                if (ultimo - primeiro).days >= DIAS_LOTE:
                    break
                indices.extend(por_dia[ultimo])
                bruto = sum((vendas[iv].valor - vendas[iv].split for iv in indices), ZERO)
                lotes[tuple(sorted(indices))] = primeiro, ultimo, bruto
    return lotes


def _por_lote(vendas, pagamentos, livres_v, livres_p, taxa_cartao):
    lotes = _lotes(vendas, livres_v)
    usados = set()
    for ip in livres_p:
        pagamento = pagamentos[ip]
        if _referencia(pagamento.referencia) or not (_de_adquirente(pagamento) or _de_cartao(pagamento)):
            continue
        opcoes = []
        for indices, (primeiro, ultimo, bruto) in lotes.items():
            dias = (pagamento.dia - ultimo).days
            diferenca = pagamento.valor + pagamento.split - bruto
            if (
                0 <= dias <= DIAS_DEPOIS and -bruto * taxa_cartao / 100 - TOLERANCIA <= diferenca <= TOLERANCIA
                and usados.isdisjoint(indices)
            ):
                opcoes.append(((ultimo - primeiro).days, dias, abs(diferenca), indices))
        if not opcoes:
            continue
        indices = min(opcoes)[-1]
        primeiro, ultimo, bruto = lotes[indices]
        diferenca = pagamento.valor + pagamento.split - bruto
        usados.update(indices)
        periodo = f"{ultimo:%d/%m/%Y}" if primeiro == ultimo else f"{primeiro:%d/%m} a {ultimo:%d/%m/%Y}"
        quantidade = f"{len(indices)} vendas" if len(indices) > 1 else "1 venda"
        motivos = [f"possível lote de cartão de {periodo}", quantidade]
        motivos.append("valor confere" if abs(diferenca) <= TOLERANCIA else _taxa(diferenca, bruto))
        if len(opcoes) > 1:
            motivos.append("há outro lote possível")
        yield indices, [ip], Vinculo(
            tuple(vendas[i] for i in indices), (pagamento,), REVISAR, diferenca, tuple(motivos)
        )


def _marcar_estornos(vinculos, estornos):
    por_chave = defaultdict(list)
    for i, vinculo in enumerate(vinculos):
        for n, pago in enumerate(vinculo.pagamentos):
            for chave in _chaves(pago):
                por_chave[chave].append((i, n))

    devolvido = defaultdict(lambda: ZERO)
    for estorno in estornos:
        if _de_adquirente(estorno):
            continue
        valor, opcoes = -estorno.valor, []
        for i, n in {alvo for chave in _chaves(estorno) for alvo in por_chave.get(chave, ())}:
            pago = vinculos[i].pagamentos[n]
            dias = (estorno.dia - pago.dia).days
            documento = mesmo_documento(pago, estorno)
            parecido = documento or (documento is None and semelhanca(pago.nome, estorno.nome) >= NOME_PARECIDO)
            if parecido and 0 <= dias <= DIAS_ESTORNO and valor <= pago.valor - devolvido[i, n]:
                opcoes.append((pago.valor != valor, dias, i, n))
        if not opcoes:
            continue
        parcial, _, i, n = min(opcoes)
        devolvido[i, n] += valor
        motivo = f"possível estorno{' parcial' if parcial else ''} de R$ {valor:.2f}".replace(".", ",")
        motivo += f" em {estorno.dia:%d/%m/%Y} ({estorno.id})"
        situacao = REVISAR if vinculos[i].situacao == CONCILIADO else vinculos[i].situacao
        vinculos[i] = replace(vinculos[i], situacao=situacao, motivos=(*vinculos[i].motivos, motivo))


def _repetidos(itens):
    return sorted(i for i, n in Counter(x.id for x in itens).items() if n > 1)


def _ordem(item):
    return item.dia, item.valor, item.id, normalizar(item.nome), item.referencia, item.forma, item.split, item.cpf_cnpj


def conciliar(vendas, pagamentos, taxa_cartao=TAXA_CARTAO):
    vendas, pagamentos = sorted(vendas, key=_ordem), sorted(pagamentos, key=_ordem)
    livres_v, livres_p = set(range(len(vendas))), set(range(len(pagamentos)))
    vinculos = []

    def registrar(novos):
        for iv, ip, vinculo in novos:
            livres_v.difference_update(iv)
            livres_p.difference_update(ip)
            vinculos.append(vinculo)

    registrar(_por_referencia(vendas, pagamentos, taxa_cartao))
    fora = {
        "vendas": [vendas[i] for i in sorted(livres_v) if vendas[i].valor <= 0],
        "pagamentos": [pagamentos[i] for i in sorted(livres_p) if pagamentos[i].valor <= 0],
    }
    livres_v = {i for i in livres_v if vendas[i].valor > 0}
    livres_p = {i for i in livres_p if pagamentos[i].valor > 0}
    registrar(_por_nome(vendas, pagamentos, sorted(livres_v), sorted(livres_p), exato=True))
    registrar(_sem_nome(vendas, pagamentos, sorted(livres_v), sorted(livres_p)))
    registrar(_por_nome(vendas, pagamentos, sorted(livres_v), sorted(livres_p), exato=False))
    registrar(_por_lote(vendas, pagamentos, sorted(livres_v), sorted(livres_p), taxa_cartao))
    _marcar_estornos(vinculos, [p for p in fora["pagamentos"] if p.valor < 0])

    abertas = [vendas[i] for i in sorted(livres_v)]
    sem_venda = [pagamentos[i] for i in sorted(livres_p)]

    def total(itens):
        return sum((x.valor for x in itens), ZERO)

    def vendas_em(situacao):
        return [v for x in vinculos if x.situacao == situacao for v in x.vendas if v.valor > 0]

    ids_repetidos = {"vendas": _repetidos(vendas), "pagamentos": _repetidos(pagamentos)}
    vendas = [v for v in vendas if v.valor > 0]
    pagamentos = [p for p in pagamentos if p.valor > 0]
    return {
        "resumo": {
            "vendas": len(vendas),
            "valor_vendas": total(vendas),
            "pagamentos": len(pagamentos),
            "valor_pagamentos": total(pagamentos),
            **{s: len(vendas_em(s)) for s in (CONCILIADO, REVISAR, DIVERGENTE)},
            **{f"valor_{s}": total(vendas_em(s)) for s in (CONCILIADO, REVISAR, DIVERGENTE)},
            "em_aberto": len(abertas),
            "valor_em_aberto": total(abertas),
            "sem_identificacao": len(sem_venda),
            "valor_sem_identificacao": total(sem_venda),
        },
        "vinculos": vinculos,
        "vendas_em_aberto": abertas,
        "pagamentos_sem_identificacao": sem_venda,
        "estornos_e_saidas": fora,
        "ids_repetidos": ids_repetidos,
    }

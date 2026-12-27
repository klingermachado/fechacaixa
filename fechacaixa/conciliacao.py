# Copyright (c) 2026 Klinger Machado Henrique. Licença MIT.

import re
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
from difflib import SequenceMatcher
from functools import lru_cache

from .leitura import ZERO, normalizar

CONCILIADO = "conciliado"
REVISAR = "revisar"
DIVERGENTE = "divergente"

TOLERANCIA = Decimal("0.05")
TAXA_MAXIMA = Decimal("0.05")
DIAS_ANTES = 3
DIAS_DEPOIS = 35
DIAS_SEM_NOME = 3
DIAS_REFERENCIA = 90
NOME_PARECIDO = 0.75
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
    return limpa


@lru_cache(maxsize=50_000)
def _palavras(nome):
    return tuple(p for p in normalizar(nome).split() if p not in SUFIXOS)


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


def _por_referencia(vendas, pagamentos):
    grupos = defaultdict(lambda: ([], []))
    for lado, itens in enumerate((vendas, pagamentos)):
        for i, item in enumerate(itens):
            ref = _referencia(item.referencia)
            if ref:
                grupos[ref][lado].append(i)

    for iv, ip in grupos.values():
        if not iv or not ip:
            continue
        vs, ps = [vendas[i] for i in iv], [pagamentos[i] for i in ip]
        esperado = sum((v.valor for v in vs), ZERO) - _split(vs, ps)
        diferenca = sum((p.valor for p in ps), ZERO) - esperado
        motivos = ["mesma referência"]
        if len(vs) > 1:
            motivos.append(f"{len(vs)} vendas")
        if len(ps) > 1:
            motivos.append(f"{len(ps)} pagamentos")

        dias = max(abs((p.dia - v.dia).days) for v in vs for p in ps)
        if abs(diferenca) > TOLERANCIA:
            situacao = DIVERGENTE
            motivos.append("pago a menos" if diferenca < 0 else "pago a mais")
        elif dias > DIAS_REFERENCIA:
            situacao = REVISAR
            motivos.append(f"{dias} dias de distância")
        else:
            situacao = CONCILIADO
            motivos.append("valor confere")
        yield iv, ip, Vinculo(tuple(vs), tuple(ps), situacao, diferenca, tuple(motivos))


def _candidatos(vendas, pagamentos, livres_v, livres_p):
    faixas = []
    for com_split in (False, True):
        itens = sorted(
            (pagamentos[i].valor + pagamentos[i].split, i)
            for i in livres_p if bool(pagamentos[i].split) == com_split
        )
        faixas.append(([valor for valor, _ in itens], [i for _, i in itens], com_split))

    for iv in livres_v:
        venda = vendas[iv]
        for valores, indices, com_split in faixas:
            alvo = venda.valor if com_split else venda.valor - venda.split
            folga = max(TOLERANCIA, alvo * TAXA_MAXIMA)
            for pos in range(bisect_left(valores, alvo - folga), bisect_right(valores, alvo + folga)):
                ip = indices[pos]
                candidato = _avaliar(venda, pagamentos[ip], valores[pos] - alvo)
                if candidato:
                    yield (*candidato, iv, ip)


def _avaliar(venda, pagamento, diferenca):
    dias = (pagamento.dia - venda.dia).days
    if not -DIAS_ANTES <= dias <= DIAS_DEPOIS:
        return None
    exato = abs(diferenca) <= TOLERANCIA
    if not exato and not set(_palavras(venda.nome)) & set(_palavras(pagamento.nome)):
        return None
    nome = semelhanca(venda.nome, pagamento.nome)
    parecido = nome >= NOME_PARECIDO
    perto = abs(dias) <= DIAS_SEM_NOME
    if not parecido and not (exato and perto):
        return None

    ref_v, ref_p = _referencia(venda.referencia), _referencia(pagamento.referencia)
    refs_diferentes = bool(ref_v and ref_p)
    pontos = (60 if exato else 0) + (nome * 25 if parecido else 0) + max(0, 15 - abs(dias))
    pontos -= 20 if refs_diferentes else 0

    motivos = ["valor confere" if exato else "valor próximo"]
    if dias:
        motivos.append(f"{abs(dias)} dia{'s' * (abs(dias) > 1)} {'depois' if dias > 0 else 'antes'}")
    else:
        motivos.append("mesmo dia")
    motivos.append("nome parecido" if parecido else "nome diferente")
    if refs_diferentes:
        motivos.append("referências diferentes")
    seguro = exato and parecido and perto and not refs_diferentes
    return round(pontos, 2), seguro, diferenca, tuple(motivos)


def _por_valor(vendas, pagamentos, livres_v, livres_p):
    candidatos = sorted(
        _candidatos(vendas, pagamentos, livres_v, livres_p),
        key=lambda c: (-c[0], c[4], c[5]),
    )
    empates_v = Counter((c[4], c[0]) for c in candidatos)
    empates_p = Counter((c[5], c[0]) for c in candidatos)
    usados_v, usados_p = set(), set()
    for pontos, seguro, diferenca, motivos, iv, ip in candidatos:
        if iv in usados_v or ip in usados_p:
            continue
        usados_v.add(iv)
        usados_p.add(ip)
        if empates_v[iv, pontos] > 1 or empates_p[ip, pontos] > 1:
            seguro = False
            motivos += ("há outro candidato igual",)
        situacao = CONCILIADO if seguro else REVISAR
        yield iv, ip, Vinculo((vendas[iv],), (pagamentos[ip],), situacao, diferenca, motivos)


def _repetidos(itens):
    return sorted(i for i, n in Counter(x.id for x in itens).items() if n > 1)


def conciliar(vendas, pagamentos):
    fora = [v for v in vendas if v.valor <= 0], [p for p in pagamentos if p.valor <= 0]
    todas_vendas, todos_pagamentos = vendas, pagamentos
    vendas = [v for v in vendas if v.valor > 0]
    pagamentos = [p for p in pagamentos if p.valor > 0]

    livres_v, livres_p = set(range(len(vendas))), set(range(len(pagamentos)))
    vinculos = []
    for iv, ip, vinculo in _por_referencia(vendas, pagamentos):
        livres_v.difference_update(iv)
        livres_p.difference_update(ip)
        vinculos.append(vinculo)
    for iv, ip, vinculo in list(_por_valor(vendas, pagamentos, sorted(livres_v), sorted(livres_p))):
        livres_v.discard(iv)
        livres_p.discard(ip)
        vinculos.append(vinculo)

    abertas = [vendas[i] for i in sorted(livres_v)]
    sem_venda = [pagamentos[i] for i in sorted(livres_p)]

    def total(itens):
        return sum((x.valor for x in itens), ZERO)

    def vendas_em(situacao):
        return [v for x in vinculos if x.situacao == situacao for v in x.vendas]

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
        "estornos_e_saidas": {"vendas": fora[0], "pagamentos": fora[1]},
        "ids_repetidos": {"vendas": _repetidos(todas_vendas), "pagamentos": _repetidos(todos_pagamentos)},
    }

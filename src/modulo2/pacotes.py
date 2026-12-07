"""Formato dos pacotes.

Entrada: ler e validar 99/1 e 99/2 (tamanho <= 1472 bytes, JSON, uri, versaoSchema 1.x);
campos desconhecidos são ignorados. Inválido -> PacoteInvalido (RR-01, RI-03).
Saída: montar 101/1 (trip), 101/2 (fim de evento) e 100/10 (reconhecimento).

Relatório: seção 3.2, Códigos 2 a 5 e Apêndice B.
Só converte bytes <-> objetos: não abre socket nem conhece threads.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

from modulo2.modelos import Disparo, MedidaFase, PacoteMedida

# ---------------------------------------------------------------------------
# Bloco 1 - Constantes do protocolo
# ---------------------------------------------------------------------------

TAMANHO_MAXIMO: int = 1472     # cabe num datagrama UDP sem fragmentar (RI-02)
VERSAO_SCHEMA: str = "1.0"     # versão dos pacotes que o Módulo 2 gera
ID_ORIGEM: str = "M2"

URI_MEDIDAS_PERIODICAS = "99/1"
URI_MEDIDAS_ALTERACAO = "99/2"
URI_ESTADO_MU = "99/3"         # só indica presença da MU (Quadro 12)
URIS_MEDIDA = frozenset({URI_MEDIDAS_PERIODICAS, URI_MEDIDAS_ALTERACAO})

URI_TRIP = "101/1"
URI_FIM_EVENTO = "101/2"
# Nome do evento em texto, para facilitar as condições do Módulo 4
# (ex.: evento == "TRIP" && idMU == 3). Quem não conhece, ignora.
EVENTO_TRIP = "TRIP"
EVENTO_FIM = "FIM_EVENTO"
URI_CONTROLE = "100/10"
COMANDO_EVENTO_RECONHECIDO = 0
CADENCIA_RECONHECIDO_MS = 5    # parametro1 do 100/10: MU passa a 5 ms

FASES = frozenset({"A", "B", "C"})
_VERSAO_ACEITA = re.compile(r"1\.[0-9]+")   # qualquer 1.x (RI-03)


class PacoteInvalido(ValueError):
    """Pacote recebido fora do formato: o receptor descarta e conta (RR-01)."""


# ---------------------------------------------------------------------------
# Bloco 2 - Primeira leitura: bytes -> dicionário (comum a todo 99/x)
# ---------------------------------------------------------------------------

def _rejeitar_constante(nome: str) -> Any:
    # json.loads aceita NaN e Infinity por padrão; JSON de verdade não tem.
    raise PacoteInvalido(f"valor não permitido: {nome}")


def ler_uri(dados: bytes) -> tuple[str, dict[str, Any]]:
    """Confere o datagrama e devolve (uri, objeto JSON).

    Levanta PacoteInvalido se: passar de 1472 bytes, não for UTF-8, não for
    JSON, não for um objeto {...}, não tiver uri ou versaoSchema 1.x.
    """
    if len(dados) > TAMANHO_MAXIMO:
        raise PacoteInvalido(f"pacote com {len(dados)} bytes (máximo {TAMANHO_MAXIMO})")
    try:
        obj = json.loads(dados.decode("utf-8"), parse_constant=_rejeitar_constante)
    except (UnicodeDecodeError, json.JSONDecodeError) as erro:
        raise PacoteInvalido(f"JSON inválido: {erro}") from erro

    if not isinstance(obj, dict):
        raise PacoteInvalido("o pacote não é um objeto JSON")
    uri = obj.get("uri")
    if not isinstance(uri, str):
        raise PacoteInvalido("campo uri ausente")
    versao = obj.get("versaoSchema")
    if not isinstance(versao, str) or not _VERSAO_ACEITA.fullmatch(versao):
        raise PacoteInvalido(f"versaoSchema não suportada: {versao!r}")
    return uri, obj


# ---------------------------------------------------------------------------
# Bloco 3 - Conferência de cada campo
# ---------------------------------------------------------------------------

def _inteiro(obj: dict, campo: str, minimo: int, maximo: int | None = None) -> int:
    valor = obj.get(campo)
    # bool é subclasse de int em Python: true não pode valer como 1.
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise PacoteInvalido(f"{campo} deve ser inteiro: {valor!r}")
    if valor < minimo or (maximo is not None and valor > maximo):
        raise PacoteInvalido(f"{campo} fora da faixa: {valor}")
    return valor


def _corrente(obj: dict, campo: str) -> float:
    valor = obj.get(campo)
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise PacoteInvalido(f"{campo} deve ser número: {valor!r}")
    if not math.isfinite(valor) or valor < 0:   # 1e999 vira infinito
        raise PacoteInvalido(f"{campo} inválida: {valor}")
    return float(valor)


def _texto(obj: dict, campo: str, padrao: str | None = None) -> str:
    valor = obj.get(campo, padrao)
    if not isinstance(valor, str):
        raise PacoteInvalido(f"{campo} deve ser texto: {valor!r}")
    return valor


# ---------------------------------------------------------------------------
# Bloco 4 - Leitura do 99/1 e 99/2 -> PacoteMedida
# ---------------------------------------------------------------------------

def _ler_medida(item: Any) -> MedidaFase:
    if not isinstance(item, dict):
        raise PacoteInvalido("item de medidas não é objeto")
    fase = _texto(item, "fase")
    if fase not in FASES:
        raise PacoteInvalido(f"fase desconhecida: {fase!r}")
    meio_ciclo = None
    if item.get("correnteMeioCiclo") is not None:
        meio_ciclo = _corrente(item, "correnteMeioCiclo")
    flags = item.get("flags", [])
    if not isinstance(flags, list) or not all(isinstance(f, str) for f in flags):
        raise PacoteInvalido("flags deve ser lista de textos")
    return MedidaFase(
        fase=fase,
        corrente=_corrente(item, "corrente"),
        corrente_meio_ciclo=meio_ciclo,
        qualidade=_texto(item, "qualidade"),
        flags=tuple(flags),
    )


def ler_pacote_medida(
    obj: dict[str, Any], uri: str, ip: str, t_ns: int, t_iso: str
) -> PacoteMedida:
    """Converte o dicionário de um 99/1 ou 99/2 em PacoteMedida.

    obj e uri vêm de ler_uri(); ip, t_ns e t_iso são da recepção.
    Campos desconhecidos são ignorados (RI-03).
    """
    if uri not in URIS_MEDIDA:
        raise PacoteInvalido(f"uri não é de medidas: {uri!r}")

    lista = obj.get("medidas")
    if not isinstance(lista, list) or not 1 <= len(lista) <= 3:
        raise PacoteInvalido("medidas deve ser lista com 1 a 3 fases")

    teste = obj.get("teste", False)
    if not isinstance(teste, bool):
        raise PacoteInvalido(f"teste deve ser true/false: {teste!r}")

    id_evento = None
    if obj.get("idEvento") is not None:
        id_evento = _inteiro(obj, "idEvento", 0)

    return PacoteMedida(
        uri=uri,
        versao_schema=obj["versaoSchema"],
        id_mu=_inteiro(obj, "idMU", 1, 254),
        sv_id=_texto(obj, "svID", ""),
        num_pct=_inteiro(obj, "numPct", 0),
        estado=_texto(obj, "estado", ""),
        teste=teste,
        smp_cnt=_inteiro(obj, "smpCnt", 0, 9599),
        time_stamping=_texto(obj, "timeStamping"),
        id_evento=id_evento,
        medidas=tuple(_ler_medida(item) for item in lista),
        ip_origem=ip,
        t_recepcao_ns=t_ns,
        t_recepcao_iso=t_iso,
    )


def ler_resposta_mu(dados: bytes) -> tuple[int, bool]:
    """Resposta da MU ao 100/10 -> (refNumPct, reconhecimento).

    O relatório só garante esses dois campos (seção 3.2), então só eles
    são conferidos. Levanta PacoteInvalido se não vierem.
    """
    if len(dados) > TAMANHO_MAXIMO:
        raise PacoteInvalido(f"resposta com {len(dados)} bytes")
    try:
        obj = json.loads(dados.decode("utf-8"), parse_constant=_rejeitar_constante)
    except (UnicodeDecodeError, json.JSONDecodeError) as erro:
        raise PacoteInvalido(f"JSON inválido: {erro}") from erro
    if not isinstance(obj, dict):
        raise PacoteInvalido("a resposta não é um objeto JSON")
    reconhecido = obj.get("reconhecimento")
    if not isinstance(reconhecido, bool):
        raise PacoteInvalido(f"reconhecimento deve ser true/false: {reconhecido!r}")
    return _inteiro(obj, "refNumPct", 0), reconhecido


# ---------------------------------------------------------------------------
# Bloco 5 - Montagem dos pacotes de saída
# ---------------------------------------------------------------------------

def _serializar(obj: dict[str, Any]) -> bytes:
    """JSON compacto em UTF-8 (RI-02), sem espaços."""
    dados = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(dados) > TAMANHO_MAXIMO:
        raise ValueError(f"pacote de saída com {len(dados)} bytes")
    return dados


def montar_trip(
    disparo: Disparo, id_evento_protecao: int, copia: int, num_pct: int, t_trip_iso: str
) -> bytes:
    """101/1 (Código 3, Quadro 13). Chamado 3 vezes, copia = 1, 2 e 3."""
    if copia not in (1, 2, 3):
        raise ValueError(f"copia deve ser 1, 2 ou 3: {copia}")
    pacote = disparo.pacote
    obj: dict[str, Any] = {
        "uri": URI_TRIP,
        "versaoSchema": VERSAO_SCHEMA,
        "evento": EVENTO_TRIP,
        "idOrigem": ID_ORIGEM,
        "numPct": num_pct,
        "idMU": pacote.id_mu,
        "svID": pacote.sv_id,
        "idEventoProtecao": id_evento_protecao,
        "copia": copia,
        "funcao": disparo.funcao,
        "fase": disparo.fase,
        "corrente": round(disparo.corrente, 3),
        "ajuste": disparo.ajuste,
    }
    if pacote.id_evento is not None:
        obj["idEventoMU"] = pacote.id_evento
    obj["timeStampingMedida"] = pacote.time_stamping
    obj["timeStampingRecepcao"] = pacote.t_recepcao_iso
    obj["timeStampingTrip"] = t_trip_iso
    obj["teste"] = pacote.teste
    return _serializar(obj)


def montar_fim_evento(
    disparo: Disparo, id_evento_protecao: int, num_pct: int, t_fim_iso: str, duracao_ms: int
) -> bytes:
    """101/2 (Código 4): a corrente ficou abaixo do pickup por 100 ms (RF-11)."""
    pacote = disparo.pacote
    return _serializar({
        "uri": URI_FIM_EVENTO,
        "versaoSchema": VERSAO_SCHEMA,
        "evento": EVENTO_FIM,
        "idOrigem": ID_ORIGEM,
        "numPct": num_pct,
        "idMU": pacote.id_mu,
        "svID": pacote.sv_id,
        "idEventoProtecao": id_evento_protecao,
        "funcao": disparo.funcao,
        "timeStampingFim": t_fim_iso,
        "duracaoMs": duracao_ms,
        "teste": pacote.teste,
    })


def montar_reconhecimento(
    id_mu: int, num_pct: int, parametro1: int = CADENCIA_RECONHECIDO_MS
) -> bytes:
    """100/10 comando 0, EVENTO_RECONHECIDO (Código 5, RF-10).

    O reenvio (supervisor) usa o mesmo num_pct, para a MU reconhecer a repetição.
    """
    return _serializar({
        "uri": URI_CONTROLE,
        "versaoSchema": VERSAO_SCHEMA,
        "idMU": id_mu,
        "idOrigem": ID_ORIGEM,
        "numPct": num_pct,
        "comando": COMANDO_EVENTO_RECONHECIDO,
        "parametro1": parametro1,
    })

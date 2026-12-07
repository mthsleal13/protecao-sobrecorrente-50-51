"""Thread receptora (despachante). Uma só, prioridade alta.

A cada datagrama da porta 5000:
1. marcar o horário de recepção (base do RT-01);
2. validar (pacotes.py); inválido -> descartar e contar;
3. achar ou criar a thread da MU pelo idMU (registro.py);
4. colocar o pacote na fila dessa MU.

Relatório: seção 3.4, primeiro algoritmo; cenário 5; RF-01, RF-02, RR-01.
"""

from __future__ import annotations

import threading
from typing import Any, Protocol

from modulo2 import relogio
from modulo2.modelos import PacoteMedida
from modulo2.pacotes import (
    URI_ESTADO_MU,
    URIS_MEDIDA,
    PacoteInvalido,
    ler_pacote_medida,
    ler_uri,
)

# ---------------------------------------------------------------------------
# O que a receptora espera das outras partes (escritas depois)
# ---------------------------------------------------------------------------

class Canal(Protocol):
    def receber(self) -> tuple[bytes, str] | None: ...


class FilaMU(Protocol):
    estados_vistos: int

    def entregar(self, pacote: PacoteMedida) -> bool: ...


class Registro(Protocol):
    def obter_ou_criar(self, id_mu: int) -> tuple[FilaMU, bool]: ...
    def obter(self, id_mu: int) -> FilaMU | None: ...


class Log(Protocol):
    def registrar(self, tipo: str, **dados: Any) -> None: ...


# ---------------------------------------------------------------------------
# A thread receptora
# ---------------------------------------------------------------------------

class Receptora(threading.Thread):
    """Lê a porta 5000 e distribui cada pacote para a fila da MU certa.

    Não faz proteção nenhuma: só confere, carimba a hora e encaminha.
    Quanto menos ela fizer, mais rápido o pacote chega à thread da MU.
    """

    def __init__(self, canal: Canal, registro: Registro, log: Log) -> None:
        super().__init__(name="receptora", daemon=True)
        self._canal = canal
        self._registro = registro
        self._log = log
        self._parar = threading.Event()
        # Contadores (só esta thread escreve; outras só leem).
        self.recebidos = 0       # datagramas que chegaram
        self.entregues = 0       # pacotes colocados na fila de uma MU
        self.invalidos = 0       # descartados por formato (RR-01)
        self.estado_mu = 0       # 99/3: só indica presença, não vai para a fila
        self.ignorados = 0       # outra uri (ex.: 101/1 de outro módulo)
        self.fila_cheia = 0      # MU não deu conta: pacote perdido

    # -- ciclo da thread ----------------------------------------------------

    def run(self) -> None:
        while not self._parar.is_set():
            chegou = self._canal.receber()       # espera até 0,2 s
            if chegou is None:
                continue                         # nada chegou: confere se deve parar
            dados, ip = chegou
            try:
                self.processar(dados, ip)
            except Exception as erro:            # nada pode derrubar a receptora
                self._log.registrar("erro_receptora", ip=ip, erro=repr(erro))

    def parar(self) -> None:
        """Pede para a thread terminar (ela sai em até 0,2 s)."""
        self._parar.set()

    # -- um datagrama ---------------------------------------------------------

    def processar(self, dados: bytes, ip: str) -> None:
        """Trata um datagrama. Separado do run() para testar sem rede."""
        # 1. Carimbo de chegada ANTES de tudo: o RT-01 conta a partir daqui.
        t_ns = relogio.agora_ns()
        t_iso = relogio.agora_iso()
        self.recebidos += 1

        # 2. Conferir e traduzir.
        try:
            uri, obj = ler_uri(dados)
            if uri not in URIS_MEDIDA:
                if uri == URI_ESTADO_MU:
                    self.estado_mu += 1
                    self._anotar_estado(obj)
                else:
                    self.ignorados += 1
                return
            pacote = ler_pacote_medida(obj, uri, ip, t_ns, t_iso)
        except PacoteInvalido as erro:
            self.invalidos += 1
            self._log.registrar("pacote_invalido", ip=ip, motivo=str(erro))
            return

        # 3. Achar a thread da MU (ou criar, se é a primeira vez: cenário 5).
        mu, nova = self._registro.obter_ou_criar(pacote.id_mu)
        if nova:
            self._log.registrar("mu_nova", idMU=pacote.id_mu, ip=ip)

        # 4. Entregar na fila dela, sem esperar.
        if mu.entregar(pacote):
            self.entregues += 1
        else:
            self.fila_cheia += 1
            self._log.registrar("fila_cheia", idMU=pacote.id_mu, numPct=pacote.num_pct)

    def _anotar_estado(self, obj: dict) -> None:
        """O 99/3 também gasta um numPct da MU: avisa a thread dela."""
        id_mu = obj.get("idMU")
        if isinstance(id_mu, int) and not isinstance(id_mu, bool):
            mu = self._registro.obter(id_mu)
            if mu is not None:
                mu.estados_vistos += 1

    def contadores(self) -> dict[str, int]:
        """Foto dos contadores, para o log e para os ensaios."""
        return {
            "recebidos": self.recebidos,
            "entregues": self.entregues,
            "invalidos": self.invalidos,
            "estadoMU": self.estado_mu,
            "ignorados": self.ignorados,
            "filaCheia": self.fila_cheia,
        }

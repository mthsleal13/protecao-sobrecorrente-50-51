"""Supervisor. Uma thread, roda a cada 100 ms.

1. Encerra a MU que está há mais de 1 s sem pacote (RF-03, cenário 6).
2. Lê as respostas das MUs ao 100/10 e reenvia o que está sem resposta (RF-10).
3. Faz coletas de lixo curtas, fora das threads de MU (seção 3.5.3).
"""

from __future__ import annotations

import gc
import threading
from typing import Any, Protocol

from modulo2 import relogio
from modulo2.pacotes import PacoteInvalido, ler_resposta_mu
from modulo2.protecao import ThreadMU

PERIODO_S: float = 0.1          # roda a cada 100 ms
CICLOS_POR_GC: int = 10         # coleta de lixo curta a cada 1 s


class Registro(Protocol):
    def listar(self) -> list[ThreadMU]: ...
    def obter(self, id_mu: int) -> ThreadMU | None: ...
    def remover(self, id_mu: int, so_se: ThreadMU | None = None) -> ThreadMU | None: ...


class Trip(Protocol):
    def confirmar(self, ref_num_pct: int, reconhecido: bool) -> int | None: ...
    def reenviar_pendentes(self) -> None: ...


class Canal(Protocol):
    def receber_resposta_mu(self, espera_s: float = 0.0) -> tuple[bytes, str] | None: ...


class Log(Protocol):
    def registrar(self, tipo: str, **dados: Any) -> None: ...


class Supervisor(threading.Thread):

    def __init__(self, registro: Registro, trip: Trip, canal: Canal, log: Log,
                 timeout_mus_s: float = 1.0) -> None:
        super().__init__(name="supervisor", daemon=True)
        self._registro = registro
        self._trip = trip
        self._canal = canal
        self._log = log
        self._timeout_ns = int(timeout_mus_s * 1e9)
        self._parar = threading.Event()
        self._ciclos = 0
        self.mus_encerradas = 0
        self.pior_gc_ms = 0.0

    def run(self) -> None:
        while not self._parar.wait(PERIODO_S):
            try:
                self.ciclo()
            except Exception as erro:          # o supervisor não pode morrer
                self._log.registrar("erro_supervisor", erro=repr(erro))

    def parar(self) -> None:
        self._parar.set()

    def ciclo(self) -> None:
        """Uma rodada (a cada 100 ms). Separado do run() para testar."""
        self._ciclos += 1
        self.encerrar_inativas()
        self.tratar_respostas()
        self._trip.reenviar_pendentes()
        if self._ciclos % CICLOS_POR_GC == 0:
            self.coletar_lixo()

    # 1. MU sumiu (RF-03) ------------------------------------------------

    def encerrar_inativas(self) -> None:
        agora = relogio.agora_ns()
        for mu in self._registro.listar():
            parada_ns = agora - mu.ultimo_pacote_ns
            if parada_ns > self._timeout_ns:
                if self._registro.remover(mu.id_mu, so_se=mu) is not None:
                    self.mus_encerradas += 1
                    self._log.registrar("mu_inativa", idMU=mu.id_mu,
                                        semPacoteMs=parada_ns // 1_000_000)

    # 2. Respostas ao 100/10 (RF-10) --------------------------------------

    def tratar_respostas(self) -> None:
        while (chegou := self._canal.receber_resposta_mu(0.0)) is not None:
            dados, ip = chegou
            try:
                ref, reconhecido = ler_resposta_mu(dados)
            except PacoteInvalido as erro:
                self._log.registrar("resposta_invalida", ip=ip, motivo=str(erro))
                continue
            id_mu = self._trip.confirmar(ref, reconhecido)
            # A resposta também gasta um numPct da MU: não é pacote perdido.
            mu = self._registro.obter(id_mu) if id_mu is not None else None
            if mu is not None:
                mu.respostas_vistas += 1

    # 3. Coleta de lixo curta (seção 3.5.3) --------------------------------

    def coletar_lixo(self) -> None:
        """Só a geração 0 (objetos novos): rápida e previsível."""
        inicio = relogio.agora_ns()
        gc.collect(0)
        ms = relogio.ms_desde(inicio)
        self.pior_gc_ms = max(self.pior_gc_ms, ms)

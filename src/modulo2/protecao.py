"""Thread de uma MU: máquina de estados E0–E3 com as regiões 50 e 51.

Uma thread por MU (exigência do professor). Para cada pacote da fila:
contar perdas pelo numPct, calcular Δt pelo smpCnt, escolher a pior fase,
avaliar a 50 e a 51 com o mesmo pacote e, se alguma disparar, chamar o trip e ir para E2.

Relatório: Figura 4 (estados), Figura 7 (fluxograma), seção 3.4; RF-04, RF-09, RF-11, RF-13.
Regra 2 da arquitetura: esta thread nunca escreve em disco nem dá print (usa o log).
"""

from __future__ import annotations

import queue
import threading
from typing import Any, Protocol

from modulo2 import relogio
from modulo2.funcoes import Funcao50, Funcao51, delta_t, escolher_fase
from modulo2.modelos import Ajustes, Disparo, EstadoMU, PacoteMedida

TAMANHO_FILA: int = 1000          # ~0,8 s de rajada 99/2 (1200 pacotes/s)
ESPERA_FILA_S: float = 0.2        # acorda sem pacote para ver se deve parar
TEMPO_FIM_EVENTO_S: float = 0.1   # 100 ms abaixo do pickup -> 101/2 (RF-11)

# ---------------------------------------------------------------------------
# O que a thread espera das outras partes (escritas depois)
# ---------------------------------------------------------------------------

class FonteAjustes(Protocol):            # config.py
    def ajustes_para(self, id_mu: int) -> Ajustes: ...


class Trip(Protocol):                    # trip.py
    def disparar(self, disparo: Disparo) -> int: ...
    def fim_evento(self, disparo: Disparo, id_evento_protecao: int, duracao_ms: int) -> None: ...


class Log(Protocol):                     # log_eventos.py
    def registrar(self, tipo: str, **dados: Any) -> None: ...


# ---------------------------------------------------------------------------
# A thread de uma MU
# ---------------------------------------------------------------------------

class ThreadMU(threading.Thread):

    def __init__(self, id_mu: int, config: FonteAjustes, trip: Trip, log: Log) -> None:
        super().__init__(name=f"MU{id_mu:02d}", daemon=True)
        self.id_mu = id_mu
        self._config = config
        self._trip = trip
        self._log = log
        self._parar = threading.Event()

        # E0 - Inicialização: cria a fila e zera as funções (Quadro 9).
        self.estado = EstadoMU.INICIALIZACAO
        self._fila: queue.Queue[PacoteMedida | None] = queue.Queue(maxsize=TAMANHO_FILA)
        self._f50 = Funcao50()
        self._f51 = Funcao51()

        # Memória do pacote anterior (para Δt e perdas).
        self._smp_ant: int | None = None
        self._num_pct_ant: int | None = None
        self._t_ant_ns: int | None = None

        # Situação do trip (E2).
        self._disparo: Disparo | None = None
        self._id_evento: int = 0
        self._tempo_abaixo_s: float = 0.0

        # Lidos pelo supervisor e pelos ensaios.
        # Começa com a hora da criação: uma MU recém-criada não pode parecer
        # "sem pacote há muito tempo" para o supervisor.
        self.ultimo_pacote_ns: int = relogio.agora_ns()
        self.processados = 0
        # Perdas (RF-13). O numPct da MU sobe em TODO pacote que ela manda
        # (RF-26 do Módulo 1), inclusive o 99/3 e a resposta ao 100/10, que
        # não passam por esta fila. Por isso eles são descontados das lacunas.
        self.lacunas = 0           # números de numPct que não chegaram na fila
        self.estados_vistos = 0    # 99/3 desta MU (só a receptora escreve)
        self.respostas_vistas = 0  # respostas ao 100/10 (só o supervisor escreve)
        self.fila_maxima = 0       # maior tamanho da fila (ensaio T10)

    # ------------------------------------------------------------------
    # Chamados por OUTRAS threads
    # ------------------------------------------------------------------

    def entregar(self, pacote: PacoteMedida) -> bool:
        """Receptora coloca um pacote na fila. Nunca espera: False se cheia."""
        self.ultimo_pacote_ns = pacote.t_recepcao_ns
        try:
            self._fila.put_nowait(pacote)
        except queue.Full:
            return False
        tamanho = self._fila.qsize()
        if tamanho > self.fila_maxima:
            self.fila_maxima = tamanho
        return True

    @property
    def perdidos(self) -> int:
        """Pacotes perdidos de verdade: lacunas menos o 99/3 e as respostas."""
        return max(0, self.lacunas - self.estados_vistos - self.respostas_vistas)

    def encerrar(self) -> None:
        """Supervisor pede para terminar (1 s sem pacote: cenário 6)."""
        self._parar.set()
        try:
            self._fila.put_nowait(None)      # acorda a thread se ela está esperando
        except queue.Full:
            pass                             # ela vai ver o aviso em até 0,2 s

    # ------------------------------------------------------------------
    # O laço da thread
    # ------------------------------------------------------------------

    def run(self) -> None:
        self._mudar(EstadoMU.MONITORANDO)    # E0 -> E1
        while not self._parar.is_set():
            try:
                pacote = self._fila.get(timeout=ESPERA_FILA_S)
            except queue.Empty:
                continue
            if pacote is None:               # aviso de encerrar
                break
            try:
                self.processar(pacote)
            except Exception as erro:        # um pacote ruim não derruba a MU
                self._log.registrar("erro_mu", idMU=self.id_mu, erro=repr(erro))
        self._mudar(EstadoMU.ENCERRADA)      # -> E3
        self._log.registrar("mu_encerrada", idMU=self.id_mu, processados=self.processados,
                            perdidos=self.perdidos, filaMaxima=self.fila_maxima)

    # ------------------------------------------------------------------
    # Um pacote (Figura 7). Separado do run() para testar sem thread.
    # ------------------------------------------------------------------

    def processar(self, pacote: PacoteMedida) -> None:
        self.processados += 1

        # 1. Perdas: o numPct deveria ser o anterior + 1.
        if self._num_pct_ant is not None:
            lacuna = pacote.num_pct - self._num_pct_ant - 1
            if lacuna > 0:
                self.lacunas += lacuna
        self._num_pct_ant = pacote.num_pct

        # 2. Δt pelo smpCnt (pelo relógio só se a lacuna passar de 1 s).
        dt_relogio = None
        if self._t_ant_ns is not None:
            dt_relogio = (pacote.t_recepcao_ns - self._t_ant_ns) / 1e9
        dt = delta_t(pacote.smp_cnt, self._smp_ant, dt_relogio)
        self._smp_ant = pacote.smp_cnt
        self._t_ant_ns = pacote.t_recepcao_ns

        # 3. Pior fase. Tudo INVALIDA: ignora, sem mudar nada (Cenário 8).
        pior = escolher_fase(pacote.medidas)
        if pior is None:
            return

        # Ajustes lidos a cada pacote: mudança vale no pacote seguinte (Cenário 7).
        ajustes = self._config.ajustes_para(self.id_mu)

        # E2: não dispara de novo (RF-09); só espera o fim do evento.
        if self.estado is EstadoMU.TRIP:
            self._verificar_fim_evento(pior.i50, pior.i51, pior.saturada, dt, ajustes, pacote)
            return

        # 4 e 5. As duas regiões avaliam o MESMO pacote (Figura 4).
        dispara50 = self._f50.avaliar(pior.i50, pior.saturada, ajustes.limite50)
        dispara51 = self._f51.avaliar(pior.i51, dt, ajustes.curva)

        if dispara50:      # a 50 tem preferência: é o defeito mais grave
            self._disparar(Disparo("50", pior.fase50, pior.i50, ajustes.limite50, pacote))
        elif dispara51:
            self._disparar(Disparo("51", pior.fase51, pior.i51, ajustes.pickup, pacote))

    # ------------------------------------------------------------------

    def _disparar(self, disparo: Disparo) -> None:
        # Vai para E2 ANTES de enviar: as cópias 2 e 3 saem desta thread,
        # e ela não pode disparar de novo nesse meio tempo (seção 3.5.3).
        self._mudar(EstadoMU.TRIP)
        self._disparo = disparo
        self._tempo_abaixo_s = 0.0
        self._id_evento = self._trip.disparar(disparo)

    def _verificar_fim_evento(self, i50: float, i51: float, saturada: bool, dt: float,
                              ajustes: Ajustes, pacote: PacoteMedida) -> None:
        """Em E2: corrente abaixo do pickup por 100 ms -> 101/2 e volta a E1."""
        if not saturada and max(i50, i51) < ajustes.pickup:
            self._tempo_abaixo_s += dt
        else:
            self._tempo_abaixo_s = 0.0
        # A tolerância evita que 10 x 0,01 = 0,0999... atrase um pacote.
        if self._tempo_abaixo_s < TEMPO_FIM_EVENTO_S - 1e-9 or self._disparo is None:
            return

        duracao_ms = (pacote.t_recepcao_ns - self._disparo.pacote.t_recepcao_ns) // 1_000_000
        self._trip.fim_evento(self._disparo, self._id_evento, duracao_ms)
        self._f50.zerar()
        self._f51.zerar()
        self._disparo = None
        self._mudar(EstadoMU.MONITORANDO)

    def _mudar(self, novo: EstadoMU) -> None:
        self._log.registrar("estado", idMU=self.id_mu, de=self.estado.value, para=novo.value)
        self.estado = novo

"""Gerador de trip.

- 101/1 em 3 cópias, 1 ms entre elas, mesmo idEventoProtecao (RF-07, RF-08);
- mede o tempo do Módulo 2: envio da 1ª cópia − recepção (RT-01);
- 100/10 comando 0 para a MU, guardado como pendente (RF-10);
- reenvio do 100/10 sem resposta (chamado pelo supervisor);
- 101/2 de fim de evento (optativo, RF-11).

Relatório: seção 3.4 (algoritmo trip), seção 3.5.3 (envio das cópias).
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Protocol

from modulo2 import relogio
from modulo2.modelos import Disparo
from modulo2.pacotes import (
    montar_fim_evento,
    montar_reconhecimento,
    montar_trip,
)

COPIAS: int = 3                    # RF-08
INTERVALO_COPIAS_S: float = 0.001  # 1 ms entre as cópias
ESPERA_RESPOSTA_S: float = 0.1     # 100 ms sem resposta -> reenvia (RF-10)
MAX_REENVIOS: int = 3              # até 3 reenvios


class Canal(Protocol):                         # rede.py
    def enviar_evento(self, dados: bytes) -> int: ...
    def enviar_para_mu(self, dados: bytes, id_mu: int, ip_origem: str) -> bool: ...


class Log(Protocol):                           # log_eventos.py
    def registrar(self, tipo: str, **dados: Any) -> None: ...


@dataclass
class Pendente:
    """Um 100/10 que ainda espera a resposta da MU."""
    id_mu: int
    ip: str
    num_pct: int        # o reenvio usa o MESMO numPct
    dados: bytes        # o pacote pronto, para reenviar igual
    enviado_ns: int     # quando foi enviado da última vez
    reenvios: int = 0


class GeradorTrip:
    """Um só para o programa todo, usado por todas as threads de MU.

    Os contadores (idEventoProtecao, numPct) e a lista de pendentes são
    compartilhados entre threads, então ficam protegidos por uma trava.
    """

    def __init__(self, canal: Canal, log: Log) -> None:
        self._canal = canal
        self._log = log
        self._trava = threading.Lock()
        self._ultimo_id_evento = 0
        self._ultimo_num_pct_evento = 0     # numPct dos 101/1 e 101/2
        self._ultimo_num_pct_comando = 0    # numPct dos 100/10
        self._pendentes: dict[int, Pendente] = {}   # numPct -> pendente
        # Estatística do RT-01 (ensaios T9 e T10).
        self.trips = 0
        self.pior_rt01_ms = 0.0

    # ------------------------------------------------------------------
    # Contadores (uma thread de cada vez)
    # ------------------------------------------------------------------

    def _novo_id_evento(self) -> int:
        with self._trava:
            self._ultimo_id_evento += 1
            return self._ultimo_id_evento

    def _novo_num_pct_evento(self) -> int:
        with self._trava:
            self._ultimo_num_pct_evento += 1
            return self._ultimo_num_pct_evento

    def _novo_num_pct_comando(self) -> int:
        with self._trava:
            self._ultimo_num_pct_comando += 1
            return self._ultimo_num_pct_comando

    # ------------------------------------------------------------------
    # Trip: chamado pela thread da MU (já em E2)
    # ------------------------------------------------------------------

    def disparar(self, disparo: Disparo) -> int:
        """Envia o 101/1 em 3 cópias e o 100/10. Devolve o idEventoProtecao."""
        id_evento = self._novo_id_evento()

        # 1. As 3 cópias, com 1 ms entre elas (o sleep libera o GIL).
        rt01_ms = 0.0
        enviados = 0
        for copia in range(1, COPIAS + 1):
            dados = montar_trip(disparo, id_evento, copia,
                                self._novo_num_pct_evento(), relogio.agora_iso())
            enviados += self._canal.enviar_evento(dados)
            if copia == 1:
                # RT-01: da recepção do pacote até a 1ª cópia sair (<= 5 ms).
                rt01_ms = relogio.ms_desde(disparo.pacote.t_recepcao_ns)
            if copia < COPIAS:
                time.sleep(INTERVALO_COPIAS_S)

        # 2. Reconhecimento para a MU (não tem pressa: vai depois do trip).
        self._enviar_reconhecimento(disparo.pacote.id_mu, disparo.pacote.ip_origem)

        # 3. Estatística e log (fila: não atrasa nada).
        with self._trava:
            self.trips += 1
            self.pior_rt01_ms = max(self.pior_rt01_ms, rt01_ms)
        self._log.registrar(
            "trip", idEventoProtecao=id_evento, idMU=disparo.pacote.id_mu,
            funcao=disparo.funcao, fase=disparo.fase, corrente=disparo.corrente,
            ajuste=disparo.ajuste, rt01Ms=round(rt01_ms, 3), envios=enviados,
            teste=disparo.pacote.teste,
        )
        return id_evento

    def fim_evento(self, disparo: Disparo, id_evento_protecao: int, duracao_ms: int) -> None:
        """Envia o 101/2: a corrente ficou 100 ms abaixo do pickup (RF-11)."""
        dados = montar_fim_evento(disparo, id_evento_protecao, self._novo_num_pct_evento(),
                                  relogio.agora_iso(), duracao_ms)
        self._canal.enviar_evento(dados)
        self._log.registrar("fim_evento", idEventoProtecao=id_evento_protecao,
                            idMU=disparo.pacote.id_mu, duracaoMs=duracao_ms)

    # ------------------------------------------------------------------
    # 100/10 e reenvio (RF-10)
    # ------------------------------------------------------------------

    def _enviar_reconhecimento(self, id_mu: int, ip: str) -> None:
        num_pct = self._novo_num_pct_comando()
        dados = montar_reconhecimento(id_mu, num_pct)
        self._canal.enviar_para_mu(dados, id_mu, ip)
        with self._trava:
            self._pendentes[num_pct] = Pendente(id_mu, ip, num_pct, dados, relogio.agora_ns())

    def confirmar(self, ref_num_pct: int, reconhecido: bool) -> int | None:
        """A MU respondeu ao 100/10 (supervisor chama ao ler a resposta).

        Devolve o idMU que respondeu (None se não havia nada pendente).
        """
        with self._trava:
            pendente = self._pendentes.pop(ref_num_pct, None)
        if pendente is None:
            return None
        self._log.registrar("reconhecimento", idMU=pendente.id_mu, numPct=ref_num_pct,
                            reconhecido=reconhecido, reenvios=pendente.reenvios)
        return pendente.id_mu

    def reenviar_pendentes(self) -> None:
        """Supervisor chama a cada 100 ms: reenvia o que está sem resposta."""
        agora = relogio.agora_ns()
        limite_ns = int(ESPERA_RESPOSTA_S * 1e9)
        with self._trava:
            atrasados = [p for p in self._pendentes.values() if agora - p.enviado_ns >= limite_ns]
        for p in atrasados:
            if p.reenvios >= MAX_REENVIOS:
                with self._trava:
                    self._pendentes.pop(p.num_pct, None)
                self._log.registrar("sem_reconhecimento", idMU=p.id_mu, numPct=p.num_pct)
                continue
            self._canal.enviar_para_mu(p.dados, p.id_mu, p.ip)   # mesmo numPct
            p.reenvios += 1
            p.enviado_ns = agora

    def pendentes(self) -> int:
        with self._trava:
            return len(self._pendentes)

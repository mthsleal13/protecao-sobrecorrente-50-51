"""Ponto de entrada. Monta as peças e liga as threads fixas.

Responsabilidade:
- ler config/rede.json e config/ajustes.json;
- criar o canal UDP, o gerador de trip, o registro de MUs e o log;
- ligar as threads fixas: receptora, supervisor, configuração e log;
- preparar o processo para tempo real: gc.freeze(), gc.disable(), prioridade alta;
- encerrar tudo com Ctrl+C.

Relatório: Quadro 11 (threads) e seção 3.5.3 (previsibilidade).
Uso:  PYTHONPATH=src python3 -m modulo2 [--rede config/rede-local.json]
"""

from __future__ import annotations

import argparse
import gc
import os
import signal
import sys
import time
from pathlib import Path

from modulo2.config import ConfigAjustes, ErroConfig, ler_config_rede
from modulo2.log_eventos import LogEventos
from modulo2.protecao import ThreadMU
from modulo2.receptor import Receptora
from modulo2.rede import CanalUDP
from modulo2.registro import RegistroMUs
from modulo2.supervisor import Supervisor
from modulo2.trip import GeradorTrip

RAIZ = Path(__file__).resolve().parents[2]      # pasta do projeto
PERIODO_STATUS_S = 10.0                         # resumo no log a cada 10 s
SWITCH_INTERVAL_S = 0.001                       # GIL troca de thread a cada 1 ms (padrão: 5 ms)


# ---------------------------------------------------------------------------
# Bloco 1 - Argumentos da linha de comando
# ---------------------------------------------------------------------------

def ler_argumentos(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="modulo2", description="Módulo 2: proteção 50/51")
    p.add_argument("--rede", default=RAIZ / "config/rede.json", type=Path,
                   help="arquivo de rede (use config/rede-local.json para testar sozinho)")
    p.add_argument("--ajustes", default=RAIZ / "config/ajustes.json", type=Path)
    p.add_argument("--log", default=RAIZ / "logs/eventos.jsonl", type=Path)
    p.add_argument("--sem-tela", action="store_true", help="não mostra eventos na tela")
    return p.parse_args(argv)


# ---------------------------------------------------------------------------
# Bloco 2 - Preparar o processo para tempo real (seção 3.5.3)
# ---------------------------------------------------------------------------

def subir_prioridade() -> str:
    """Tenta prioridade alta. Devolve o que conseguiu (vai para o log)."""
    if sys.platform.startswith("linux"):
        try:
            os.sched_setscheduler(0, os.SCHED_FIFO, os.sched_param(50))
            return "SCHED_FIFO 50"
        except (PermissionError, OSError):
            pass
    if sys.platform == "win32":
        import ctypes
        HIGH_PRIORITY_CLASS = 0x80
        kernel32 = ctypes.windll.kernel32
        if kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), HIGH_PRIORITY_CLASS):
            return "HIGH_PRIORITY_CLASS"
        return "normal (falhou SetPriorityClass)"
    try:
        os.nice(-10)
        return "nice -10"
    except (PermissionError, OSError):
        return "normal (sem permissão: rode com sudo para prioridade alta)"


def preparar_tempo_real() -> str:
    """Chamado depois de criar os objetos e antes de ligar as threads."""
    prioridade = subir_prioridade()
    sys.setswitchinterval(SWITCH_INTERVAL_S)  # thread esperando o GIL espera menos
    gc.collect()        # limpa o que sobrou da inicialização
    gc.freeze()         # objetos permanentes: a coleta nunca mais olha para eles
    gc.disable()        # sem coleta automática; o supervisor faz coletas curtas
    return prioridade


def _pedir_parada(_sinal: int, _quadro: object) -> None:
    raise KeyboardInterrupt


# ---------------------------------------------------------------------------
# Bloco 3 - Montar, ligar, esperar Ctrl+C, desligar
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    args = ler_argumentos(argv)

    log = LogEventos(args.log, mostrar_na_tela=not args.sem_tela)
    log.start()

    # 1. Configuração (com erro, o programa nem começa).
    try:
        cfg_rede = ler_config_rede(args.rede)
        config = ConfigAjustes(args.ajustes, log)
    except ErroConfig as erro:
        print(f"Erro de configuração: {erro}", file=sys.stderr)
        log.parar(); log.join(2)
        return 2

    # 2. Rede.
    try:
        canal = CanalUDP(cfg_rede)
    except OSError as erro:
        print(f"Não abriu a porta {cfg_rede.porta_medidas}: {erro}", file=sys.stderr)
        log.parar(); log.join(2)
        return 3

    # 3. As peças. A "fábrica" ensina o registro a montar a thread de uma MU.
    trip = GeradorTrip(canal, log)
    registro = RegistroMUs(lambda id_mu: ThreadMU(id_mu, config, trip, log))
    receptora = Receptora(canal, registro, log)
    supervisor = Supervisor(registro, trip, canal, log, cfg_rede.timeout_mus)

    # 4. Tempo real, depois ligar as threads (a receptora por último).
    prioridade = preparar_tempo_real()
    config.start()
    supervisor.start()
    receptora.start()
    log.registrar("inicio", porta=cfg_rede.porta_medidas, ipBind=cfg_rede.ip_bind,
                  rcvbuf=canal.rcvbuf_real, prioridade=prioridade, pid=os.getpid())
    print("Módulo 2 rodando. Ctrl+C para parar.", flush=True)

    # 5. A thread principal só espera e, a cada 10 s, registra um resumo.
    #    Ctrl+C (SIGINT) e o pedido de encerramento do sistema (SIGTERM)
    #    caem no mesmo desligamento organizado.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, _pedir_parada)
    try:
        while True:
            time.sleep(PERIODO_STATUS_S)
            log.registrar("status", mus=len(registro), trips=trip.trips,
                          piorRt01Ms=round(trip.pior_rt01_ms, 3),
                          piorGcMs=round(supervisor.pior_gc_ms, 3),
                          logDescartados=log.descartados, **receptora.contadores())
    except KeyboardInterrupt:
        pass

    # 6. Desligar na ordem inversa: para de receber, encerra as MUs, grava o log.
    receptora.parar()
    supervisor.parar()
    config.parar()
    mus = registro.encerrar_todas()
    for t in (receptora, supervisor, config, *mus):   # espera as MUs gravarem o resumo
        t.join(1)
    log.registrar("fim", trips=trip.trips, piorRt01Ms=round(trip.pior_rt01_ms, 3),
                  **receptora.contadores())
    log.parar()
    log.join(2)
    canal.fechar()
    return 0

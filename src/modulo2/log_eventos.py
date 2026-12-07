"""Thread de log, prioridade baixa.

As threads de MU nunca escrevem em disco: só colocam o evento numa fila.
Esta thread grava em logs/eventos.jsonl (RR-02) e mostra os eventos
importantes na tela.
"""

from __future__ import annotations

import json
import queue
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TAMANHO_FILA: int = 100_000
ESPERA_S: float = 0.2

# Eventos que também aparecem na tela (bom para a demo).
NA_TELA = {
    "inicio", "fim", "status", "mu_nova", "mu_inativa", "trip", "fim_evento",
    "reconhecimento", "sem_reconhecimento", "ajustes_recarregados",
    "ajustes_invalidos", "erro_receptora", "erro_mu", "erro_supervisor",
}


class LogEventos(threading.Thread):
    """Recebe eventos de todas as threads e grava um por linha (JSON Lines)."""

    def __init__(self, caminho: str | Path, mostrar_na_tela: bool = True) -> None:
        super().__init__(name="log", daemon=True)
        self._caminho = Path(caminho)
        self._na_tela = mostrar_na_tela
        self._fila: queue.Queue[tuple[float, str, str, dict[str, Any]]] = queue.Queue(TAMANHO_FILA)
        self._parar = threading.Event()
        self.descartados = 0      # fila cheia: o evento se perde, a MU não espera

    # ------------------------------------------------------------------
    # Chamado por QUALQUER thread: rápido e nunca espera
    # ------------------------------------------------------------------

    def registrar(self, tipo: str, **dados: Any) -> None:
        """Põe o evento na fila. Formatar e gravar fica para a thread de log."""
        try:
            self._fila.put_nowait((time.time(), threading.current_thread().name, tipo, dados))
        except queue.Full:
            self.descartados += 1

    # ------------------------------------------------------------------
    # A thread de log
    # ------------------------------------------------------------------

    def run(self) -> None:
        self._caminho.parent.mkdir(parents=True, exist_ok=True)
        with self._caminho.open("a", encoding="utf-8") as arquivo:
            while not (self._parar.is_set() and self._fila.empty()):
                try:
                    evento = self._fila.get(timeout=ESPERA_S)
                except queue.Empty:
                    continue
                self._gravar(arquivo, evento)
                # Grava o que mais estiver na fila antes de descarregar no disco.
                while True:
                    try:
                        self._gravar(arquivo, self._fila.get_nowait())
                    except queue.Empty:
                        break
                arquivo.flush()

    def parar(self) -> None:
        """Grava o que falta na fila e termina."""
        self._parar.set()

    def _gravar(self, arquivo: Any, evento: tuple[float, str, str, dict[str, Any]]) -> None:
        instante, thread, tipo, dados = evento
        hora = datetime.fromtimestamp(instante, timezone.utc).isoformat(timespec="milliseconds")
        linha = {"t": hora.replace("+00:00", "Z"), "thread": thread, "tipo": tipo, **dados}
        arquivo.write(json.dumps(linha, ensure_ascii=False, default=str) + "\n")
        if self._na_tela and tipo in NA_TELA:
            hora_local = datetime.fromtimestamp(instante).strftime("%H:%M:%S.%f")[:-3]
            detalhes = " ".join(f"{k}={v}" for k, v in dados.items())
            print(f"{hora_local}  {tipo:<20} {detalhes}", flush=True)

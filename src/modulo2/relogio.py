"""Relógios.

- agora_ns(): monotônico, para MEDIR tempos (RT-01).
- agora_iso(): horário ISO 8601 em UTC com ms, só para escrever nos pacotes.
Relatório: seção 3.5.3.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone


def agora_ns() -> int:
    """Instante em nanossegundos, para medir intervalos.

    Monotônico: nunca anda para trás, mesmo se o relógio do PC for acertado
    (SNTP). Não diz a hora do dia; só serve para subtrair um do outro.
    """
    return time.perf_counter_ns()


def agora_iso() -> str:
    """Hora atual em UTC, no formato dos pacotes: 2026-10-30T14:32:05.471Z."""
    agora = datetime.now(timezone.utc)
    return agora.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def ms_desde(t_ns: int) -> float:
    """Milissegundos passados desde t_ns (obtido com agora_ns)."""
    return (time.perf_counter_ns() - t_ns) / 1_000_000

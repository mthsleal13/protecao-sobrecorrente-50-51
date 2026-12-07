"""Registro das MUs ativas: idMU -> thread da MU.

Usado pela receptora (cria) e pelo supervisor (remove), por isso protegido por trava.
Relatório: cenários 5 e 6; RF-02, RF-03.
"""

from __future__ import annotations

import threading
from typing import Callable

from modulo2.protecao import ThreadMU

# Recebe o idMU e devolve uma ThreadMU nova (ainda não iniciada).
# Quem monta é o main.py, que conhece config, trip e log.
FabricaMU = Callable[[int], ThreadMU]


class RegistroMUs:
    """Lista das MUs ativas, protegida por uma trava (Lock).

    Duas threads mexem nela: a receptora (cria) e o supervisor (remove).
    A trava garante que as duas nunca mexam ao mesmo tempo.
    """

    def __init__(self, fabrica: FabricaMU) -> None:
        self._fabrica = fabrica
        self._mus: dict[int, ThreadMU] = {}
        self._trava = threading.Lock()

    def obter_ou_criar(self, id_mu: int) -> tuple[ThreadMU, bool]:
        """Devolve (thread da MU, True se acabou de ser criada).

        MU nova -> cria a thread, inicia e guarda (cenário 5, RF-02).
        Uma thread que já terminou (E3) é trocada por uma nova.
        """
        with self._trava:
            mu = self._mus.get(id_mu)
            if mu is not None and mu.is_alive():
                return mu, False
            mu = self._fabrica(id_mu)
            mu.start()
            self._mus[id_mu] = mu
            return mu, True

    def obter(self, id_mu: int) -> ThreadMU | None:
        """A thread da MU, se existir (não cria). Usado para o 99/3 e as respostas."""
        with self._trava:
            return self._mus.get(id_mu)

    def remover(self, id_mu: int, so_se: ThreadMU | None = None) -> ThreadMU | None:
        """Tira a MU da lista e pede para a thread terminar (cenário 6).

        so_se: só remove se a thread registrada ainda for essa. Evita apagar
        uma thread nova que a receptora acabou de criar para o mesmo idMU.
        """
        with self._trava:
            mu = self._mus.get(id_mu)
            if mu is None or (so_se is not None and mu is not so_se):
                return None
            del self._mus[id_mu]
        if mu is not None:
            mu.encerrar()
        return mu

    def listar(self) -> list[ThreadMU]:
        """Cópia da lista, para o supervisor percorrer sem segurar a trava."""
        with self._trava:
            return list(self._mus.values())

    def encerrar_todas(self) -> list[ThreadMU]:
        """Desligamento do programa (Ctrl+C). Devolve as threads, para esperar."""
        with self._trava:
            mus = list(self._mus.values())
            self._mus.clear()
        for mu in mus:
            mu.encerrar()
        return mus

    def __len__(self) -> int:
        with self._trava:
            return len(self._mus)

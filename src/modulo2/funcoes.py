"""Funções de proteção, sem rede e sem thread (testáveis com pytest).

Contém:
- delta_t(smpCnt atual, anterior): intervalo pelo contador de amostras (9600/s);
- escolher_fase(medidas): pior fase entre A, B e C (a N fica de fora), ignorando INVALIDA, SATURACAO conta como acima;
- Funcao50: dispara no 2º pacote seguido acima do limite50 (RF-05);
- Funcao51: método do "balde", soma Δt / t(I) até chegar a 1 (Figura 8, RF-06).

Relatório: seção 3.4 (passos 2 a 5), Quadro 9, Cenário 8, RF-04 a RF-06 e RF-12.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from modulo2.curvas import CurvaAjustada
from modulo2.modelos import MedidaFase

# ---------------------------------------------------------------------------
# Bloco 1 - Constantes
# ---------------------------------------------------------------------------

# A MU amostra a 9600 amostras/s; o smpCnt vai de 0 a 9599 e volta a 0 a cada 1 s.
AMOSTRAS_POR_SEGUNDO: int = 9600

# Pacotes seguidos acima do limite50 para a função 50 atuar (RF-05).
PACOTES_CONFIRMACAO_50: int = 2


# ---------------------------------------------------------------------------
# Bloco 2 - Intervalo entre pacotes (passo 2 da seção 3.4)
# ---------------------------------------------------------------------------

def delta_t(
    smp: int,
    smp_ant: int | None,
    dt_relogio: float | None = None,
) -> float:
    """Tempo, em segundos, entre o pacote atual e o anterior da mesma MU.

    Usa o contador de amostras: ((smp - smp_ant) mod 9600) / 9600.
    O "mod" resolve a volta do contador de 9599 para 0.
    - smp_ant None (primeiro pacote): devolve 0, não há anterior.
    - dt_relogio >= 1 s: o contador já deu uma volta inteira e não serve;
      usa a diferença de timeStamping informada por quem chama.
    """
    if dt_relogio is not None and dt_relogio >= 1.0:
        return dt_relogio
    if smp_ant is None:
        return 0.0
    return ((smp - smp_ant) % AMOSTRAS_POR_SEGUNDO) / AMOSTRAS_POR_SEGUNDO


# ---------------------------------------------------------------------------
# Bloco 3 - Escolha da pior fase (passo 3 da seção 3.4)
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class PiorFase:
    """Resultado de escolher_fase: a entrada das funções 50 e 51."""

    fase50: str        # fase com maior I50
    i50: float         # correnteMeioCiclo (99/2) ou corrente (99/1)
    saturada: bool     # a fase da 50 veio com SATURACAO
    fase51: str        # fase com maior I51
    i51: float         # corrente (RMS de 1 ciclo)


FASE_RESIDUAL = "N"     # corrente residual (iA + iB + iC) do Módulo 1


def escolher_fase(medidas: Iterable[MedidaFase]) -> PiorFase | None:
    """Escolhe a pior fase para a 50 e para a 51 (RF-04, RF-12).

    - Fase N (corrente residual) é ignorada: ela é das funções 50N/51N,
      que têm ajustes próprios e não fazem parte deste módulo.
    - Fase INVALIDA é ignorada.
    - Fase SATURACAO vence a disputa da 50 (conta como acima do limite50).
    - Devolve None se nenhuma fase é válida: o pacote não muda o estado
      das funções (Cenário 8).
    """
    validas = [m for m in medidas if m.valida and m.fase != FASE_RESIDUAL]
    if not validas:
        return None

    # Para a 50: primeiro quem está saturada, depois a maior corrente.
    m50 = max(validas, key=lambda m: (m.saturada, m.i50))
    # Para a 51: só a maior corrente de 1 ciclo.
    m51 = max(validas, key=lambda m: m.corrente)

    return PiorFase(
        fase50=m50.fase,
        i50=m50.i50,
        saturada=m50.saturada,
        fase51=m51.fase,
        i51=m51.corrente,
    )


# ---------------------------------------------------------------------------
# Bloco 4 - Função 50: sobrecorrente instantânea (passo 4, RF-05)
# ---------------------------------------------------------------------------

class Funcao50:
    """Conta pacotes seguidos acima do limite50; dispara no 2º.

    Um pacote isolado acima do limite (ruído) não dispara (ensaio T4).
    Cada MU tem o seu objeto, usado só pela thread dela.
    """

    def __init__(self) -> None:
        self.cont50: int = 0

    def avaliar(self, i50: float, saturada: bool, limite50: float) -> bool:
        """Processa um pacote. Devolve True se deve disparar o trip "50"."""
        if saturada or i50 > limite50:
            self.cont50 += 1
        else:
            self.cont50 = 0
        return self.cont50 >= PACOTES_CONFIRMACAO_50

    def zerar(self) -> None:
        """Volta ao estado inicial (E0, ou depois do fim de evento)."""
        self.cont50 = 0


# ---------------------------------------------------------------------------
# Bloco 5 - Função 51: sobrecorrente temporizada, método do balde (passo 5)
# ---------------------------------------------------------------------------

class Funcao51:
    """Integra Δt / t(I) no "balde"; dispara quando ele chega a 1 (Figura 8).

    Cada pacote enche o balde com a fração do tempo da curva que passou.
    Corrente alta enche rápido, corrente baixa enche devagar. Se a corrente
    cai abaixo do pickup, o balde esvazia (Quadro 9).
    """

    def __init__(self) -> None:
        self.balde: float = 0.0

    def avaliar(self, i51: float, dt: float, curva: CurvaAjustada) -> bool:
        """Processa um pacote. Devolve True se deve disparar o trip "51"."""
        if i51 > curva.pickup:
            self.balde += dt / curva.tempo(i51)
        else:
            self.balde = 0.0
        return self.balde >= 1.0

    def zerar(self) -> None:
        """Volta ao estado inicial (E0, ou depois do fim de evento)."""
        self.balde = 0.0

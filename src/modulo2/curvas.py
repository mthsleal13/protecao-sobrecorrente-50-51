"""Curvas de tempo inverso da IEC 60255-151.

t = dial * k / ((I / pickup) ** alfa - 1), com k e alfa das curvas NI, MI e EI.
Relatório: Equação 1, Tabelas 1 e 2.

Só faz contas: não conhece rede, threads nem pacotes (regra 3 da arquitetura).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Bloco 1 - Constantes das curvas (Tabela 1 do relatório)
# ---------------------------------------------------------------------------

# Sigla da curva -> (k, alfa).
CURVAS: dict[str, tuple[float, float]] = {
    "NI": (0.14, 0.02),  # Normal inversa
    "MI": (13.5, 1.0),   # Muito inversa
    "EI": (80.0, 2.0),   # Extremamente inversa
}

# Tempo devolvido quando a corrente não passa do pickup: a função 51 não atua.
TEMPO_INFINITO: float = math.inf


# ---------------------------------------------------------------------------
# Bloco 2 - Curva já ajustada para uma MU ("cálculo antecipado", seção 3.5.3)
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class CurvaAjustada:
    """Curva com pickup e dial de uma MU, pronta para calcular o tempo.

    É criada uma vez, quando os ajustes são carregados (criar_curva), e usada
    a cada pacote pela Funcao51. É imutável, então pode ser compartilhada
    entre threads sem trava (regra 1 da arquitetura).
    """

    nome: str        # "NI", "MI" ou "EI"
    pickup: float    # corrente de partida, em A
    dial: float      # multiplicador de tempo
    k: float
    alfa: float
    fator: float     # dial * k, calculado uma vez só

    def tempo(self, corrente: float) -> float:
        """Tempo de atuação, em segundos, para a corrente dada (Equação 1).

        Devolve TEMPO_INFINITO se a corrente não passa do pickup.
        """
        if corrente <= self.pickup:
            return TEMPO_INFINITO
        return self.fator / ((corrente / self.pickup) ** self.alfa - 1.0)


# ---------------------------------------------------------------------------
# Bloco 3 - Criação da curva, com verificação dos valores
# ---------------------------------------------------------------------------

def criar_curva(nome: str, pickup: float, dial: float) -> CurvaAjustada:
    """Monta a CurvaAjustada a partir dos ajustes de uma MU.

    Levanta ValueError se a curva não existe ou se pickup/dial não são
    positivos. Os limites do usuário (dial de 0,05 a 1,0, pickup < limite50,
    RI-05) são conferidos pelo config.py, que conhece todos os ajustes.
    """
    nome = nome.strip().upper()
    if nome not in CURVAS:
        raise ValueError(
            f"curva desconhecida: {nome!r} (use uma de {sorted(CURVAS)})"
        )
    if not pickup > 0:
        raise ValueError(f"pickup deve ser positivo: {pickup!r}")
    if not dial > 0:
        raise ValueError(f"dial deve ser positivo: {dial!r}")

    k, alfa = CURVAS[nome]
    return CurvaAjustada(
        nome=nome,
        pickup=float(pickup),
        dial=float(dial),
        k=k,
        alfa=alfa,
        fator=dial * k,
    )


# ---------------------------------------------------------------------------
# Bloco 4 - Atalho para cálculos avulsos (testes, gráficos, conferência)
# ---------------------------------------------------------------------------

def tempo_atuacao(corrente: float, curva: str, pickup: float, dial: float) -> float:
    """Calcula o tempo de atuação sem guardar a curva.

    Exemplo (Tabela 2): tempo_atuacao(12, "NI", 6, 0.1) -> cerca de 1,0 s.
    Na thread da MU, use criar_curva() uma vez e depois CurvaAjustada.tempo().
    """
    return criar_curva(curva, pickup, dial).tempo(corrente)

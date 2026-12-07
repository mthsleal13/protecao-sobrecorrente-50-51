"""Configurações comuns dos testes (pytest).

Aqui ficam as peças que vários testes usam:
- dublês (versões falsas e simples) do log, do trip, da config e da rede;
- uma "fábrica" de pacotes de medida com smpCnt, numPct e tempo coerentes.
O pytest carrega este arquivo sozinho; os testes pedem as peças pelo nome.
"""

from __future__ import annotations

import socket
from typing import Any

import pytest

from modulo2.modelos import Ajustes, Disparo, MedidaFase, PacoteMedida

# ---------------------------------------------------------------------------
# Dublês
# ---------------------------------------------------------------------------

class LogFalso:
    """Guarda os eventos numa lista, em vez de gravar em disco."""

    def __init__(self) -> None:
        self.eventos: list[tuple[str, dict[str, Any]]] = []

    def registrar(self, tipo: str, **dados: Any) -> None:
        self.eventos.append((tipo, dados))

    def tipos(self) -> list[str]:
        return [t for t, _ in self.eventos]


class TripFalso:
    """Anota os disparos, em vez de mandar pela rede."""

    def __init__(self) -> None:
        self.disparos: list[Disparo] = []
        self.fins: list[tuple[Disparo, int, int]] = []

    def disparar(self, disparo: Disparo) -> int:
        self.disparos.append(disparo)
        return len(self.disparos)

    def fim_evento(self, disparo: Disparo, id_evento: int, duracao_ms: int) -> None:
        self.fins.append((disparo, id_evento, duracao_ms))


class ConfigFalsa:
    """Mesmos ajustes para todas as MUs; dá para trocar no meio do teste."""

    def __init__(self, ajustes: Ajustes) -> None:
        self.ajustes = ajustes

    def ajustes_para(self, id_mu: int) -> Ajustes:
        return self.ajustes


class CanalFalso:
    """Anota o que seria enviado pela rede."""

    def __init__(self) -> None:
        self.eventos: list[bytes] = []
        self.para_mu: list[tuple[bytes, int, str]] = []

    def enviar_evento(self, dados: bytes) -> int:
        self.eventos.append(dados)
        return 1

    def enviar_para_mu(self, dados: bytes, id_mu: int, ip: str) -> bool:
        self.para_mu.append((dados, id_mu, ip))
        return True


# ---------------------------------------------------------------------------
# Fábrica de pacotes
# ---------------------------------------------------------------------------

class GeradorPacotes:
    """Cria pacotes de uma MU como se viessem em sequência.

    passo = amostras entre pacotes: 96 = 99/1 (10 ms), 8 = 99/2 (0,83 ms).
    """

    def __init__(self, id_mu: int = 3, passo: int = 96) -> None:
        self.id_mu = id_mu
        self.passo = passo
        self.num_pct = 0
        self.smp = 0
        self.t_ns = 1_000_000_000

    def __call__(self, ia: float, meio: float | None = None, qualidade: str = "BOA",
                 outras: float = 2.0, pular: int = 0) -> PacoteMedida:
        """ia = corrente da fase A; outras = fases B e C; meio = meio ciclo (99/2)."""
        n = 1 + pular
        self.num_pct += n
        self.smp = (self.smp + self.passo * n) % 9600
        self.t_ns += int(self.passo * n / 9600 * 1e9)
        medidas = (
            MedidaFase("A", ia, meio, qualidade),
            MedidaFase("B", outras, None if meio is None else outras, "BOA"),
            MedidaFase("C", outras, None if meio is None else outras, "BOA"),
        )
        return PacoteMedida(
            uri="99/1" if meio is None else "99/2", versao_schema="1.0", id_mu=self.id_mu,
            sv_id=f"MU{self.id_mu:02d}", num_pct=self.num_pct, estado="FALTA",
            teste=False, smp_cnt=self.smp, time_stamping="2026-10-30T14:32:05.470Z",
            id_evento=7, medidas=medidas, ip_origem="192.168.10.13",
            t_recepcao_ns=self.t_ns, t_recepcao_iso="2026-10-30T14:32:05.471Z",
        )


# ---------------------------------------------------------------------------
# Fixtures: o teste pede pelo nome do parâmetro
# ---------------------------------------------------------------------------

@pytest.fixture
def ajustes_padrao() -> Ajustes:
    """O bloco "padrao" do relatório: NI, pickup 6 A, dial 0,1, limite50 30 A."""
    return Ajustes.criar("NI", 6.0, 0.1, 30.0)


@pytest.fixture
def log() -> LogFalso:
    return LogFalso()


@pytest.fixture
def trip() -> TripFalso:
    return TripFalso()


@pytest.fixture
def config(ajustes_padrao: Ajustes) -> ConfigFalsa:
    return ConfigFalsa(ajustes_padrao)


@pytest.fixture
def pacotes_99_1() -> GeradorPacotes:
    return GeradorPacotes(passo=96)


@pytest.fixture
def pacotes_99_2() -> GeradorPacotes:
    return GeradorPacotes(passo=8)


@pytest.fixture
def portas_livres() -> tuple[int, int, int]:
    """Três portas UDP livres (o sistema escolhe), para os testes de rede."""
    socks = [socket.socket(socket.AF_INET, socket.SOCK_DGRAM) for _ in range(3)]
    for s in socks:
        s.bind(("127.0.0.1", 0))
    portas = tuple(s.getsockname()[1] for s in socks)
    for s in socks:
        s.close()
    return portas  # type: ignore[return-value]

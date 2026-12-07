"""Teste de ponta a ponta: o módulo sobe, recebe pacotes por UDP e cria uma thread por MU (T1, T3, T8).

Usa as peças de verdade (rede, receptora, registro, threads de MU, trip,
supervisor), em 127.0.0.1 e em portas livres. Só o log é falso.
"""

import json
import socket
import time

import pytest

from modulo2.modelos import Ajustes, ConfigRede
from modulo2.protecao import ThreadMU
from modulo2.receptor import Receptora
from modulo2.rede import CanalUDP
from modulo2.registro import RegistroMUs
from modulo2.supervisor import Supervisor
from modulo2.trip import GeradorTrip

from .conftest import ConfigFalsa, LogFalso


class Modulo2:
    """O Módulo 2 montado como no main.py, mais um "Módulo 6" escutando os trips."""

    def __init__(self, portas):
        p_medidas, p_mu, p_eventos = portas
        self.cfg = ConfigRede("127.0.0.1", "127.0.0.1", p_medidas, p_mu, p_eventos,
                              (), False, 4 * 1024 * 1024, 1.0)
        self.log = LogFalso()
        self.canal = CanalUDP(self.cfg)
        self.trip = GeradorTrip(self.canal, self.log)
        config = ConfigFalsa(Ajustes.criar("NI", 6.0, 0.1, 30.0))
        self.registro = RegistroMUs(lambda i: ThreadMU(i, config, self.trip, self.log))
        self.receptora = Receptora(self.canal, self.registro, self.log)
        self.supervisor = Supervisor(self.registro, self.trip, self.canal, self.log, 1.0)
        self.modulo6 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.modulo6.bind(("127.0.0.1", p_eventos))
        self.modulo6.settimeout(0.5)
        self.envio = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.numpct: dict[int, int] = {}
        self.receptora.start()
        self.supervisor.start()

    def enviar(self, id_mu, corrente=4.0, meio=None):
        n = self.numpct[id_mu] = self.numpct.get(id_mu, 0) + 1
        medidas = [{"fase": f, "corrente": corrente if f == "A" else 4.0, "qualidade": "BOA",
                    **({"correnteMeioCiclo": meio if f == "A" else 4.0} if meio else {})}
                   for f in "ABC"]
        pacote = {"uri": "99/2" if meio else "99/1", "versaoSchema": "1.0", "idMU": id_mu,
                  "numPct": n, "smpCnt": (n * 96) % 9600, "timeStamping": "t", "medidas": medidas}
        self.envio.sendto(json.dumps(pacote).encode(), ("127.0.0.1", self.cfg.porta_medidas))

    def enviar_estado(self, id_mu):
        """99/3: também gasta um numPct da MU (RF-26 do Módulo 1)."""
        n = self.numpct[id_mu] = self.numpct.get(id_mu, 0) + 1
        pacote = {"uri": "99/3", "versaoSchema": "1.0", "idMU": id_mu, "numPct": n}
        self.envio.sendto(json.dumps(pacote).encode(), ("127.0.0.1", self.cfg.porta_medidas))

    def trips_recebidos(self):
        trips = []
        try:
            while True:
                trips.append(json.loads(self.modulo6.recvfrom(2048)[0]))
        except socket.timeout:
            return trips

    def desligar(self):
        self.receptora.parar()
        self.supervisor.parar()
        self.registro.encerrar_todas()
        self.receptora.join(1)
        self.supervisor.join(1)
        self.canal.fechar()
        self.modulo6.close()


@pytest.fixture
def m2(portas_livres):
    modulo = Modulo2(portas_livres)
    yield modulo
    modulo.desligar()


def test_t1_operacao_normal_sem_trip(m2):
    for _ in range(30):
        for id_mu in (1, 2, 3):
            m2.enviar(id_mu, 4.0)
        time.sleep(0.01)
    time.sleep(0.1)
    assert m2.trips_recebidos() == []
    assert m2.receptora.entregues == 90


def test_t8_uma_thread_por_mu_e_encerra_apos_1_s(m2):
    for id_mu in (1, 2, 3):
        m2.enviar(id_mu)
    ultimo_pacote = time.monotonic()          # o "1 s sem pacote" conta daqui
    time.sleep(0.1)
    assert sorted(t.name for t in m2.registro.listar()) == ["MU01", "MU02", "MU03"]
    while len(m2.registro) and time.monotonic() - ultimo_pacote < 3:
        time.sleep(0.01)
    assert len(m2.registro) == 0
    # entre 1 s e 1 s + uma ronda do supervisor (100 ms) + folga
    assert 1.0 <= time.monotonic() - ultimo_pacote < 1.3


def test_t3_falta_vira_trip_na_rede(m2):
    m2.enviar(2, 4.0)
    m2.enviar(2, 12.0, meio=40.0)
    m2.enviar(2, 12.0, meio=40.0)
    trips = m2.trips_recebidos()
    assert [(t["copia"], t["funcao"], t["idMU"]) for t in trips] == [
        (1, "50", 2), (2, "50", 2), (3, "50", 2)]


def test_t13_lixo_na_porta_nao_derruba_nada(m2):
    for lixo in (b"lixo", b"x" * 2000, b'{"uri": "99/1"}'):
        m2.envio.sendto(lixo, ("127.0.0.1", m2.cfg.porta_medidas))
    m2.enviar(1)
    time.sleep(0.2)
    assert m2.receptora.invalidos == 3
    assert m2.receptora.entregues == 1 and m2.receptora.is_alive()


def test_99_3_no_meio_das_medidas_nao_vira_pacote_perdido(m2):
    for _ in range(5):
        m2.enviar(1)
        m2.enviar_estado(1)
    m2.enviar(1)
    time.sleep(0.3)
    mu = m2.registro.obter(1)
    assert mu.lacunas == 5 and mu.perdidos == 0


def _cfg(portas, compartilhar):
    p_medidas, p_mu, p_eventos = portas
    return ConfigRede("127.0.0.1", "127.0.0.1", p_medidas, p_mu, p_eventos,
                      (), False, 1024 * 1024, 1.0, compartilhar)


def test_sem_compartilhar_segundo_modulo2_da_porta_ocupada(portas_livres):
    a = CanalUDP(_cfg(portas_livres, False))
    try:
        with pytest.raises(OSError):
            CanalUDP(_cfg(portas_livres, False))
    finally:
        a.fechar()


def test_compartilhando_outro_programa_ouve_a_mesma_porta(portas_livres):
    a = CanalUDP(_cfg(portas_livres, True))
    outro = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)       # ex.: Módulo 4
    outro.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    outro.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    try:
        outro.bind(("127.0.0.1", portas_livres[0]))                # não dá erro
    finally:
        outro.close()
        a.fechar()

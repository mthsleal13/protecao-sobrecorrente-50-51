"""Testes da thread de uma MU e do registro (T2, T3, T6, T11, T15, RF-13, cenário 7).

A maior parte chama processar() direto, sem ligar a thread: é mais rápido
e dá sempre o mesmo resultado.
"""

import time
from dataclasses import replace

import pytest

from modulo2.modelos import Ajustes, EstadoMU, MedidaFase
from modulo2.protecao import TAMANHO_FILA, ThreadMU
from modulo2.registro import RegistroMUs


@pytest.fixture
def mu(config, trip, log):
    m = ThreadMU(3, config, trip, log)
    m.estado = EstadoMU.MONITORANDO          # como se run() já tivesse começado
    return m


def test_t2_funcao_51_em_1_segundo(mu, trip, pacotes_99_1):
    n = 0
    while not trip.disparos:
        mu.processar(pacotes_99_1(12.0))
        n += 1
    assert trip.disparos[0].funcao == "51"
    assert trip.disparos[0].ajuste == 6.0                 # o ajuste da 51 é o pickup
    assert n * 0.01 == pytest.approx(1.0, rel=0.05)
    assert mu.estado is EstadoMU.TRIP


def test_t3_funcao_50_no_segundo_pacote(mu, trip, pacotes_99_2):
    mu.processar(pacotes_99_2(12.0, meio=40.0))
    assert trip.disparos == []
    mu.processar(pacotes_99_2(12.0, meio=40.0))
    d = trip.disparos[0]
    assert (d.funcao, d.fase, d.corrente, d.ajuste) == ("50", "A", 40.0, 30.0)


def test_t6_sem_repeticao_depois_do_trip(mu, trip, pacotes_99_2):
    for _ in range(500):
        mu.processar(pacotes_99_2(12.0, meio=40.0))
    assert len(trip.disparos) == 1


def test_t11_saturacao_dispara_a_50(mu, trip, pacotes_99_2):
    mu.processar(pacotes_99_2(3.0, meio=3.0, qualidade="SATURACAO"))
    mu.processar(pacotes_99_2(3.0, meio=3.0, qualidade="SATURACAO"))
    assert [d.funcao for d in trip.disparos] == ["50"]


def test_t11_pacote_todo_invalido_nao_muda_nada(mu, trip, pacotes_99_2):
    """Cenário 8: o pacote inválido no meio não zera o contador da 50."""
    mu.processar(pacotes_99_2(3.0, meio=40.0))                       # cont50 = 1
    invalido = replace(pacotes_99_2(0.0, meio=0.0), medidas=tuple(
        MedidaFase(f, 0.0, 0.0, "INVALIDA") for f in "ABC"))
    mu.processar(invalido)                                           # ignorado
    assert trip.disparos == []
    mu.processar(pacotes_99_2(3.0, meio=40.0))                       # cont50 = 2
    assert [d.funcao for d in trip.disparos] == ["50"]


def test_t15_fim_de_evento_depois_de_100_ms(mu, trip, pacotes_99_1):
    while not trip.disparos:
        mu.processar(pacotes_99_1(12.0))
    for n in range(1, 30):
        mu.processar(pacotes_99_1(3.0))
        if trip.fins:
            break
    assert n * 10 == 100                                   # 10 pacotes de 10 ms
    assert mu.estado is EstadoMU.MONITORANDO


def test_corrente_que_volta_reinicia_a_contagem_do_fim(mu, trip, pacotes_99_1):
    while not trip.disparos:
        mu.processar(pacotes_99_1(12.0))
    for i in [3.0] * 5 + [12.0] + [3.0] * 5:              # sobe no meio
        mu.processar(pacotes_99_1(i))
    assert trip.fins == []


def test_rf13_conta_pacotes_perdidos(mu, pacotes_99_1):
    mu.processar(pacotes_99_1(4.0))
    mu.processar(pacotes_99_1(4.0, pular=3))
    mu.processar(pacotes_99_1(4.0))
    assert mu.perdidos == 3


def test_cenario_7_ajuste_novo_vale_no_pacote_seguinte(mu, trip, config, pacotes_99_2):
    mu.processar(pacotes_99_2(4.0, meio=40.0))
    config.ajustes = Ajustes.criar("NI", 6.0, 0.1, 50.0)   # limite50 passa a 50 A
    mu.processar(pacotes_99_2(4.0, meio=40.0))
    assert trip.disparos == []


def test_fila_cheia_recusa_sem_esperar(mu, pacotes_99_2):
    aceitos = [mu.entregar(pacotes_99_2(4.0)) for _ in range(TAMANHO_FILA + 1)]
    assert aceitos.count(False) == 1
    assert mu.fila_maxima == TAMANHO_FILA


# --- thread de verdade + registro --------------------------------------------

def test_registro_cria_uma_thread_por_mu(config, trip, log):
    reg = RegistroMUs(lambda i: ThreadMU(i, config, trip, log))
    a, nova_a = reg.obter_ou_criar(1)
    b, nova_b = reg.obter_ou_criar(1)
    c, _ = reg.obter_ou_criar(2)
    assert nova_a and not nova_b and a is b and a is not c
    assert len(reg) == 2
    reg.encerrar_todas()
    a.join(1); c.join(1)
    assert not a.is_alive() and a.estado is EstadoMU.ENCERRADA


def test_thread_processa_pela_fila(config, trip, log, pacotes_99_2):
    reg = RegistroMUs(lambda i: ThreadMU(i, config, trip, log))
    mu, _ = reg.obter_ou_criar(3)
    mu.entregar(pacotes_99_2(4.0, meio=40.0))
    mu.entregar(pacotes_99_2(4.0, meio=40.0))
    limite = time.monotonic() + 1
    while not trip.disparos and time.monotonic() < limite:
        time.sleep(0.01)
    assert [d.funcao for d in trip.disparos] == ["50"]
    reg.encerrar_todas()


def test_remover_so_se_for_a_mesma_thread(config, trip, log):
    reg = RegistroMUs(lambda i: ThreadMU(i, config, trip, log))
    velha, _ = reg.obter_ou_criar(1)
    assert reg.remover(1, so_se=object()) is None          # outra thread: não remove
    assert reg.remover(1, so_se=velha) is velha
    reg.encerrar_todas()


def test_rf13_99_3_e_respostas_nao_contam_como_perdidos(mu, pacotes_99_1):
    """No Módulo 1, o numPct sobe em todo pacote (RF-26), inclusive 99/3 e respostas."""
    mu.processar(pacotes_99_1(4.0))
    mu.processar(pacotes_99_1(4.0, pular=2))   # 2 números "sumiram" da fila...
    mu.estados_vistos += 1                     # ...um era um 99/3
    mu.respostas_vistas += 1                   # ...e outro, a resposta ao 100/10
    assert mu.lacunas == 2
    assert mu.perdidos == 0

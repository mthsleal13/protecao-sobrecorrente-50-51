"""Testes do gerador de trip, com a rede falsa (T5, T7, RF-08, RF-10).
"""

import json
import threading
import time
from dataclasses import replace

import pytest

from modulo2 import relogio
from modulo2.modelos import Disparo
from modulo2.trip import ESPERA_RESPOSTA_S, MAX_REENVIOS, GeradorTrip

from .conftest import CanalFalso


@pytest.fixture
def canal():
    return CanalFalso()


@pytest.fixture
def gerador(canal, log):
    return GeradorTrip(canal, log)


@pytest.fixture
def disparo(pacotes_99_2):
    # O RT-01 é medido a partir da hora de recepção: usamos "agora".
    pacote = replace(pacotes_99_2(12.0, meio=41.237), t_recepcao_ns=relogio.agora_ns())
    return Disparo("50", "A", 41.237, 30.0, pacote)


def test_t5_tres_copias_com_o_mesmo_id(gerador, canal, disparo):
    id_evento = gerador.disparar(disparo)
    copias = [json.loads(d) for d in canal.eventos]
    assert [c["copia"] for c in copias] == [1, 2, 3]
    assert {c["idEventoProtecao"] for c in copias} == {id_evento}
    assert [c["numPct"] for c in copias] == [1, 2, 3]      # cada cópia tem seu numPct


def test_cada_trip_tem_um_id_novo(gerador, disparo):
    assert [gerador.disparar(disparo) for _ in range(3)] == [1, 2, 3]


def test_rt01_e_medido_e_registrado(gerador, log, disparo):
    gerador.disparar(disparo)
    (dados,) = [d for t, d in log.eventos if t == "trip"]
    assert 0 < dados["rt01Ms"] < 50
    assert gerador.pior_rt01_ms == pytest.approx(dados["rt01Ms"], abs=0.001)


def test_100_10_vai_para_o_ip_de_origem_da_mu(gerador, canal, disparo):
    gerador.disparar(disparo)
    dados, id_mu, ip = canal.para_mu[0]
    assert (json.loads(dados)["comando"], id_mu, ip) == (0, 3, "192.168.10.13")
    assert gerador.pendentes() == 1


def test_t7_sem_resposta_reenvia_3_vezes_e_desiste(gerador, canal, log, disparo):
    gerador.disparar(disparo)
    for _ in range(MAX_REENVIOS + 1):
        time.sleep(ESPERA_RESPOSTA_S + 0.01)
        gerador.reenviar_pendentes()
    enviados = [json.loads(d) for d, _, _ in canal.para_mu]
    assert len(enviados) == 1 + MAX_REENVIOS
    assert {e["numPct"] for e in enviados} == {enviados[0]["numPct"]}   # mesmo numPct
    assert gerador.pendentes() == 0
    assert "sem_reconhecimento" in log.tipos()


def test_resposta_da_mu_tira_dos_pendentes(gerador, canal, log, disparo):
    gerador.disparar(disparo)
    num_pct = json.loads(canal.para_mu[0][0])["numPct"]
    gerador.confirmar(num_pct, True)
    assert gerador.pendentes() == 0
    assert "reconhecimento" in log.tipos()


def test_fim_de_evento_manda_101_2(gerador, canal, disparo):
    id_evento = gerador.disparar(disparo)
    gerador.fim_evento(disparo, id_evento, 1380)
    fim = json.loads(canal.eventos[-1])
    assert (fim["uri"], fim["idEventoProtecao"], fim["duracaoMs"]) == ("101/2", id_evento, 1380)


def test_10_mus_disparando_juntas_tem_ids_diferentes(gerador, disparo):
    ids = []
    threads = [threading.Thread(target=lambda: ids.append(gerador.disparar(disparo)))
               for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(ids) == list(range(1, 11))


def test_confirmar_devolve_o_id_da_mu(gerador, canal, disparo):
    gerador.disparar(disparo)
    num_pct = json.loads(canal.para_mu[0][0])["numPct"]
    assert gerador.confirmar(num_pct, True) == disparo.pacote.id_mu
    assert gerador.confirmar(num_pct, True) is None      # já foi confirmado

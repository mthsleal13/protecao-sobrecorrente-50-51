"""Testes das curvas: tempos da Tabela 2 do relatório (T2).
"""

import math

import pytest

from modulo2.curvas import CURVAS, criar_curva, tempo_atuacao


def test_constantes_da_tabela_1():
    assert CURVAS == {"NI": (0.14, 0.02), "MI": (13.5, 1.0), "EI": (80.0, 2.0)}


@pytest.mark.parametrize(
    "corrente, curva, esperado",
    [
        (12, "NI", 1.0),    # Tabela 2: 12 A, normal inversa ≈ 1,0 s
        (12, "EI", 2.7),    # Tabela 2: 12 A, extremamente inversa ≈ 2,7 s
        (60, "NI", 0.30),   # Tabela 2: 60 A, normal inversa ≈ 0,30 s
        (60, "EI", 0.08),   # Tabela 2: 60 A, extremamente inversa ≈ 0,08 s
    ],
)
def test_tabela_2_pickup_6_dial_01(corrente, curva, esperado):
    assert tempo_atuacao(corrente, curva, 6, 0.1) == pytest.approx(esperado, rel=0.05)


def test_figura_8_tempo_a_9_amperes():
    assert tempo_atuacao(9, "NI", 6, 0.1) == pytest.approx(1.72, abs=0.01)


@pytest.mark.parametrize("corrente", [6.0, 5.0, 0.0])
def test_no_pickup_ou_abaixo_nao_dispara(corrente):
    assert math.isinf(criar_curva("NI", 6, 0.1).tempo(corrente))


def test_tempo_inverso_corrente_maior_tempo_menor():
    curva = criar_curva("MI", 6, 0.1)
    tempos = [curva.tempo(i) for i in (7, 12, 30, 60)]
    assert tempos == sorted(tempos, reverse=True)


def test_dial_dobrado_tempo_dobrado():
    assert tempo_atuacao(12, "NI", 6, 0.2) == pytest.approx(2 * tempo_atuacao(12, "NI", 6, 0.1))


def test_aceita_sigla_minuscula():
    assert criar_curva(" ni ", 6, 0.1).nome == "NI"


@pytest.mark.parametrize(
    "curva, pickup, dial",
    [("XX", 6, 0.1), ("NI", 0, 0.1), ("NI", -6, 0.1), ("NI", 6, 0), ("NI", float("nan"), 0.1)],
)
def test_valores_impossiveis_dao_erro(curva, pickup, dial):
    with pytest.raises(ValueError):
        criar_curva(curva, pickup, dial)

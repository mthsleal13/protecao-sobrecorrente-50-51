"""Testes das funções 50 e 51, sem rede e sem thread (T2, T3, T4, T11).
"""

import pytest

from modulo2.curvas import criar_curva
from modulo2.funcoes import Funcao50, Funcao51, delta_t, escolher_fase
from modulo2.modelos import MedidaFase

# --- delta_t ---------------------------------------------------------------

def test_delta_t_99_1_dez_ms():
    assert delta_t(96, 0) == pytest.approx(0.01)


def test_delta_t_quando_o_contador_da_a_volta():
    assert delta_t(10, 9590) == pytest.approx(20 / 9600)


def test_delta_t_primeiro_pacote_e_zero():
    assert delta_t(500, None) == 0.0


def test_delta_t_lacuna_maior_que_1s_usa_o_relogio():
    assert delta_t(5, 4, dt_relogio=1.5) == 1.5


# --- escolher_fase -----------------------------------------------------------

def medidas(a=(12.41, 41.237, "BOA"), b=(4.98, 5.0, "BOA"), c=(5.01, 5.0, "BOA")):
    return [MedidaFase("A", *a), MedidaFase("B", *b), MedidaFase("C", *c)]


def test_pior_fase_do_codigo_2():
    pior = escolher_fase(medidas())
    assert (pior.fase50, pior.i50, pior.fase51, pior.i51) == ("A", 41.237, "A", 12.41)


def test_fase_invalida_e_ignorada():
    pior = escolher_fase(medidas(c=(50.0, 60.0, "INVALIDA")))
    assert pior.fase50 == "A"


def test_todas_invalidas_devolve_none():
    inv = (50.0, 60.0, "INVALIDA")
    assert escolher_fase(medidas(inv, inv, inv)) is None


def test_saturada_vence_na_funcao_50():                    # T11
    pior = escolher_fase(medidas(c=(3.0, 3.0, "SATURACAO")))
    assert pior.fase50 == "C" and pior.saturada
    assert pior.fase51 == "A"                               # a 51 segue a maior corrente


def test_saturacao_pela_lista_de_flags():
    m = [MedidaFase("A", 3.0, None, "BOA", ("SATURACAO",)), MedidaFase("B", 9.0, None, "BOA")]
    pior = escolher_fase(m)
    assert pior.fase50 == "A" and pior.saturada


def test_99_1_sem_meio_ciclo_usa_a_corrente():
    pior = escolher_fase([MedidaFase("A", 8.0, None, "BOA")])
    assert pior.i50 == 8.0


# --- Funcao50 ------------------------------------------------------------------

def test_t3_dispara_no_segundo_pacote():
    f = Funcao50()
    assert [f.avaliar(40, False, 30) for _ in range(2)] == [False, True]


def test_t4_pico_isolado_nao_dispara():
    f = Funcao50()
    assert not any(f.avaliar(i, False, 30) for i in (40, 10, 40, 10, 40))


def test_exatamente_no_limite_nao_conta():
    f = Funcao50()
    assert not any(f.avaliar(30, False, 30) for _ in range(5))


def test_saturada_conta_como_acima():
    f = Funcao50()
    assert [f.avaliar(1.0, True, 30) for _ in range(2)] == [False, True]


# --- Funcao51 ------------------------------------------------------------------

def pacotes_ate_disparar(correntes, dt, curva):
    f = Funcao51()
    for n, i in enumerate(correntes, start=1):
        if f.avaliar(i, dt, curva):
            return n
    return None


def test_t2_12_amperes_dispara_em_1_segundo():
    curva = criar_curva("NI", 6, 0.1)
    n = pacotes_ate_disparar([12.0] * 500, 0.01, curva)
    assert n * 0.01 == pytest.approx(1.0, rel=0.05)


def test_figura_8_corrente_que_muda():
    curva = criar_curva("NI", 6, 0.1)
    correntes = [12.0] * 50 + [9.0] * 300                  # 0,5 s a 12 A, depois 9 A
    n = pacotes_ate_disparar(correntes, 0.01, curva)
    assert 0.2 + n * 0.01 == pytest.approx(1.56, abs=0.02)


def test_abaixo_do_pickup_o_balde_esvazia():
    curva = criar_curva("NI", 6, 0.1)
    f = Funcao51()
    for _ in range(50):
        f.avaliar(12.0, 0.01, curva)
    assert f.balde == pytest.approx(0.5, abs=0.01)
    f.avaliar(3.0, 0.01, curva)
    assert f.balde == 0.0


def test_no_pickup_nunca_dispara():
    curva = criar_curva("NI", 6, 0.1)
    assert pacotes_ate_disparar([6.0] * 1000, 0.01, curva) is None


def test_fase_n_residual_fica_fora_da_50_e_da_51():
    """O Módulo 1 manda a fase N (iA + iB + iC); ela é da 50N/51N, não daqui."""
    m = medidas() + [MedidaFase("N", 90.0, 95.0, "BOA")]
    pior = escolher_fase(m)
    assert (pior.fase50, pior.fase51) == ("A", "A")


def test_so_a_fase_n_valida_devolve_none():
    m = [MedidaFase("A", 5.0, None, "INVALIDA"), MedidaFase("N", 90.0, None, "BOA")]
    assert escolher_fase(m) is None

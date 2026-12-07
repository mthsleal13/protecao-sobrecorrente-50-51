"""Testes dos pacotes: leitura do 99/2, descarte de inválidos, campos do 101/1 (T5, T13).
"""

import json

import pytest

from modulo2.modelos import Disparo
from modulo2.pacotes import (
    PacoteInvalido,
    ler_pacote_medida,
    ler_resposta_mu,
    ler_uri,
    montar_fim_evento,
    montar_reconhecimento,
    montar_trip,
)

# Código 2 do relatório, com um campo extra no fim.
CODIGO_2 = {
    "uri": "99/2", "versaoSchema": "1.0", "idMU": 3, "svID": "MU03", "numPct": 18422,
    "estado": "FALTA", "teste": False, "smpCnt": 4816,
    "timeStamping": "2026-10-30T14:32:05.470Z", "idEvento": 7,
    "medidas": [
        {"fase": "A", "corrente": 12.410, "correnteMeioCiclo": 41.237, "qualidade": "BOA"},
        {"fase": "B", "corrente": 4.982, "correnteMeioCiclo": 5.004, "qualidade": "BOA"},
        {"fase": "C", "corrente": 5.011, "correnteMeioCiclo": 4.997, "qualidade": "BOA"},
    ],
}


def ler(obj):
    uri, o = ler_uri(json.dumps(obj).encode())
    return ler_pacote_medida(o, uri, "192.168.10.13", 123, "2026-10-30T14:32:05.471Z")


# --- leitura ---------------------------------------------------------------------

def test_le_o_codigo_2():
    p = ler(CODIGO_2)
    assert (p.id_mu, p.num_pct, p.smp_cnt, p.id_evento) == (3, 18422, 4816, 7)
    assert p.medidas[0].corrente_meio_ciclo == 41.237
    assert p.ip_origem == "192.168.10.13"


def test_t13_campo_desconhecido_e_ignorado():
    assert ler({**CODIGO_2, "campoNovo": 1}).id_mu == 3


def test_aceita_qualquer_versao_1x():
    assert ler({**CODIGO_2, "versaoSchema": "1.7"}).versao_schema == "1.7"


@pytest.mark.parametrize(
    "dados",
    [
        b"x" * 1473,                                   # maior que 1472 bytes
        b"{quebrado",                                  # JSON inválido
        b"[1, 2]",                                     # não é objeto
        b"\xff\xfe",                                   # não é UTF-8
        b'{"uri": "99/2"}',                            # sem versaoSchema
        b'{"uri": "99/2", "versaoSchema": "2.0"}',     # versão principal diferente
        b'{"uri": "99/1", "versaoSchema": "1.0", "x": NaN}',
    ],
)
def test_t13_datagrama_invalido_e_recusado(dados):
    with pytest.raises(PacoteInvalido):
        ler_uri(dados)


@pytest.mark.parametrize(
    "mudanca",
    [
        {"idMU": 0}, {"idMU": 300}, {"idMU": True}, {"smpCnt": 9600}, {"numPct": -1},
        {"medidas": []}, {"teste": "sim"}, {"timeStamping": None},
        {"medidas": [{"fase": "D", "corrente": 1, "qualidade": "BOA"}]},
        {"medidas": [{"fase": "A", "corrente": -1, "qualidade": "BOA"}]},
        {"medidas": [{"fase": "A", "corrente": 1e999, "qualidade": "BOA"}]},
    ],
)
def test_t13_campo_errado_e_recusado(mudanca):
    with pytest.raises(PacoteInvalido):
        ler({**CODIGO_2, **mudanca})


def test_99_3_passa_na_primeira_leitura_mas_nao_e_medida():
    uri, obj = ler_uri(b'{"uri": "99/3", "versaoSchema": "1.0", "idMU": 3}')
    assert uri == "99/3"
    with pytest.raises(PacoteInvalido):
        ler_pacote_medida(obj, uri, "ip", 0, "")


# --- montagem (comparada com os Códigos 3, 4 e 5) -------------------------------

@pytest.fixture
def disparo_codigo_3():
    return Disparo("50", "A", 41.237, 30.0, ler(CODIGO_2))


def test_t5_trip_igual_ao_codigo_3(disparo_codigo_3):
    dados = montar_trip(disparo_codigo_3, 42, 1, 118, "2026-10-30T14:32:05.472Z")
    assert json.loads(dados) == {
        "uri": "101/1", "versaoSchema": "1.0", "evento": "TRIP", "idOrigem": "M2", "numPct": 118,
        "idMU": 3, "svID": "MU03", "idEventoProtecao": 42, "copia": 1,
        "funcao": "50", "fase": "A", "corrente": 41.237, "ajuste": 30.0, "idEventoMU": 7,
        "timeStampingMedida": "2026-10-30T14:32:05.470Z",
        "timeStampingRecepcao": "2026-10-30T14:32:05.471Z",
        "timeStampingTrip": "2026-10-30T14:32:05.472Z", "teste": False,
    }
    assert b" " not in dados and len(dados) < 400          # JSON compacto, < 400 bytes


def test_copia_fora_de_1_a_3_da_erro(disparo_codigo_3):
    with pytest.raises(ValueError):
        montar_trip(disparo_codigo_3, 42, 4, 118, "t")


def test_fim_de_evento_igual_ao_codigo_4(disparo_codigo_3):
    dados = montar_fim_evento(disparo_codigo_3, 42, 121, "2026-10-30T14:32:06.852Z", 1380)
    assert json.loads(dados) == {
        "uri": "101/2", "versaoSchema": "1.0", "evento": "FIM_EVENTO", "idOrigem": "M2", "numPct": 121, "idMU": 3,
        "svID": "MU03", "idEventoProtecao": 42, "funcao": "50",
        "timeStampingFim": "2026-10-30T14:32:06.852Z", "duracaoMs": 1380, "teste": False,
    }


def test_reconhecimento_igual_ao_codigo_5():
    assert json.loads(montar_reconhecimento(3, 57)) == {
        "uri": "100/10", "versaoSchema": "1.0", "idMU": 3, "idOrigem": "M2",
        "numPct": 57, "comando": 0, "parametro1": 5,
    }


def test_resposta_da_mu():
    assert ler_resposta_mu(b'{"refNumPct": 57, "reconhecimento": true}') == (57, True)
    with pytest.raises(PacoteInvalido):
        ler_resposta_mu(b'{"refNumPct": 57}')

"""Testes da configuração (T12, T14, RI-01, RI-05).
"""

import json
import os
import time
from pathlib import Path

import pytest

from modulo2.config import ConfigAjustes, ErroConfig, ler_config_rede, validar_ajustes

RAIZ = Path(__file__).resolve().parents[1]
P = {"curva": "NI", "pickup": 6.0, "dial": 0.1, "limite50": 30.0}


def test_le_o_rede_json_do_projeto():
    rede = ler_config_rede(RAIZ / "config/rede.json")
    assert (rede.porta_medidas, rede.porta_comandos_mu, rede.porta_eventos) == (5000, 5001, 5002)


def test_le_o_ajustes_json_do_projeto(log):
    cfg = ConfigAjustes(RAIZ / "config/ajustes.json", log)
    assert cfg.ajustes_para(3).nome_curva == "EI" and cfg.ajustes_para(3).limite50 == 25.0
    assert cfg.ajustes_para(7).nome_curva == "NI"          # MU fora do arquivo: padrão


@pytest.mark.parametrize(
    "conteudo",
    [
        {"padrao": {**P, "pickup": 40.0}},                   # pickup >= limite50 (T14)
        {"padrao": {**P, "dial": 0}},                        # dial zero (risco R7)
        {"padrao": {**P, "dial": 1.5}},                      # dial acima de 1,0
        {"padrao": {**P, "curva": "XX"}},                    # curva desconhecida
        {"padrao": {**P, "pickup": -6.0}},                   # valor negativo
        {"padrao": {**P, "pickup": "6"}},                    # texto no lugar de número
        {"3": P},                                            # falta o "padrao"
        {"padrao": P, "300": P},                             # idMU fora de 1..254
        {"padrao": {"curva": "NI", "pickup": 6, "dail": 0.1, "limite50": 30}},  # digitação
    ],
)
def test_t14_ajuste_invalido_e_rejeitado(conteudo):
    with pytest.raises(ErroConfig):
        validar_ajustes(conteudo)


def test_erro_em_um_bloco_rejeita_o_arquivo_todo():
    with pytest.raises(ErroConfig):
        validar_ajustes({"padrao": P, "3": P, "4": {**P, "dial": 0}})


def salvar(arquivo: Path, conteudo) -> None:
    texto = conteudo if isinstance(conteudo, str) else json.dumps(conteudo)
    arquivo.write_text(texto)
    # Garante que a "data de modificação" mude, mesmo em sistemas de arquivos lentos.
    t = time.time_ns() + 1_000_000_000
    os.utime(arquivo, ns=(t, t))


def test_t12_recarga_sem_parar(tmp_path, log):
    arquivo = tmp_path / "ajustes.json"
    salvar(arquivo, {"padrao": P})
    cfg = ConfigAjustes(arquivo, log)
    assert cfg.ajustes_para(3).limite50 == 30.0
    salvar(arquivo, {"padrao": P, "3": {**P, "limite50": 25.0}})
    assert cfg.verificar() is True
    assert cfg.ajustes_para(3).limite50 == 25.0


def test_t14_arquivo_invalido_mantem_os_ajustes_antigos(tmp_path, log):
    arquivo = tmp_path / "ajustes.json"
    salvar(arquivo, {"padrao": P})
    cfg = ConfigAjustes(arquivo, log)
    salvar(arquivo, {"padrao": {**P, "pickup": 50.0}})
    assert cfg.verificar() is False
    assert cfg.ajustes_para(1).pickup == 6.0
    assert "ajustes_invalidos" in log.tipos()
    salvar(arquivo, "{quebrado")
    assert cfg.verificar() is False
    assert cfg.ajustes_para(1).pickup == 6.0


def test_arquivo_sem_mudanca_nao_recarrega(tmp_path, log):
    arquivo = tmp_path / "ajustes.json"
    salvar(arquivo, {"padrao": P})
    cfg = ConfigAjustes(arquivo, log)
    assert cfg.verificar() is False


def test_partida_com_arquivo_invalido_nao_comeca(tmp_path, log):
    with pytest.raises(ErroConfig):
        ConfigAjustes(tmp_path / "nao_existe.json", log)


def test_compartilhar_porta_e_opcional_e_desligado_por_padrao(tmp_path):
    rede = ler_config_rede(RAIZ / "config/rede.json")
    assert rede.compartilhar_porta is False
    obj = json.loads((RAIZ / "config/rede.json").read_text())
    obj["compartilharPorta"] = "sim"
    arq = tmp_path / "rede.json"
    arq.write_text(json.dumps(obj))
    with pytest.raises(ErroConfig):
        ler_config_rede(arq)

"""Configuração.

- lê config/rede.json -> ConfigRede;
- lê, valida (RI-05) e recarrega com o sistema rodando config/ajustes.json (RI-01);
- MU que não está no arquivo usa o bloco "padrao".

Relatório: seção 2.5 (Código 1), Quadro 11 (thread de configuração, 500 ms),
cenário 7; RI-01, RI-05, risco R7.
"""

from __future__ import annotations

import json
import math
import os
import threading
from pathlib import Path
from typing import Any, Protocol

from modulo2.curvas import CURVAS
from modulo2.modelos import Ajustes, ConfigRede

PERIODO_RECARGA_S: float = 0.5      # Quadro 11: confere o arquivo a cada 500 ms
DIAL_MIN, DIAL_MAX = 0.05, 1.0      # RI-05
CAMPOS_AJUSTE = {"curva", "pickup", "dial", "limite50"}


class ErroConfig(ValueError):
    """Arquivo de configuração com erro (a mensagem diz onde)."""


class Log(Protocol):
    def registrar(self, tipo: str, **dados: Any) -> None: ...


# ---------------------------------------------------------------------------
# Bloco 1 - Leitura do arquivo JSON
# ---------------------------------------------------------------------------

def _ler_json(caminho: Path) -> dict[str, Any]:
    try:
        obj = json.loads(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError as erro:
        raise ErroConfig(f"arquivo não encontrado: {caminho}") from erro
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as erro:
        raise ErroConfig(f"{caminho.name}: não é um JSON válido ({erro})") from erro
    if not isinstance(obj, dict):
        raise ErroConfig(f"{caminho.name}: deveria ser um objeto {{...}}")
    return obj


def _numero(bloco: dict, campo: str, onde: str) -> float:
    valor = bloco.get(campo)
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not math.isfinite(valor):
        raise ErroConfig(f"{onde}: {campo} deve ser um número ({valor!r})")
    return float(valor)


# ---------------------------------------------------------------------------
# Bloco 2 - rede.json
# ---------------------------------------------------------------------------

def ler_config_rede(caminho: str | Path) -> ConfigRede:
    """Lê config/rede.json. Erro -> ErroConfig (o programa nem começa)."""
    caminho = Path(caminho)
    obj = _ler_json(caminho)

    def texto(campo: str) -> str:
        v = obj.get(campo)
        if not isinstance(v, str) or not v:
            raise ErroConfig(f"rede.json: {campo} deve ser texto ({v!r})")
        return v

    def porta(campo: str) -> int:
        v = obj.get(campo)
        if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 65535:
            raise ErroConfig(f"rede.json: {campo} deve ser porta de 1 a 65535 ({v!r})")
        return v

    extras = obj.get("destinosExtrasTrip", [])
    if not isinstance(extras, list) or not all(isinstance(ip, str) for ip in extras):
        raise ErroConfig("rede.json: destinosExtrasTrip deve ser lista de IPs")
    por_formula = obj.get("ipMUPorFormula", False)
    if not isinstance(por_formula, bool):
        raise ErroConfig("rede.json: ipMUPorFormula deve ser true/false")
    compartilhar = obj.get("compartilharPorta", False)
    if not isinstance(compartilhar, bool):
        raise ErroConfig("rede.json: compartilharPorta deve ser true/false")

    return ConfigRede(
        ip_bind=texto("ipBind"),
        broadcast=texto("broadcast"),
        porta_medidas=porta("portaMedidas"),
        porta_comandos_mu=porta("portaComandosMU"),
        porta_eventos=porta("portaEventos"),
        destinos_extras_trip=tuple(extras),
        ip_mu_por_formula=por_formula,
        rcvbuf_bytes=int(_numero(obj, "rcvbufBytes", "rede.json")),
        timeout_mus=_numero(obj, "timeoutMUs", "rede.json"),
        compartilhar_porta=compartilhar,
    )


# ---------------------------------------------------------------------------
# Bloco 3 - ajustes.json: validação (RI-05)
# ---------------------------------------------------------------------------

def _validar_bloco(nome: str, bloco: Any) -> Ajustes:
    onde = f'ajustes.json, bloco "{nome}"'
    if not isinstance(bloco, dict):
        raise ErroConfig(f"{onde}: deveria ser um objeto {{...}}")
    faltando = CAMPOS_AJUSTE - bloco.keys()
    sobrando = bloco.keys() - CAMPOS_AJUSTE
    if faltando or sobrando:   # pega erro de digitação, ex.: "dail" no lugar de "dial"
        partes = []
        if faltando:
            partes.append(f"faltam {sorted(faltando)}")
        if sobrando:
            partes.append(f"campos desconhecidos {sorted(sobrando)}")
        raise ErroConfig(f"{onde}: " + "; ".join(partes))

    curva = bloco["curva"]
    if not isinstance(curva, str) or curva.strip().upper() not in CURVAS:
        raise ErroConfig(f"{onde}: curva deve ser uma de {sorted(CURVAS)} ({curva!r})")
    pickup = _numero(bloco, "pickup", onde)
    dial = _numero(bloco, "dial", onde)
    limite50 = _numero(bloco, "limite50", onde)

    if pickup <= 0 or limite50 <= 0:
        raise ErroConfig(f"{onde}: pickup e limite50 devem ser positivos")
    if not DIAL_MIN <= dial <= DIAL_MAX:
        raise ErroConfig(f"{onde}: dial deve ficar entre {DIAL_MIN} e {DIAL_MAX} ({dial})")
    if pickup >= limite50:
        raise ErroConfig(f"{onde}: pickup ({pickup}) deve ser menor que limite50 ({limite50})")

    return Ajustes.criar(curva, pickup, dial, limite50)


def validar_ajustes(obj: dict[str, Any]) -> tuple[Ajustes, dict[int, Ajustes]]:
    """Confere o arquivo INTEIRO: um erro em qualquer bloco rejeita tudo.

    Devolve (ajustes padrão, {idMU: ajustes}).
    """
    if "padrao" not in obj:
        raise ErroConfig('ajustes.json: falta o bloco "padrao"')
    padrao = _validar_bloco("padrao", obj["padrao"])
    por_mu: dict[int, Ajustes] = {}
    for chave, bloco in obj.items():
        if chave == "padrao":
            continue
        if not chave.isdigit() or not 1 <= int(chave) <= 254:
            raise ErroConfig(f'ajustes.json: chave "{chave}" deve ser "padrao" ou um idMU de 1 a 254')
        por_mu[int(chave)] = _validar_bloco(chave, bloco)
    return padrao, por_mu


# ---------------------------------------------------------------------------
# Bloco 4 - Thread de configuração: recarrega sem parar (RI-01, cenário 7)
# ---------------------------------------------------------------------------

class ConfigAjustes(threading.Thread):
    """Guarda os ajustes em uso e confere o arquivo a cada 500 ms.

    Arquivo novo válido -> troca TUDO de uma vez.
    Arquivo novo inválido -> mantém os anteriores e registra o erro (RI-05).
    """

    def __init__(self, caminho: str | Path, log: Log) -> None:
        super().__init__(name="configuracao", daemon=True)
        self._caminho = Path(caminho)
        self._log = log
        self._parar = threading.Event()
        # Na partida, um arquivo inválido impede o programa de começar.
        self._assinatura = self._assinatura_arquivo()
        self._tabela = validar_ajustes(_ler_json(self._caminho))

    def ajustes_para(self, id_mu: int) -> Ajustes:
        """Chamado pela thread da MU a cada pacote. Rápido: só uma consulta."""
        padrao, por_mu = self._tabela     # uma leitura só: nunca pega meio arquivo
        return por_mu.get(id_mu, padrao)

    def run(self) -> None:
        while not self._parar.wait(PERIODO_RECARGA_S):
            self.verificar()

    def parar(self) -> None:
        self._parar.set()

    def verificar(self) -> bool:
        """Recarrega se o arquivo mudou. True se trocou os ajustes."""
        assinatura = self._assinatura_arquivo()
        if assinatura == self._assinatura:
            return False
        self._assinatura = assinatura
        try:
            nova = validar_ajustes(_ler_json(self._caminho))
        except ErroConfig as erro:
            self._log.registrar("ajustes_invalidos", motivo=str(erro))
            return False
        self._tabela = nova               # troca de uma vez (objeto imutável)
        self._log.registrar("ajustes_recarregados", mus=sorted(nova[1]))
        return True

    def _assinatura_arquivo(self) -> tuple[int, int] | None:
        """Data de modificação + tamanho: muda quando o arquivo é salvo."""
        try:
            info = os.stat(self._caminho)
        except OSError:
            return None
        return info.st_mtime_ns, info.st_size

"""Camada de rede: sockets UDP. WiFi ou cabo, o código é o mesmo.

Oferece:
- recepção na porta 5000 (broadcast e unicast), buffer de 4 MB;
- receber() -> (bytes, ip de origem);
- enviar_evento(bytes): 101/1 e 101/2 em broadcast na 5002 (+ unicast extra opcional);
- enviar_para_mu(bytes, idMU, ip): 100/10 na porta 5001 da MU, para o IP de origem;
- receber_resposta_mu(): respostas da MU ao 100/10.

Nenhum IP fixo aqui: tudo vem de config/rede.json (decisão de 01/12, WiFi).
"""

from __future__ import annotations

import socket

from modulo2.modelos import ConfigRede

# Maior datagrama UDP possível. Lemos tudo para o pacotes.py poder RECUSAR
# o que passar de 1472 bytes (se o buffer fosse menor, o excesso seria
# cortado em silêncio e um pacote grande pareceria normal).
TAMANHO_LEITURA: int = 65535

# A receptora acorda a cada 0,2 s mesmo sem pacote, para ver se deve parar.
ESPERA_RECEBER_S: float = 0.2


class CanalUDP:
    """Os três sockets do Módulo 2, criados a partir do rede.json.

    | socket      | porta         | para quê                              |
    |-------------|---------------|---------------------------------------|
    | _rx         | 5000 (escuta) | recebe 99/1, 99/2, 99/3 das MUs       |
    | _eventos    | qualquer      | envia 101/1 e 101/2 (broadcast, 5002) |
    | _mu         | qualquer      | envia 100/10 e recebe a resposta      |
    """

    def __init__(self, cfg: ConfigRede) -> None:
        self.cfg = cfg

        # --- Recepção das medidas (porta 5000) ---
        self._rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._rx.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if cfg.compartilhar_porta and hasattr(socket, "SO_REUSEPORT"):
            # Vários programas recebem o MESMO broadcast (Linux e Mac).
            self._rx.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        self._rx.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, cfg.rcvbuf_bytes)
        self._rx.bind((cfg.ip_bind, cfg.porta_medidas))
        self._rx.settimeout(ESPERA_RECEBER_S)
        # O sistema pode dar menos do que o pedido (no Linux, limite rmem_max).
        self.rcvbuf_real: int = self._rx.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF)

        # --- Envio dos eventos de proteção (101/1 e 101/2) ---
        self._eventos = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._eventos.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

        # --- Comandos para a MU (100/10) e respostas dela ---
        # A MU responde para o IP:porta de onde o 100/10 saiu, ou seja,
        # para este socket. Por isso ele é separado e fica "ligado" (bind).
        self._mu = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._mu.bind((cfg.ip_bind, 0))   # porta 0: o sistema escolhe uma livre

    # ------------------------------------------------------------------
    # Recepção
    # ------------------------------------------------------------------

    def receber(self) -> tuple[bytes, str] | None:
        """Espera um datagrama na porta 5000 (até 0,2 s).

        Devolve (bytes, ip de origem), ou None se nada chegou no prazo.
        """
        try:
            dados, (ip, _porta) = self._rx.recvfrom(TAMANHO_LEITURA)
        except socket.timeout:
            return None
        return dados, ip

    def receber_resposta_mu(self, espera_s: float = 0.0) -> tuple[bytes, str] | None:
        """Lê uma resposta da MU ao 100/10, se houver (usado pelo supervisor)."""
        self._mu.settimeout(espera_s)
        try:
            dados, (ip, _porta) = self._mu.recvfrom(TAMANHO_LEITURA)
        except (socket.timeout, BlockingIOError):
            return None
        return dados, ip

    # ------------------------------------------------------------------
    # Envio
    # ------------------------------------------------------------------

    def enviar_evento(self, dados: bytes) -> int:
        """Envia 101/1 ou 101/2 em broadcast (5002) e aos destinos extras.

        Devolve para quantos destinos o envio deu certo. Um erro de rede
        não pode derrubar a thread da MU: quem chama decide o que registrar.
        """
        destinos = (self.cfg.broadcast, *self.cfg.destinos_extras_trip)
        enviados = 0
        for ip in destinos:
            try:
                self._eventos.sendto(dados, (ip, self.cfg.porta_eventos))
                enviados += 1
            except OSError:
                pass
        return enviados

    def enviar_para_mu(self, dados: bytes, id_mu: int, ip_origem: str) -> bool:
        """Envia o 100/10 para a porta 5001 da MU. True se saiu.

        Usa o IP de onde veio o pacote da MU (WiFi/DHCP). Só usa a fórmula
        antiga 192.168.10.(10 + idMU) se ipMUPorFormula = true no rede.json.
        """
        try:
            self._mu.sendto(dados, (self.ip_da_mu(id_mu, ip_origem), self.cfg.porta_comandos_mu))
            return True
        except OSError:
            return False

    def ip_da_mu(self, id_mu: int, ip_origem: str) -> str:
        """Endereço da MU: o de origem ou, se configurado, o da fórmula."""
        if not self.cfg.ip_mu_por_formula:
            return ip_origem
        # Prefixo da rede tirado do broadcast: "192.168.10.255" -> "192.168.10."
        prefixo = self.cfg.broadcast.rsplit(".", 1)[0]
        return f"{prefixo}.{10 + id_mu}"

    # ------------------------------------------------------------------

    def fechar(self) -> None:
        for sock in (self._rx, self._eventos, self._mu):
            sock.close()

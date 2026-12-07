"""Simulador do Módulo 1 (papel do mockup 1b).

Publica 99/1 a cada 10 ms para várias MUs, injeta uma falta (99/2 em rajada)
e responde ao 100/10. Serve para testar sem o hardware do Módulo 1.

Exemplos:
  python3 ferramentas/simulador_mu.py                          # 3 MUs, falta de 40 A na MU 2 após 3 s
  python3 ferramentas/simulador_mu.py --corrente 12 --duracao 2  # falta leve: atua a 51
  python3 ferramentas/simulador_mu.py --repetir 2 --tempo 60     # uma falta a cada 2 s (ensaio T9)
  python3 ferramentas/simulador_mu.py --sem-resposta             # não responde o 100/10 (ensaio T7)
  python3 ferramentas/simulador_mu.py --mus 10 --falta-mu 0 --repetir 0.3   # 10 MUs em falta juntas (T10)
"""

from __future__ import annotations

import argparse
import json
import signal
import random
import socket
import threading
import time
from datetime import datetime, timezone

AMOSTRAS_POR_S = 9600
PASSO_NORMAL = 96        # 99/1 a cada 10 ms
PASSO_RAJADA = 8         # 99/2 a cada 0,83 ms (em FALTA)
PASSO_RECONHECIDO = 48   # 99/2 a cada 5 ms (depois do 100/10)
CORRENTE_NORMAL = 4.0    # A, abaixo do pickup de todas as MUs
AUTO_REDUZ_S = 5.0       # sem 100/10, a MU reduz a rajada sozinha (PD-03)


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class MU:
    """Estado de uma MU simulada."""

    def __init__(self, id_mu: int) -> None:
        self.id = id_mu
        self.num_pct = 0
        self.amostras = random.randrange(AMOSTRAS_POR_S)   # cada MU começa num ponto
        self.passo = PASSO_NORMAL
        self.em_falta = False
        self.corrente_falta = 0.0
        self.id_evento = 0
        self.inicio_falta = 0.0
        self.proximo_envio = time.perf_counter()
        self.proximo_estado = time.perf_counter() + 1.0
        self.trava = threading.Lock()      # numPct é usado por 2 threads

    def novo_num_pct(self) -> int:
        """Como na MU real (RF-26): TODO pacote gasta um numPct."""
        with self.trava:
            self.num_pct += 1
            return self.num_pct

    def pacote_estado(self) -> bytes:
        """99/3 (estado e saúde), enviado a cada 1 s."""
        return json.dumps({
            "uri": "99/3", "versaoSchema": "1.0", "idMU": self.id, "svID": f"MU{self.id:02d}",
            "numPct": self.novo_num_pct(), "estado": "FALTA" if self.em_falta else "NORMAL",
            "teste": True, "timeStamping": agora_iso(), "falhas": [],
        }, separators=(",", ":")).encode()

    def pacote(self) -> bytes:
        num_pct = self.novo_num_pct()
        self.amostras += self.passo
        medidas = []
        for fase in "ABC":
            normal = CORRENTE_NORMAL * random.uniform(0.98, 1.02)
            i = self.corrente_falta if (self.em_falta and fase == "A") else normal
            medida = {"fase": fase, "corrente": round(i, 3), "qualidade": "BOA"}
            if self.em_falta:
                medida["correnteMeioCiclo"] = round(i, 3)
            medidas.append(medida)
        obj = {
            "uri": "99/2" if self.em_falta else "99/1",
            "versaoSchema": "1.0", "idMU": self.id, "svID": f"MU{self.id:02d}",
            "numPct": num_pct, "estado": "FALTA" if self.em_falta else "NORMAL",
            "teste": True, "smpCnt": self.amostras % AMOSTRAS_POR_S,
            "timeStamping": agora_iso(), "medidas": medidas,
        }
        if self.em_falta:
            obj["idEvento"] = self.id_evento
        return json.dumps(obj, separators=(",", ":")).encode()

    def comecar_falta(self, corrente: float) -> None:
        self.id_evento += 1
        self.em_falta = True
        self.corrente_falta = corrente
        self.passo = PASSO_RAJADA
        self.inicio_falta = time.perf_counter()

    def terminar_falta(self) -> None:
        self.em_falta = False
        self.passo = PASSO_NORMAL


def ouvir_comandos(sock: socket.socket, mus: dict[int, MU], responder: bool) -> None:
    """Recebe o 100/10 na porta de comandos e responde (como a MU real)."""
    while True:
        try:
            dados, origem = sock.recvfrom(2048)
            cmd = json.loads(dados)
        except (OSError, ValueError):
            continue
        mu = mus.get(cmd.get("idMU"))
        if mu is None or cmd.get("uri") != "100/10":
            continue
        print(f"  MU{mu.id:02d}: recebeu 100/10 (numPct {cmd.get('numPct')}, comando {cmd.get('comando')})"
              + ("" if responder else " -> NÃO responde (--sem-resposta)"), flush=True)
        if not responder:
            continue
        if cmd.get("comando") == 0 and mu.em_falta:
            mu.passo = PASSO_RECONHECIDO              # rajada cai para 5 ms
        resposta = {"uri": "100/10", "versaoSchema": "1.0", "idMU": mu.id,
                    "svID": f"MU{mu.id:02d}", "numPct": mu.novo_num_pct(),
                    "refNumPct": cmd.get("numPct"), "reconhecimento": True,
                    "resultado": "OK", "codigoErro": 0,
                    "estado": "FALTA" if mu.em_falta else "NORMAL"}
        sock.sendto(json.dumps(resposta).encode(), origem)


def parar_com_kill() -> None:
    """Ctrl+C e kill (SIGTERM) param o programa do mesmo jeito."""
    def _parar(_s: int, _q: object) -> None:
        raise KeyboardInterrupt
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, _parar)


def main() -> None:
    p = argparse.ArgumentParser(description="Simulador de MUs (Módulo 1)")
    p.add_argument("--mus", type=int, default=3, help="quantas MUs (ids 1..N)")
    p.add_argument("--destino", default="127.0.0.1", help="IP do Módulo 2 ou broadcast")
    p.add_argument("--porta", type=int, default=5000)
    p.add_argument("--porta-comandos", type=int, default=5001)
    p.add_argument("--falta-mu", type=int, default=2, help="MU que terá a falta (0 = todas, ensaio T10)")
    p.add_argument("--corrente", type=float, default=40.0, help="corrente da falta (A)")
    p.add_argument("--apos", type=float, default=3.0, help="segundos até a 1ª falta")
    p.add_argument("--duracao", type=float, default=0.5, help="duração da falta (s)")
    p.add_argument("--repetir", type=float, default=0.0, help="repete a falta a cada N s (0 = uma vez)")
    p.add_argument("--tempo", type=float, default=0.0, help="para depois de N s (0 = até Ctrl+C)")
    p.add_argument("--sem-resposta", action="store_true", help="não responde o 100/10")
    args = p.parse_args()

    parar_com_kill()
    mus = {i: MU(i) for i in range(1, args.mus + 1)}
    envio = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    envio.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    comandos = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    comandos.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    comandos.bind(("0.0.0.0", args.porta_comandos))
    threading.Thread(target=ouvir_comandos, args=(comandos, mus, not args.sem_resposta),
                     daemon=True).start()

    print(f"Simulando {args.mus} MUs -> {args.destino}:{args.porta}. "
          f"Falta de {args.corrente} A na "
          + ("em todas as MUs" if args.falta_mu == 0 else f"MU{args.falta_mu:02d}")
          + f" em {args.apos} s. Ctrl+C para parar.")
    inicio = time.perf_counter()
    proxima_falta = inicio + args.apos
    faltas = 0
    alvos = list(mus.values()) if args.falta_mu == 0 else [mus[args.falta_mu]]
    try:
        while args.tempo <= 0 or time.perf_counter() - inicio < args.tempo:
            agora = time.perf_counter()
            # Começo e fim da falta (em uma MU, ou em todas com --falta-mu 0).
            if agora >= proxima_falta and not any(m.em_falta for m in alvos):
                faltas += 1
                for alvo in alvos:
                    alvo.comecar_falta(args.corrente)
                if args.repetir <= 0 or faltas % 100 == 1:
                    nomes = "todas as MUs" if len(alvos) > 1 else f"MU{alvos[0].id:02d}"
                    print(f"{nomes}: FALTA nº {faltas}, {args.corrente} A na fase A (99/2 em rajada)", flush=True)
                proxima_falta = agora + args.repetir if args.repetir > 0 else float("inf")
            for alvo in alvos:
                if not alvo.em_falta:
                    continue
                passou = agora - alvo.inicio_falta
                if passou >= args.duracao:
                    alvo.terminar_falta()
                    if args.repetir <= 0:
                        print(f"MU{alvo.id:02d}: fim da falta, volta a {CORRENTE_NORMAL} A", flush=True)
                elif passou >= AUTO_REDUZ_S and alvo.passo == PASSO_RAJADA:
                    alvo.passo = PASSO_RECONHECIDO      # reduz sozinha sem 100/10

            # Envia o que estiver na hora. Se o sleep atrasou, manda os
            # atrasados em seguida: a média e o smpCnt ficam certos.
            for mu in mus.values():
                while mu.proximo_envio <= agora:
                    envio.sendto(mu.pacote(), (args.destino, args.porta))
                    mu.proximo_envio += mu.passo / AMOSTRAS_POR_S
                if mu.proximo_estado <= agora:
                    envio.sendto(mu.pacote_estado(), (args.destino, args.porta))
                    mu.proximo_estado += 1.0
            espera = min(mu.proximo_envio for mu in mus.values()) - time.perf_counter()
            if espera > 0:
                time.sleep(min(espera, 0.01))
    except KeyboardInterrupt:
        pass
    print(f"Simulador parado. Faltas injetadas: {faltas}. "
          f"Pacotes enviados: {sum(m.num_pct for m in mus.values())}.")


if __name__ == "__main__":
    main()

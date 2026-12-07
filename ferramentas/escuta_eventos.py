"""Faz o papel dos Módulos 3 e 6: escuta a porta 5002 e mostra os 101/1 e 101/2.

Como o Módulo 6: abre o relé na 1ª cópia do trip e ignora as repetidas
(mesmo idEventoProtecao). Confere os campos obrigatórios (Apêndice B) e,
no Ctrl+C, mostra um resumo (cópias perdidas, tempo do Módulo 2).

Uso:  python3 ferramentas/escuta_eventos.py [--porta 5002]
"""

from __future__ import annotations

import argparse
import json
import signal
import socket
import time
from datetime import datetime

# Campos obrigatórios do Apêndice B (Código 6).
OBRIGATORIOS = {"uri", "versaoSchema", "idOrigem", "numPct", "idMU", "svID",
                "idEventoProtecao", "funcao", "teste"}
OBRIGATORIOS_TRIP = {"copia", "fase", "corrente", "ajuste", "timeStampingMedida",
                     "timeStampingRecepcao", "timeStampingTrip"}
OBRIGATORIOS_FIM = {"timeStampingFim", "duracaoMs"}


def iso_para_s(texto: str) -> float:
    return datetime.fromisoformat(texto.replace("Z", "+00:00")).timestamp()


def conferir(ev: dict) -> list[str]:
    """Devolve a lista de problemas (vazia = pacote conforme o Apêndice B)."""
    faltam = OBRIGATORIOS - ev.keys()
    if ev.get("uri") == "101/1":
        faltam |= OBRIGATORIOS_TRIP - ev.keys()
        if ev.get("copia") not in (1, 2, 3):
            return [f"copia inválida: {ev.get('copia')}"]
    elif ev.get("uri") == "101/2":
        faltam |= OBRIGATORIOS_FIM - ev.keys()
    problemas = [f"faltam {sorted(faltam)}"] if faltam else []
    if ev.get("funcao") not in ("50", "51"):
        problemas.append(f"funcao inválida: {ev.get('funcao')}")
    return problemas


def parar_com_kill() -> None:
    """Ctrl+C e kill (SIGTERM) param o programa do mesmo jeito."""
    def _parar(_s: int, _q: object) -> None:
        raise KeyboardInterrupt
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, _parar)


def main() -> None:
    p = argparse.ArgumentParser(description="Escuta de eventos (Módulos 3 e 6)")
    p.add_argument("--ip", default="0.0.0.0")
    p.add_argument("--porta", type=int, default=5002)
    args = p.parse_args()

    parar_com_kill()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    if hasattr(socket, "SO_REUSEPORT"):
        # Deixa outro programa (ex.: Módulo 4) ouvir a porta 5002 no mesmo computador.
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    sock.bind((args.ip, args.porta))
    print(f"Escutando eventos de proteção na porta {args.porta}. Ctrl+C para parar.\n")

    eventos: dict[int, dict] = {}        # idEventoProtecao -> resumo
    try:
        while True:
            dados, (ip, _) = sock.recvfrom(65535)
            chegada = time.perf_counter()
            hora = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            try:
                ev = json.loads(dados)
            except ValueError:
                print(f"{hora}  pacote não-JSON de {ip}")
                continue
            problemas = conferir(ev)
            aviso = f"   !! {'; '.join(problemas)}" if problemas else ""
            id_ev = ev.get("idEventoProtecao")

            if ev.get("uri") == "101/1":
                resumo = eventos.setdefault(id_ev, {"copias": set(), "primeira": chegada,
                                                    "tempo_m2_ms": None, "ev": ev})
                repetida = ev.get("copia") in resumo["copias"] or len(resumo["copias"]) > 0
                resumo["copias"].add(ev.get("copia"))
                if not repetida:
                    try:
                        resumo["tempo_m2_ms"] = 1000 * (iso_para_s(ev["timeStampingTrip"])
                                                        - iso_para_s(ev["timeStampingRecepcao"]))
                    except (KeyError, ValueError):
                        pass
                    print(f"{hora}  >>> TRIP #{id_ev}  {ev.get('svID')}  função {ev.get('funcao')}  "
                          f"fase {ev.get('fase')}  {ev.get('corrente')} A (ajuste {ev.get('ajuste')} A)  "
                          f"-> ABRIR RELÉ da MU{ev.get('idMU'):02d}{aviso}")
                    print(f"              tempo no Módulo 2 (trip - recepção): "
                          f"{resumo['tempo_m2_ms']:.0f} ms (resolução de 1 ms)" if resumo["tempo_m2_ms"] is not None else "")
                else:
                    atraso = 1000 * (chegada - resumo["primeira"])
                    print(f"{hora}      cópia {ev.get('copia')} do trip #{id_ev} "
                          f"(+{atraso:.1f} ms, repetida: ignorada){aviso}")
            elif ev.get("uri") == "101/2":
                print(f"{hora}  --- FIM DO EVENTO #{id_ev}  {ev.get('svID')}  "
                      f"duração {ev.get('duracaoMs')} ms{aviso}")
            else:
                print(f"{hora}  uri desconhecida {ev.get('uri')!r} de {ip}")
    except KeyboardInterrupt:
        pass

    print(f"\nResumo: {len(eventos)} trips recebidos.")
    if eventos:
        incompletos = {k: sorted(v["copias"]) for k, v in eventos.items() if len(v["copias"]) < 3}
        tempos = [v["tempo_m2_ms"] for v in eventos.values() if v["tempo_m2_ms"] is not None]
        print(f"  trips com cópia perdida: {len(incompletos)} {incompletos if incompletos else ''}")
        if tempos:
            print(f"  tempo no Módulo 2 pelos horários: maior {max(tempos):.0f} ms "
                  f"(medida precisa: rt01Ms no log do Módulo 2)")


if __name__ == "__main__":
    main()

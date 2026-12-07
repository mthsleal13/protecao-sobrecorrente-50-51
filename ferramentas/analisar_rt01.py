"""Analisa o log do Módulo 2 e resume o RT-01 (ensaios T9 e T10).

Lê os eventos "trip" (campo rt01Ms = recepção do pacote -> 1ª cópia do trip)
e mostra mediana, percentis, pior caso e quantos passaram de 5 ms.
Também mostra o maior tamanho de fila das MUs e os pacotes perdidos.

Uso:  python3 ferramentas/analisar_rt01.py logs/t9.jsonl [--csv resultado.csv]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

LIMITE_MS = 5.0     # RT-01


def percentil(ordenados: list[float], p: float) -> float:
    """Valor abaixo do qual ficam p % das medidas."""
    if not ordenados:
        return float("nan")
    i = min(len(ordenados) - 1, round(p / 100 * (len(ordenados) - 1)))
    return ordenados[i]


def main() -> None:
    a = argparse.ArgumentParser(description="Resumo do RT-01 a partir do log")
    a.add_argument("log", type=Path)
    a.add_argument("--csv", type=Path, help="grava os tempos de cada trip (para gráfico)")
    args = a.parse_args()

    trips, filas, perdidos, inicio = [], {}, 0, None
    for linha in args.log.read_text(encoding="utf-8").splitlines():
        ev = json.loads(linha)
        if ev["tipo"] == "inicio":
            inicio = ev
        elif ev["tipo"] == "trip":
            trips.append(ev)
        elif ev["tipo"] == "mu_encerrada":
            filas[ev["idMU"]] = max(filas.get(ev["idMU"], 0), ev.get("filaMaxima", 0))
            perdidos += ev.get("perdidos", 0)

    tempos = sorted(t["rt01Ms"] for t in trips)
    if not tempos:
        print("Nenhum trip no log.")
        return
    acima = [t for t in tempos if t > LIMITE_MS]

    print(f"Log: {args.log}")
    if inicio:
        print(f"Prioridade do processo: {inicio.get('prioridade')}")
    print(f"\nRT-01 (recepção -> 1ª cópia do trip) em {len(tempos)} trips:")
    print(f"  mediana ........ {percentil(tempos, 50):7.3f} ms")
    print(f"  90 % ........... {percentil(tempos, 90):7.3f} ms")
    print(f"  99 % ........... {percentil(tempos, 99):7.3f} ms")
    print(f"  99,9 % ......... {percentil(tempos, 99.9):7.3f} ms")
    print(f"  pior caso ...... {tempos[-1]:7.3f} ms")
    print(f"  acima de {LIMITE_MS:.0f} ms ... {len(acima)} de {len(tempos)} "
          f"({100 * len(acima) / len(tempos):.2f} %)")
    if acima:
        print(f"  os que passaram: {', '.join(f'{t:.1f}' for t in acima[-10:])} ms")

    # Histograma em texto.
    faixas = [(0, 0.5), (0.5, 1), (1, 2), (2, 5), (5, 10), (10, float("inf"))]
    print("\n  faixa            trips")
    for de, ate in faixas:
        n = sum(1 for t in tempos if de <= t < ate)
        rotulo = f"{de}–{ate} ms" if ate != float("inf") else f"≥ {de} ms"
        barra = "#" * max(1 if n else 0, round(50 * n / len(tempos)))
        print(f"  {rotulo:<14} {n:6d}  {barra}")

    if filas:
        print(f"\nMaior fila de uma MU: {max(filas.values())} pacotes "
              f"({len(filas)} MUs) | pacotes perdidos (numPct): {perdidos}")

    if args.csv:
        with args.csv.open("w", encoding="utf-8") as f:
            f.write("n,idMU,funcao,rt01_ms\n")
            for n, t in enumerate(trips, 1):
                f.write(f"{n},{t['idMU']},{t['funcao']},{t['rt01Ms']}\n")
        print(f"\nTempos gravados em {args.csv}")


if __name__ == "__main__":
    main()

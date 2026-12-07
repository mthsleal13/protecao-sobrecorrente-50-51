"""Gráfico do RT-01 para a apresentação (SVG, só biblioteca padrão).

Uma linha por medição; cada ponto é um trip. Eixo de tempo em escala
logarítmica, linha do limite de 5 ms, mediana e pior caso marcados.

Uso:  python3 ferramentas/grafico_rt01.py docs/resultado-rt01.svg \
          "T9 · prioridade normal=logs/medicoes/t9-mac-normal.jsonl" \
          "T9 · prioridade alta=logs/medicoes/t9-sudo.jsonl" ...
"""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

LIMITE_MS = 5.0
X_MIN, X_MAX = 0.1, 30.0
TICKS = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20]

# Cores (paleta de referência do dataviz, validadas)
SUPERFICIE, TINTA, TINTA_2 = "#ffffff", "#191919", "#666666"
GRADE, EIXO = "#e7e7e7", "#c2c2c2"
PONTO = "#257de0"          # série 1
LIMITE = "#dc3c3d"         # status crítico (sempre com rótulo)

L, R, T, LINHA = 250, 190, 96, 92
# Contorno branco atrás do texto, para o rótulo não se misturar com os pontos.
HALO = f'stroke="{SUPERFICIE}" stroke-width="4" stroke-linejoin="round" paint-order="stroke"'           # margens e altura de cada linha
LARG_PLOT = 640


def x_de(ms: float) -> float:
    ms = min(max(ms, X_MIN), X_MAX)
    frac = (math.log10(ms) - math.log10(X_MIN)) / (math.log10(X_MAX) - math.log10(X_MIN))
    return L + frac * LARG_PLOT


def num(v: float) -> str:
    return f"{v:.2f}".replace(".", ",") if v < 10 else f"{v:.1f}".replace(".", ",")


def ler_tempos(caminho: Path) -> list[float]:
    tempos = []
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        ev = json.loads(linha)
        if ev["tipo"] == "trip":
            tempos.append(ev["rt01Ms"])
    return sorted(tempos)


def main() -> None:
    saida = Path(sys.argv[1])
    series = []
    for arg in sys.argv[2:]:
        nome, caminho = arg.split("=", 1)
        series.append((nome, ler_tempos(Path(caminho))))

    altura = T + LINHA * len(series) + 70
    largura = L + LARG_PLOT + R
    s: list[str] = []
    add = s.append
    add(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largura} {altura}" '
        f'width="{largura}" height="{altura}" font-family="system-ui, -apple-system, '
        f'&quot;Segoe UI&quot;, sans-serif" role="img" aria-labelledby="titulo">')
    add(f'<rect width="100%" height="100%" fill="{SUPERFICIE}"/>')
    add(f'<text id="titulo" x="24" y="34" font-size="20" font-weight="600" fill="{TINTA}">'
        'Tempo do Módulo 2 por trip (RT-01): recepção do pacote → 1ª cópia do trip</text>')
    add(f'<text x="24" y="58" font-size="14" fill="{TINTA_2}">Cada ponto é um trip. '
        'Mac, simulador na mesma máquina. Escala logarítmica.</text>')

    topo, base = T - 10, T + LINHA * len(series)
    # Grade e eixo x
    for t in TICKS:
        x = x_de(t)
        add(f'<line x1="{x:.1f}" y1="{topo}" x2="{x:.1f}" y2="{base}" stroke="{GRADE}" stroke-width="1"/>')
        rot = str(t).replace(".", ",").rstrip("0").rstrip(",") if t < 1 else str(int(t))
        add(f'<text x="{x:.1f}" y="{base + 20}" font-size="13" fill="{TINTA_2}" '
            f'text-anchor="middle" style="font-variant-numeric: tabular-nums">{rot}</text>')
    add(f'<line x1="{L}" y1="{base}" x2="{L + LARG_PLOT}" y2="{base}" stroke="{EIXO}" stroke-width="1"/>')
    add(f'<text x="{L + LARG_PLOT / 2}" y="{base + 44}" font-size="13" fill="{TINTA_2}" '
        'text-anchor="middle">milissegundos</text>')

    # Limite de 5 ms
    xl = x_de(LIMITE_MS)
    add(f'<line x1="{xl:.1f}" y1="{topo - 6}" x2="{xl:.1f}" y2="{base}" stroke="{LIMITE}" '
        'stroke-width="2" stroke-dasharray="6 4"/>')
    add(f'<text x="{xl + 6:.1f}" y="{topo - 2}" font-size="13" font-weight="600" '
        f'fill="{LIMITE}">⚠ limite RT-01: 5 ms</text>')

    sorteio = random.Random(7)               # espalhamento vertical fixo (sempre igual)
    for i, (nome, tempos) in enumerate(series):
        meio = T + LINHA * i + LINHA / 2
        teste, _, prioridade = nome.partition(" · ")
        add(f'<text x="{L - 16}" y="{meio - 4}" font-size="15" font-weight="600" fill="{TINTA}" '
            f'text-anchor="end">{teste}</text>')
        add(f'<text x="{L - 16}" y="{meio + 15}" font-size="13" fill="{TINTA_2}" '
            f'text-anchor="end">{prioridade}</text>')
        if i:
            yl = T + LINHA * i
            add(f'<line x1="24" y1="{yl}" x2="{largura - 24}" y2="{yl}" stroke="{GRADE}" stroke-width="1"/>')

        # Pontos (um por trip)
        add(f'<g fill="{PONTO}" fill-opacity="0.32">')
        for n, t in enumerate(tempos):
            # o pior caso (último) fica no centro, para o anel cair em cima dele
            y = meio if n == len(tempos) - 1 else meio + sorteio.uniform(-24, 24)
            add(f'<circle cx="{x_de(t):.1f}" cy="{y:.1f}" r="2.2"/>')
        add('</g>')

        mediana = tempos[len(tempos) // 2]
        pior = tempos[-1]
        acima = sum(1 for t in tempos if t > LIMITE_MS)
        # Mediana: traço vertical escuro
        xm = x_de(mediana)
        add(f'<line x1="{xm:.1f}" y1="{meio - 30}" x2="{xm:.1f}" y2="{meio + 30}" '
            f'stroke="{TINTA}" stroke-width="2"><title>mediana {num(mediana)} ms</title></line>')
        add(f'<text x="{xm:.1f}" y="{meio - 34}" font-size="12" fill="{TINTA_2}" '
            f'text-anchor="middle" {HALO}>mediana {num(mediana)}</text>')
        # Pior caso: anel escuro com rótulo
        xp = x_de(pior)
        add(f'<circle cx="{xp:.1f}" cy="{meio}" r="6" fill="none" stroke="{SUPERFICIE}" stroke-width="4"/>')
        add(f'<circle cx="{xp:.1f}" cy="{meio}" r="6" fill="none" stroke="{TINTA}" stroke-width="2">'
            f'<title>pior caso {num(pior)} ms</title></circle>')
        add(f'<text x="{xp:.1f}" y="{meio + 26}" font-size="12" fill="{TINTA}" '
            f'text-anchor="middle" {HALO}>pior {num(pior)}</text>')
        # Resumo à direita
        cor = LIMITE if acima else TINTA
        texto = f"{acima} de {len(tempos)} acima de 5 ms"
        add(f'<text x="{L + LARG_PLOT + 24}" y="{meio + 5}" font-size="13" fill="{cor}">{texto}</text>')

    add('</svg>')
    saida.write_text("\n".join(s), encoding="utf-8")
    print(f"Gráfico gravado em {saida}")


if __name__ == "__main__":
    main()

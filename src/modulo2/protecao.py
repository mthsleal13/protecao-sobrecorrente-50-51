"""Thread de uma MU: máquina de estados E0–E3 com as regiões 50 e 51.

Uma thread por MU (exigência do professor). Para cada pacote da fila:
contar perdas pelo numPct, calcular Δt pelo smpCnt, escolher a pior fase,
avaliar a 50 e a 51 com o mesmo pacote e, se alguma disparar, chamar o trip e ir para E2.

Relatório: Figura 4 (estados), Figura 7 (fluxograma), seção 3.4; RF-04, RF-09, RF-13.
"""

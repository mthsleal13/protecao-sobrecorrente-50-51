"""Supervisor. Uma thread, roda a cada 100 ms.

1. Encerra a MU que está há mais de 1 s sem pacote (RF-03, cenário 6).
2. Reenvia o 100/10 sem resposta há mais de 100 ms, até 3 vezes (RF-10).
3. Faz coletas de lixo curtas, fora das threads de MU (seção 3.5.3).
"""

"""Thread receptora (despachante). Uma só, prioridade alta.

A cada datagrama da porta 5000:
1. validar (pacotes.py); inválido -> descartar e contar;
2. marcar o horário de recepção (base do RT-01);
3. achar ou criar a thread da MU pelo idMU (registro.py);
4. colocar o pacote na fila dessa MU.

Relatório: seção 3.4, primeiro algoritmo; cenário 5; RF-01, RF-02.
"""

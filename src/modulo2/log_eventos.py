"""Thread de log, prioridade baixa.

As threads de MU nunca escrevem em disco: só colocam o evento numa fila.
Esta thread grava em logs/eventos.jsonl (RR-02).
"""

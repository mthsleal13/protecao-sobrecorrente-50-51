"""Formato dos pacotes.

Entrada: ler e validar 99/1 e 99/2 (tamanho <= 1472 bytes, JSON, uri, versaoSchema 1.x);
campos desconhecidos são ignorados. Inválido -> descartar e contar (RR-01, RI-03).
Saída: montar 101/1 (trip), 101/2 (fim de evento) e 100/10 (reconhecimento).

Relatório: seção 3.2, Códigos 2 a 5 e Apêndice B.
"""

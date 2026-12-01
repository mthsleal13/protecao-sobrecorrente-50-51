"""Registro das MUs ativas: idMU -> thread da MU.

Usado pela receptora (cria) e pelo supervisor (remove), por isso protegido por trava.
"""

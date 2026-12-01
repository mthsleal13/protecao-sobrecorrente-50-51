"""Ponto de entrada. Monta as peças e liga as threads fixas.

Responsabilidade:
- ler config/rede.json e config/ajustes.json;
- criar o canal UDP, o gerador de trip, o registro de MUs e o log;
- ligar as threads fixas: receptora, supervisor, configuração e log;
- preparar o processo para tempo real: gc.freeze(), gc.disable(), prioridade alta;
- encerrar tudo com Ctrl+C.

Relatório: Quadro 11 (threads) e seção 3.5.3 (previsibilidade).
"""

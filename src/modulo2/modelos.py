"""Tipos de dados trocados entre as partes (todos imutáveis).

Vai conter:
- EstadoMU: E0 Inicialização, E1 Monitorando, E2 Trip, E3 Encerrada (Figura 4);
- MedidaFase: fase, corrente (1 ciclo), correnteMeioCiclo, qualidade, flags;
- PacoteMedida: um 99/1 ou 99/2 já validado + IP de origem + horário de recepção;
- Ajustes: curva, pickup, dial, limite50 (Código 1);
- Disparo: função, fase, corrente, ajuste e o pacote que confirmou o defeito;
- ConfigRede: IPs e portas de config/rede.json.

Por que imutáveis: o mesmo objeto passa de uma thread para outra pela fila sem
precisar de trava.
"""

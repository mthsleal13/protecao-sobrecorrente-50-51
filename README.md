# Módulo 2 – Proteção de sobrecorrente 50/51 em tempo real

Trabalho de SCTR (UFU, 2026/2) – Matheus Leal. Vai implementar o que foi planejado
no relatório da Entrega 1 (TR-02, v1.0). Python 3.12, só biblioteca padrão.

**Estado:** só a estrutura. Cada arquivo `.py` tem apenas a descrição do que vai fazer.
O código vai ser escrito passo a passo. O plano está em `docs/arquitetura.md`.

## Estrutura

```
modulo2-protecao/
├── config/
│   ├── ajustes.json        curva, pickup, dial e limite50 por MU (RI-01)
│   ├── rede.json           IPs e portas da rede WiFi
│   └── rede-local.json     tudo em 127.0.0.1, para testar sozinho
├── src/modulo2/
│   ├── main.py             liga tudo e cria as threads fixas
│   ├── modelos.py          tipos de dados (pacote, ajustes, disparo, estados)
│   ├── rede.py             sockets UDP (WiFi)
│   ├── pacotes.py          lê 99/1 e 99/2; monta 101/1, 101/2 e 100/10
│   ├── receptor.py         thread receptora: valida e despacha por idMU
│   ├── registro.py         idMU -> thread da MU
│   ├── protecao.py         thread de uma MU: máquina de estados E0–E3
│   ├── funcoes.py          funções 50 e 51
│   ├── curvas.py           equação da IEC 60255-151
│   ├── trip.py             3 cópias do 101/1 e o 100/10
│   ├── supervisor.py       timeout de 1 s, reenvio do 100/10, coleta de lixo
│   ├── config.py           leitura, validação e recarga dos ajustes
│   ├── log_eventos.py      thread de log
│   └── relogio.py          relógios
├── ferramentas/
│   ├── simulador_mu.py     faz o papel do Módulo 1
│   └── escuta_eventos.py   faz o papel dos Módulos 3 e 6
└── testes/                 pytest (T1–T15 do relatório)
```

## Ordem sugerida para escrever

1. curvas.py → 2. funcoes.py → 3. modelos.py e pacotes.py → 4. rede.py e receptor.py
→ 5. protecao.py e registro.py → 6. trip.py → 7. supervisor.py e config.py
→ 8. log_eventos.py e main.py → 9. simulador e ensaios (RT-01).

# `rede.py`, `receptor.py` (e `relogio.py`)

## Em uma frase

- **`rede.py`**: as **"portas"** do Módulo 2 para a rede: recebe e envia pacotes UDP.
- **`receptor.py`**: a thread que **recebe cada pacote e entrega para a MU certa**.
- **`relogio.py`**: marca a **hora** em que o pacote chegou.

## Analogia

Pense na **portaria de um prédio**:
- o **`rede.py`** é a **porta e a caixa de correio**: por onde as cartas entram e saem;
- a **receptora** é o **porteiro**: pega cada carta, anota a hora em que chegou, joga fora o que é lixo e põe a carta na caixinha do apartamento certo (a **fila** de cada MU);
- se é a primeira carta de um apartamento novo, o porteiro **cria a caixinha** dele (= cria a thread da MU).

O porteiro **não abre nem responde** as cartas. Só confere e distribui. Quanto menos ele fizer, mais rápido a carta chega a quem decide (a thread da MU).

```
MUs ──WiFi──▶ porta 5000 ──▶ [Receptora] ──fila MU 1──▶ thread MU 1
                                  │       ──fila MU 2──▶ thread MU 2
                                  └─ lixo: descarta e conta
```

## `rede.py`, parte por parte

`CanalUDP(config)` abre as portas de rede. Depois oferece 4 funções:

| Função | O que faz |
|---|---|
| `receber()` | espera um pacote na **5000** → devolve `(bytes, ip)`, ou `None` se nada chegou em 0,2 s |
| `enviar_evento(bytes)` | manda o **trip** para a **5002** (broadcast + IPs extras) |
| `enviar_para_mu(bytes, idMU, ip)` | manda o **100/10** para a **5001** da MU |
| `receber_resposta_mu()` | lê a resposta da MU ao 100/10 |

Dois detalhes:
- **buffer de 4 MB**: uma sala de espera, para não perder pacotes quando várias MUs mandam rajada juntas;
- **lê até 65535 bytes**, para o `pacotes.py` conseguir ver e recusar um pacote grande demais.

## `receptor.py`, parte por parte

A thread fica num laço:

```
repete até mandarem parar:
    pacote = receber()        (espera no máximo 0,2 s)
    processar(pacote)
```

**`processar` faz 4 coisas:**
1. **anota a hora de chegada** (começa a contar os 5 ms)
2. **confere**: lixo → descarta e conta
3. **acha a MU** pelo `idMU` (MU nova → cria a thread dela)
4. **põe na fila da MU**, sem esperar (fila cheia → conta como perdido)

Erro inesperado → anota no log e **continua**.
`parar()` → a thread termina em até 0,2 s.

## `relogio.py`

- `agora_ns()` → **cronômetro**: para **medir** tempo (ex.: os 5 ms)
- `agora_iso()` → **relógio de parede**: `"2026-10-30T14:32:05.471Z"`, para **escrever** no pacote

## Testado (em 127.0.0.1, com registro e log falsos)

| Teste | Resultado |
|---|---|
| 2 MUs mandando 99/1 | uma "caixinha" criada para cada MU, pacotes na fila certa |
| JSON quebrado e pacote de 2000 bytes | descartados, contados e registrados no log |
| 99/3 e 101/1 chegando na 5000 | contado / ignorado, sem ir para a fila |
| fila de uma MU cheia | pacote contado como perdido, receptora segue |
| trip para a 5002 e 100/10 para a 5001 | chegaram |
| resposta da MU ao 100/10 | lida pelo `receber_resposta_mu()` |
| `parar()` | thread terminou em 0,1 s |
| buffer de 4 MB no macOS | concedido inteiro |

## Se o professor perguntar

- **"Por que uma thread só para receber?"** Só existe uma porta 5000. Ela lê rápido e distribui; o trabalho pesado fica nas threads das MUs. Assim, uma MU lenta não atrasa as outras.
- **"O que acontece se uma MU não der conta?"** A fila dela enche e o pacote é contado como perdido. A receptora não espera.
- **"Por que marcar a hora logo na chegada?"** O prazo de 5 ms (RT-01) vai da recepção até o envio do trip. Marcando antes de conferir, a medição inclui todo o trabalho do Módulo 2.
- **"Por que o 100/10 vai para o IP de origem?"** No WiFi a MU pode pegar IP por DHCP. O IP de onde o pacote veio é sempre o certo.
- **"E o buffer de 4 MB?"** Segura cerca de 0,3 s de rajada de 10 MUs sem perder pacote (risco R6).

## Para lembrar depois

- A **prioridade alta** da receptora (Quadro 11) vai ser ajustada no `main.py`.
- No **Linux**, o sistema pode limitar o buffer abaixo de 4 MB (`rmem_max`). O valor real fica em `rcvbuf_real`, para registrar no log.

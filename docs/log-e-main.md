# `log_eventos.py` e `main.py`

## Em uma frase

- **`log_eventos.py`**: a thread que **anota tudo o que acontece** num arquivo (`logs/eventos.jsonl`) e mostra o importante na tela.
- **`main.py`**: o **botão de ligar**. Monta todas as peças, prepara o computador para tempo real, liga as threads e desliga tudo com Ctrl+C.

## Analogia

- O **log** é o **secretário com um caderno**. Ninguém para o que está fazendo para escrever: cada um **deixa um bilhete na caixa** dele (a fila), e o secretário passa tudo para o caderno com calma. A enfermeira (thread da MU) nunca perde tempo escrevendo.
- O **main** é o **gerente que abre a loja**: liga as luzes (rede), chama os funcionários (threads), coloca cada um no seu posto e, no fim do dia, fecha tudo **na ordem certa**.

---

## `log_eventos.py`, parte por parte

**1. `registrar("trip", idMU=3, ...)`: qualquer thread chama**
- só **põe o bilhete na fila** e volta. Não formata nem grava nada (alguns microssegundos)
- fila cheia (100 mil bilhetes) → o bilhete é descartado e contado. **Nunca espera** (RR-02)

**2. `run()`: a thread de log**
- tira os bilhetes da fila e grava **um por linha** em JSON:
  `{"t": "2026-12-07T15:14:54.008Z", "thread": "MU03", "tipo": "trip", "idMU": 3, "rt01Ms": 0.298, ...}`
- eventos importantes também aparecem **na tela** (bom para a demo):
  `12:14:54.008  trip  idEventoProtecao=1 idMU=3 funcao=50 fase=A corrente=45.0 rt01Ms=0.298`

**3. `parar()`**: grava o que ainda está na fila e fecha o arquivo.

## `main.py`, parte por parte

```
1. lê rede.json e ajustes.json   (erro → mensagem e sai com código 2)
2. abre a rede                   (porta ocupada → mensagem e sai com código 3)
3. monta as peças: trip, registro, receptora, supervisor
4. prepara tempo real            → liga as threads (receptora por último)
5. espera; a cada 10 s grava um "status" no log
6. Ctrl+C → desliga na ordem: para de receber → encerra as MUs → grava o log → fecha a rede
```

**A "fábrica" das MUs:** o `main` ensina o registro a montar a thread de uma MU nova:
`RegistroMUs(lambda id_mu: ThreadMU(id_mu, config, trip, log))`.
É uma "receita": o registro só a usa quando chega uma MU nova.

**`preparar_tempo_real()`: as defesas da seção 3.5.3**

| O que faz | Para quê |
|---|---|
| **prioridade alta** (Linux: `SCHED_FIFO`; Windows: classe alta; Mac: `nice`) | o sistema atende o Módulo 2 antes dos outros programas |
| `gc.collect()` + **`gc.freeze()`** | a coleta de lixo nunca mais olha os objetos permanentes |
| **`gc.disable()`** | sem limpeza automática em hora aleatória; o supervisor faz limpezas curtas |
| `sys.setswitchinterval(0.001)` | uma thread esperando a vez (o GIL) espera no máximo cerca de 1 ms, e não 5 ms |

A prioridade alta precisa de permissão de administrador (`sudo`). Sem ela, o programa roda assim mesmo e avisa no log: `prioridade=normal (sem permissão...)`.

## Como rodar

```bash
# testar sozinho, tudo em 127.0.0.1:
PYTHONPATH=src python3 -m modulo2 --rede config/rede-local.json

# na rede WiFi do laboratório (com prioridade alta):
sudo PYTHONPATH=src python3 -m modulo2
```

Ctrl+C para parar. O registro completo fica em `logs/eventos.jsonl`.

## Testado: o programa inteiro rodando

Com um script fazendo o papel das MUs (porta 5000) e do Módulo 6 (porta 5002):

| O que aconteceu | Resultado |
|---|---|
| MU 1 e MU 3 começam a mandar 99/1 | `mu_nova` para cada uma |
| falta de 45 A na MU 3 (99/2) | **trip 50**, 3 cópias no Módulo 6, **RT-01 = 0,3 ms** |
| MU 3 recebe o 100/10 e responde | `reconhecimento` |
| corrente cai abaixo do pickup | **101/2** chega no Módulo 6, depois de cerca de 100 ms |
| Ctrl+C | desligou em ordem, gravou `fim`, código 0 |
| `kill` (SIGTERM) | também desligou em ordem |
| porta 5000 já ocupada | mensagem clara e saída com código 3 |

## Se o professor perguntar

- **"Por que uma thread só para o log?"** Escrever em disco pode demorar milissegundos. Se a thread da MU escrevesse, um trip poderia atrasar. Com a fila, ela só deixa o bilhete e segue (RR-02, regra 2 da arquitetura).
- **"O que o `gc.freeze` e o `gc.disable` fazem?"** O Python limpa a memória sozinho, em momentos imprevisíveis, e isso pausa o programa. Congelando os objetos fixos e desligando a limpeza automática, as pausas viram limpezas curtas e controladas no supervisor (pior caso medido: 0,66 ms).
- **"Por que a receptora é ligada por último?"** Para que, quando o primeiro pacote chegar, todas as outras peças já estejam prontas.
- **"E a prioridade?"** No Linux, `SCHED_FIFO` faz o sistema sempre atender o Módulo 2 primeiro. Foi o que faltou no teste do `trip.py`, em que um trip levou 31 ms porque o Mac tirou o programa da CPU.

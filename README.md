# Módulo 2: proteção de sobrecorrente 50/51 em tempo real

Trabalho de **Sistemas Computacionais de Tempo Real** (UFU, 2026/2), Matheus Leal.
Python 3.12 ou mais novo, **só biblioteca padrão** (o pytest é usado só nos testes).

O Módulo 2 é o **cérebro da proteção** de uma subestação simulada. Ele recebe pela rede as correntes medidas, detecta curtos-circuitos com as funções de proteção **ANSI 50 e 51** e manda abrir o disjuntor em **até 5 ms**.

## O sistema, em uma tabela

O trabalho da turma é um sistema de proteção dividido em 6 módulos, que conversam por pacotes JSON na rede. **Este repositório é só o Módulo 2.**

| Módulo | Tipo | O que faz |
|---|---|---|
| 1. MU (*merging unit*) | hardware | mede as correntes da linha e manda os valores pela rede |
| **2. Proteção** | **software** | **detecta o curto-circuito e manda o trip (este projeto)** |
| 3. Supervisão | software | mostra as medidas e os eventos na tela e abre ou fecha os relés |
| 4. Condições | software | avisa quando uma condição escolhida pelo usuário acontece (ex.: corrente > 15 A na MU 3) |
| 5. Padrões | software | gera pacotes de teste e reconhece padrões de eventos |
| 6. Relé | hardware | abre ou fecha o disjuntor quando recebe o comando |

```mermaid
flowchart LR
    M1["<b>Módulo 1</b><br/>mede a corrente"] -- "medidas<br/>(a cada 10 ms)" --> M2["<b>Módulo 2</b><br/>detecta o curto"]
    M2 -- "TRIP" --> M6["<b>Módulo 6</b><br/>abre o relé"]
    M2 -- "TRIP" --> M34["<b>Módulos 3 e 4</b><br/>mostram e avisam"]
    style M2 fill:#257de0,color:#fff
```

O caminho todo, da falta até o relé abrir (Módulo 1 + 2 + 6), precisa caber em **32 ms**. A parte do Módulo 2 tem **5 ms** (requisito **RT-01**).

## O que o Módulo 2 faz

1. **Recebe** pela rede (UDP, porta 5000) as correntes que cada MU mede: um pacote a cada 10 ms e, durante uma falta, uma rajada a cada 0,83 ms.
2. **Decide** se é um curto-circuito, com duas funções de proteção:
   - **50, instantânea:** corrente acima do `limite50` em **2 pacotes seguidos** → trip. Um pacote isolado pode ser ruído.
   - **51, tempo inverso:** curva IEC 60255-151. Quanto maior a corrente, mais rápido dispara.
3. **Manda o trip** em **broadcast** (porta 5002), para o relé do Módulo 6 abrir e os Módulos 3 e 4 ficarem sabendo. São **3 cópias** com o mesmo identificador, porque o UDP pode perder pacotes.
4. **Avisa a MU** que o evento foi reconhecido (pacote 100/10), para ela diminuir a rajada.
5. **Avisa o fim do evento** quando a corrente fica 100 ms abaixo do pickup.

```mermaid
sequenceDiagram
    participant MU as Módulo 1 (MU)
    participant M2 as Módulo 2
    participant R as Módulo 6 (relé) e Módulos 3, 4

    loop operação normal
        MU->>M2: 99/1 medidas (a cada 10 ms)
    end
    Note over MU: curto-circuito!
    MU->>M2: 99/2 rajada (a cada 0,83 ms)
    Note over M2: função 50 ou 51 decide
    M2->>R: 101/1 TRIP, 3 cópias (em até 5 ms)
    Note over R: relé abre
    M2->>MU: 100/10 evento reconhecido
    MU-->>M2: resposta
    Note over MU: corrente volta ao normal
    M2->>R: 101/2 fim do evento (após 100 ms)
```

## Os 7 requisitos do professor

| # | O que o professor pediu | Onde está | Situação |
|---|---|---|---|
| 1 | Receber os pacotes da rede e identificar curto-circuito com as funções ANSI 50 e 51 | `rede.py`, `receptor.py`, `funcoes.py`, `curvas.py` | ✅ |
| 2 | O usuário define, para cada MU, a curva da 51, o pickup e o dial | `config/ajustes.json`, `config.py` (recarrega sem parar o programa) | ✅ |
| 3 | Cada MU é processada por uma thread única | `protecao.py` (`ThreadMU`), `registro.py` | ✅ |
| 4 | MU nova na rede ganha uma thread; MU desconectada tem a thread encerrada | `receptor.py` (cria), `supervisor.py` (encerra após 1 s sem pacote) | ✅ |
| 5 | No curto, enviar um pacote em broadcast avisando em qual MU ele ocorreu | `trip.py`, `pacotes.py` (101/1 com `idMU`) | ✅ |
| 6 | Esse pacote serve ao Módulo 6 da MU para abrir o relé | 101/1 com `idMU` e 3 cópias de mesmo `idEventoProtecao`; demonstrado com `escuta_eventos.py` | ✅ |
| 7 | Módulo 1 + Módulo 2 + Módulo 6 ≤ 32 ms | RT-01 de 5 ms para o Módulo 2; medido: **mediana de 0,5 ms** | ✅ |

## Como funciona por dentro

```mermaid
flowchart LR
    MU(["MUs<br/>porta 5000"]) --> R["<b>Receptora</b><br/>marca a hora e separa por MU"]
    R -- fila --> T1["<b>Thread da MU 1</b><br/>F50 e F51"]
    R -- fila --> T2["<b>Thread da MU 2</b><br/>F50 e F51"]
    R -- fila --> Tn["<b>Thread da MU n</b><br/>F50 e F51"]
    T1 --> G["<b>GeradorTrip</b>"]
    T2 --> G
    Tn --> G
    G -- "101/1 TRIP ×3<br/>porta 5002" --> RELE(["Relé<br/>Módulo 6"])
    G -- "100/10<br/>porta 5001" --> MUR(["MU que<br/>disparou"])

    subgraph apoio ["Threads de apoio (fora do caminho rápido)"]
        S["<b>Supervisor</b> · a cada 100 ms<br/>encerra MU calada há 1 s,<br/>reenvia o 100/10, coleta o lixo"]
        C["<b>Config</b> · a cada 0,5 s<br/>relê o ajustes.json"]
        L["<b>Log</b><br/>grava logs/eventos.jsonl"]
    end
    C -. ajustes .-> T2
    S -. encerra .-> Tn

    style R fill:#257de0,color:#fff
    style T1 fill:#257de0,color:#fff
    style T2 fill:#257de0,color:#fff
    style Tn fill:#257de0,color:#fff
    style G fill:#257de0,color:#fff
```

Em azul, o **caminho rápido**: é por ele que um pacote passa até virar trip, em menos de 5 ms.

- **Uma thread por MU:** uma MU em falta nunca atrasa as outras.
- **A receptora não calcula nada:** marca a hora de chegada e entrega o pacote na fila da MU certa.
- **As threads só conversam por filas** e por objetos que não mudam. Assim, duas threads nunca mexem no mesmo dado.
- **A thread da MU nunca escreve em disco:** quem grava é a thread de log.
- Cada MU passa pelos estados **E0** (inicialização) → **E1** (monitorando) → **E2** (trip) → **E3** (encerrada).
- **Tempo real:** o programa pede prioridade alta ao sistema e desliga o coletor de lixo automático (o supervisor faz a coleta aos poucos, 1 vez por segundo). Também reduz a troca de threads do Python para 1 ms.

Detalhes das threads e das interfaces em [`docs/arquitetura.md`](docs/arquitetura.md).

### As funções de proteção, com números

Com o ajuste padrão (curva NI, pickup de 6 A, dial de 0,1, `limite50` de 30 A):

| Corrente na fase | O que acontece |
|---|---|
| 4 A (normal) | nada |
| 40 A em 1 pacote só | nada (pode ser ruído) |
| 40 A em 2 pacotes seguidos | **trip da função 50** (cerca de 1 ms depois do 2º pacote) |
| 12 A | **trip da função 51** em **1,0 s** |
| 20 A | **trip da função 51** em **0,57 s** |

A 51 usa a fórmula **t = dial·k / ((I/pickup)^α − 1)** e o "método do balde": a cada pacote, o balde enche com Δt / t(I), e quando chega a 100 % dispara. Assim, a corrente pode variar durante a falta sem perder a conta. O Δt vem do contador de amostras da MU (`smpCnt`), não do relógio do computador.

## Como rodar

```bash
PYTHONPATH=src python3 -m modulo2                                 # rede do laboratório (config/rede.json)
PYTHONPATH=src python3 -m modulo2 --rede config/rede-local.json   # tudo no mesmo computador
```

Opções: `--rede ARQ`, `--ajustes ARQ` (padrão `config/ajustes.json`), `--log ARQ` (padrão `logs/eventos.jsonl`) e `--sem-tela`.
Com `sudo`, o programa pede prioridade alta ao sistema (`SCHED_FIFO` no Linux, `nice -10` no Mac). Ctrl+C desliga tudo em ordem.

### Demonstração sem hardware (3 terminais)

O `simulador_mu.py` faz o papel do Módulo 1, seguindo o formato do relatório dele, e o `escuta_eventos.py` faz o papel do relé (Módulo 6).

```bash
python3 ferramentas/escuta_eventos.py                                 # 1: o relé
PYTHONPATH=src python3 -m modulo2 --rede config/rede-local.json       # 2: o Módulo 2
python3 ferramentas/simulador_mu.py                                   # 3: falta de 40 A → função 50
python3 ferramentas/simulador_mu.py --corrente 12 --duracao 2         #    falta de 12 A → função 51 (cerca de 1 s)
python3 ferramentas/simulador_mu.py --sem-resposta --apos 1           #    MU que não responde ao 100/10
```

## Configuração

**`config/ajustes.json`:** os ajustes de cada MU. O bloco `padrao` vale para as MUs que não estão listadas. O arquivo é **relido sozinho a cada 0,5 s**. Se a versão nova tiver erro, os ajustes antigos continuam valendo e o erro vai para o log.

```json
{
  "padrao": { "curva": "NI", "pickup": 6.0, "dial": 0.1, "limite50": 30.0 },
  "3":      { "curva": "EI", "pickup": 5.0, "dial": 0.2, "limite50": 25.0 }
}
```

- **Curvas:** NI, MI e EI.
- **Regras:** `dial` entre 0,05 e 1,0; `pickup` menor que `limite50`; todos os valores maiores que zero.

**`config/rede.json`:** IPs e portas (5000 medidas, 5001 comandos para a MU, 5002 eventos), destinos extras do trip e tempo para considerar uma MU desconectada (1 s).

## Testes

```bash
python3 -m venv .venv && .venv/bin/pip install pytest
.venv/bin/pytest -q          # 111 passed
```

Os testes cobrem os ensaios **T1–T8 e T11–T15** do relatório:
- as curvas e as funções 50 e 51;
- os pacotes, incluindo os inválidos;
- os estados da MU;
- as 3 cópias do trip e o reconhecimento;
- a recarga dos ajustes;
- o Módulo 2 inteiro rodando com UDP de verdade.

## Resultado medido (RT-01)

![RT-01 por trip](docs/resultado-rt01.png)

Ensaios **T9** (1 MU em falta) e **T10** (10 MUs em falta ao mesmo tempo), no macOS, com o simulador na mesma máquina e prioridade alta:

| | T9 (15 min) | T10 (5 min) |
|---|---|---|
| trips medidos | 2977 | 9910 |
| mediana | 0,55 ms | 0,37 ms |
| 99 % dos trips | 1,30 ms | 2,97 ms |
| acima de 5 ms | 1 (0,03 %) | 38 (0,38 %) |
| pacotes perdidos | 0 | 0 |

Os poucos trips acima de 5 ms são **pausas do macOS**: várias MUs, cada uma com a sua thread, atrasaram no mesmo milissegundo. O macOS não é um sistema de tempo real. Para garantir o pior caso, o próximo passo seria Linux com `SCHED_FIFO`.
Para repetir: `./ferramentas/medir.sh normal` ou `sudo ./ferramentas/medir.sh sudo`. Detalhes em [`docs/resultado-medido.md`](docs/resultado-medido.md).

## Estrutura

```
├── config/                 ajustes.json (por MU), rede.json, rede-local.json, rede-demo.json
├── src/modulo2/
│   ├── main.py             liga tudo, prioridade, Ctrl+C
│   ├── rede.py             sockets UDP
│   ├── pacotes.py          lê 99/1, 99/2 e a resposta ao 100/10; monta 101/1, 101/2 e 100/10
│   ├── receptor.py         thread receptora: valida e entrega à MU certa
│   ├── registro.py         idMU → thread da MU
│   ├── protecao.py         thread de uma MU: estados E0–E3
│   ├── funcoes.py          funções 50 e 51
│   ├── curvas.py           equação da IEC 60255-151
│   ├── trip.py             3 cópias do 101/1, 101/2, 100/10 e reenvios
│   ├── supervisor.py       MUs desconectadas, respostas ao 100/10, coleta de lixo
│   ├── config.py           leitura, validação e recarga dos ajustes
│   ├── log_eventos.py      thread de log (JSONL)
│   ├── modelos.py          tipos de dados (pacote, ajustes, disparo, estados)
│   └── relogio.py          relógios
├── ferramentas/            simulador do Módulo 1, escuta (relé), medição e gráfico do RT-01
├── testes/                 111 testes em pytest
└── docs/                   arquitetura, resultado medido, integração com os outros módulos
```

## Integração com os outros módulos

O formato completo dos pacotes, os endereços e portas, o que cada módulo precisa saber e como testar junto com o Módulo 2 estão em [`docs/integracao.md`](docs/integracao.md). O formato foi conferido com o documento de requisitos do Módulo 1.

## Limitações

- O pior caso do RT-01 não é garantido no macOS, como explicado acima.
- Testado com o simulador do Módulo 1, que segue a especificação dele, e não com as MUs de verdade.
- Com WiFi, a latência da rede (Módulo 1 → 2 e Módulo 2 → 6) ainda precisa ser medida.

## Licença

[MIT](LICENSE): pode usar, copiar e modificar, mantendo o aviso de autoria.

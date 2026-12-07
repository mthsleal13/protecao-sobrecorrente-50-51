# Módulo 2: proteção de sobrecorrente 50/51 em tempo real

Trabalho de SCTR (UFU, 2026/2), Matheus Leal. Implementa o que foi planejado no relatório da Entrega 1 (TR-02, v1.0).
Python 3.12 ou mais novo, **só biblioteca padrão** (o pytest é usado só nos testes).

## O que o Módulo 2 faz

O Módulo 2 é o **cérebro da proteção** do sistema:

1. **Recebe pela rede** (UDP, porta 5000) as correntes que as MUs do **Módulo 1** medem.
2. **Decide** se é um curto-circuito, com duas funções de proteção:
   - **50 (instantânea):** corrente acima do `limite50` em **2 pacotes seguidos** → trip;
   - **51 (tempo inverso):** curva IEC 60255-151. Quanto maior a corrente, mais rápido dispara.
3. **Manda o trip pela rede** (porta 5002, broadcast) para os outros módulos, especialmente o relé (**Módulo 6**), em **3 cópias**, e avisa a MU que o evento foi reconhecido (100/10, porta 5001).
4. **Avisa o fim do evento** (101/2) quando a corrente volta ao normal por 100 ms.

Requisito principal, **RT-01**: no máximo **5 ms** entre receber o pacote e mandar a 1ª cópia do trip.
Medido em cerca de 17 000 trips: **mediana de 0,5 ms** (veja [Resultado medido](#resultado-medido)).

## O que entra e o que sai pela rede

```
 Módulo 1 (MUs)                         Módulo 2                          Outros módulos (3, 6, ...)
 ──────────────                         ────────                          ─────────────────────────
 99/1 medidas a cada 10 ms   ──5000──▶                    ──5002 (broadcast)──▶ 101/1 TRIP (3 cópias)
 99/2 rajada na falta (0,83 ms) ─5000─▶  F50 / F51        ──5002 (broadcast)──▶ 101/2 fim do evento
 99/3 estado da MU           ──5000──▶
                             ◀──5001── 100/10 "evento reconhecido" (para a MU que disparou)
 resposta ao 100/10          ──────▶  (refNumPct, reconhecimento)
```

Todos os pacotes são **JSON em UDP** e têm no máximo 1472 bytes.

| Pacote | Direção | Porta | Campos principais |
|---|---|---|---|
| **99/1** e **99/2** | Módulo 1 → Módulo 2 | 5000 | `uri`, `versaoSchema` (1.x), `idMU` (1–254), `svID`, `numPct`, `smpCnt` (0–9599), `timeStamping`, `teste`, `idEvento` (opcional), `medidas`: lista de `{fase, corrente, correnteMeioCiclo, qualidade, flags}` |
| **99/3** | Módulo 1 → Módulo 2 | 5000 | só indica que a MU está viva |
| **100/10** | Módulo 2 → MU | 5001 | `idMU`, `idOrigem` = "M2", `numPct`, `comando` = 0 (evento reconhecido), `parametro1` = 5 |
| resposta ao 100/10 | MU → Módulo 2 | porta de origem do 100/10 | `refNumPct`, `reconhecimento` |
| **101/1** trip | Módulo 2 → todos | 5002 | `idMU`, `svID`, `idEventoProtecao`, `copia` (1, 2, 3), `funcao` ("50"/"51"), `fase`, `corrente`, `ajuste`, `timeStampingMedida`, `timeStampingRecepcao`, `timeStampingTrip`, `teste` |
| **101/2** fim do evento | Módulo 2 → todos | 5002 | `idMU`, `idEventoProtecao`, `funcao`, `timeStampingFim`, `duracaoMs`, `teste` |

**Regras que os outros módulos precisam saber:**
- As 3 cópias de um trip têm o **mesmo `idEventoProtecao`**: o relé abre na 1ª e ignora as outras.
- Campos desconhecidos são ignorados, então dá para acrescentar campos sem quebrar nada.
- O 100/10 é reenviado até 3 vezes (a cada 100 ms) com o **mesmo `numPct`**, até a MU responder.
- O 100/10 vai para o **IP de origem** do pacote da MU (funciona com DHCP).

## Como rodar

```bash
# Rede de verdade (WiFi): ajuste config/rede.json (broadcast, destinos extras) e rode
PYTHONPATH=src python3 -m modulo2

# Tudo no mesmo computador (127.0.0.1), para testar sem o Módulo 1
PYTHONPATH=src python3 -m modulo2 --rede config/rede-local.json
```

Opções: `--rede ARQ`, `--ajustes ARQ` (padrão `config/ajustes.json`), `--log ARQ` (padrão `logs/eventos.jsonl`) e `--sem-tela`.
Para pedir prioridade alta ao sistema, rode com `sudo` (Linux: `SCHED_FIFO`; Mac: `nice -10`).
Ctrl+C desliga tudo em ordem.

**Códigos de saída:** 0 = ok, 2 = erro no arquivo de configuração, 3 = porta ocupada (outro Módulo 2 rodando).

### Demo sem o hardware (3 terminais)

```bash
python3 ferramentas/escuta_eventos.py                                      # 1: faz o papel do relé
PYTHONPATH=src python3 -m modulo2 --rede config/rede-local.json            # 2: o Módulo 2
python3 ferramentas/simulador_mu.py                                        # 3: falta de 40 A → função 50
python3 ferramentas/simulador_mu.py --corrente 12 --duracao 2              #    falta de 12 A → função 51 (cerca de 1 s)
python3 ferramentas/simulador_mu.py --sem-resposta --apos 1                #    MU que não responde ao 100/10
```

## Configuração

**`config/ajustes.json`**: ajustes por MU (o bloco `padrao` vale para as MUs que não estão listadas). O arquivo é **relido sozinho a cada 0,5 s**. Se o arquivo novo for inválido, os ajustes antigos continuam valendo e o erro vai para o log.

```json
{
  "padrao": { "curva": "NI", "pickup": 6.0, "dial": 0.1, "limite50": 30.0 },
  "3":      { "curva": "EI", "pickup": 5.0, "dial": 0.2, "limite50": 25.0 }
}
```

- **Curvas:** NI, MI e EI.
- **Regras:** `dial` entre 0,05 e 1,0; `pickup` menor que `limite50`; todos os valores maiores que zero.

**`config/rede.json`**: `ipBind`, `broadcast`, as 3 portas, `destinosExtrasTrip` (IPs que recebem o trip também em unicast, por exemplo o Módulo 6), `ipMUPorFormula`, `rcvbufBytes` e `timeoutMUs` (padrão 1 s).

## Como funciona por dentro

```
MUs ──▶ [Receptora] ──fila──▶ [Thread da MU 1: F50 e F51] ──▶ GeradorTrip ──▶ 101/1 ×3, 100/10
                    ──fila──▶ [Thread da MU n: F50 e F51] ──┘
        [Supervisor] a cada 100 ms: MU calada há 1 s, reenvio do 100/10, coleta de lixo
        [Config] a cada 0,5 s: relê ajustes.json      [Log]: grava logs/eventos.jsonl
```

- **Uma thread por MU:** uma MU em falta nunca atrasa as outras.
- As threads só conversam por **filas** e por **objetos imutáveis**.
- **A thread da MU nunca escreve em disco:** quem grava é a thread de log.
- Cada MU passa pelos estados **E0** (inicialização) → **E1** (monitorando) → **E2** (trip) → **E3** (encerrada).
- **Tempo real:** prioridade alta, coletor de lixo automático desligado (a coleta é feita aos poucos pelo supervisor) e troca de threads a cada 1 ms.

Detalhes em [`docs/arquitetura.md`](docs/arquitetura.md).

## Estrutura

```
├── config/
│   ├── ajustes.json        curva, pickup, dial e limite50 por MU
│   ├── rede.json           IPs e portas da rede WiFi
│   └── rede-local.json     tudo em 127.0.0.1, para testar sozinho
├── src/modulo2/
│   ├── main.py             liga tudo, prioridade, Ctrl+C
│   ├── modelos.py          tipos de dados (pacote, ajustes, disparo, estados)
│   ├── rede.py             sockets UDP
│   ├── pacotes.py          lê 99/1, 99/2 e a resposta ao 100/10; monta 101/1, 101/2 e 100/10
│   ├── receptor.py         thread receptora: valida e entrega à MU certa
│   ├── registro.py         idMU → thread da MU
│   ├── protecao.py         thread de uma MU: estados E0–E3
│   ├── funcoes.py          funções 50 e 51
│   ├── curvas.py           equação da IEC 60255-151
│   ├── trip.py             3 cópias do 101/1, 101/2, 100/10 e reenvios
│   ├── supervisor.py       timeout das MUs, respostas ao 100/10, coleta de lixo
│   ├── config.py           leitura, validação e recarga dos ajustes
│   ├── log_eventos.py      thread de log (JSONL)
│   └── relogio.py          relógios
├── ferramentas/
│   ├── simulador_mu.py     faz o papel do Módulo 1 (várias MUs, faltas, respostas)
│   ├── escuta_eventos.py   faz o papel do relé (Módulo 6): abre na 1ª cópia
│   ├── medir.sh            roda os ensaios T9 e T10
│   ├── analisar_rt01.py    resume o RT-01 a partir do log
│   └── grafico_rt01.py     gráfico do resultado medido
├── testes/                 103 testes em pytest
└── docs/
    ├── arquitetura.md      threads, filas e interfaces
    ├── resultado-medido.md tabela e conclusão do RT-01
    ├── resultado-rt01.png  gráfico
    └── medicoes/           tempo de cada trip (CSV)
```

## Testes

```bash
python3 -m venv .venv && .venv/bin/pip install pytest
.venv/bin/pytest -q          # 103 passed
```

Cobrem os ensaios **T1–T8 e T11–T15** do relatório:
- as curvas;
- as funções 50 e 51;
- os pacotes, incluindo os inválidos;
- os estados da MU;
- as 3 cópias do trip e o reconhecimento;
- a recarga dos ajustes;
- o Módulo 2 inteiro rodando com UDP de verdade.

## Resultado medido

Ensaios **T9** (1 MU em falta) e **T10** (10 MUs em falta ao mesmo tempo), no macOS, com o simulador na mesma máquina:

| Prioridade alta (`sudo`) | T9 (15 min) | T10 (5 min) |
|---|---|---|
| trips | 2977 | 9910 |
| mediana | 0,55 ms | 0,37 ms |
| 99 % dos trips | 1,30 ms | 2,97 ms |
| acima de 5 ms | 1 (0,03 %) | 38 (0,38 %) |
| pacotes perdidos | 0 | 0 |

Os trips acima de 5 ms são **pausas do macOS**: várias MUs atrasaram no mesmo milissegundo. O macOS não é um sistema de tempo real; para garantir o pior caso, o próximo passo é Linux com `SCHED_FIFO`.
Para repetir: `./ferramentas/medir.sh normal` ou `sudo ./ferramentas/medir.sh sudo`. Detalhes em [`docs/resultado-medido.md`](docs/resultado-medido.md).

## Limitações e pendências

- O pior caso do RT-01 não é garantido no macOS (veja acima).
- Ainda não foi testado com as MUs de verdade, só com o simulador.
- **Com o Módulo 1, falta confirmar:**
  - se a saturação vem em `qualidade` ou em `flags`;
  - quais campos o 99/1 traz;
  - o significado de `parametro1` no 100/10.
- Com WiFi, a latência da rede (Módulo 1 → 2 e Módulo 2 → 6) ainda precisa ser medida.

## Licença

[MIT](LICENSE): pode usar, copiar e modificar, mantendo o aviso de autoria.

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

## Guia para o grupo

Esta parte é para quem faz os **outros módulos**: o que o Módulo 2 recebe, o que ele envia, em que formato e como testar o seu módulo junto com ele, mesmo sem hardware.

- [Quem conversa com quem](#quem-conversa-com-quem)
- [Endereços e portas](#endereços-e-portas)
- [O que cada módulo precisa saber](#o-que-cada-módulo-precisa-saber)
- [Pacotes que o Módulo 2 envia](#pacotes-que-o-módulo-2-envia)
- [Como ouvir os pacotes do Módulo 2 (código pronto)](#como-ouvir-os-pacotes-do-módulo-2)
- [Como testar o seu módulo com o Módulo 2](#como-testar-o-seu-módulo-com-o-módulo-2)

### Quem conversa com quem

```mermaid
flowchart LR
    M1["<b>Módulo 1</b><br/>MUs (medição)"]
    M2["<b>Módulo 2</b><br/>proteção 50/51"]
    M3["<b>Módulo 3</b><br/>supervisão"]
    M4["<b>Módulo 4</b><br/>condições"]
    M6["<b>Módulo 6</b><br/>relé"]

    M1 -- "99/1, 99/2, 99/3<br/>(porta 5000)" --> M2
    M2 -- "100/10<br/>(porta 5001)" --> M1
    M2 -- "101/1 TRIP e 101/2 FIM<br/>(broadcast, porta 5002)" --> M3
    M2 -- "101/1 e 101/2" --> M4
    M2 -- "101/1 e 101/2" --> M6
```

O que acontece numa falta, passo a passo:

```mermaid
sequenceDiagram
    participant MU as Módulo 1 (MU)
    participant M2 as Módulo 2
    participant R as Módulos 3, 4 e 6

    loop operação normal
        MU->>M2: 99/1 medidas (a cada 10 ms)
        MU->>M2: 99/3 estado da MU (a cada 1 s)
    end
    Note over MU: curto-circuito!
    MU->>M2: 99/2 rajada (a cada 0,83 ms)
    Note over M2: função 50 ou 51 decide
    M2->>R: 101/1 TRIP, 3 cópias (em até 5 ms)
    Note over R: Módulo 6 abre o relé
    M2->>MU: 100/10 evento reconhecido
    MU-->>M2: resposta ao 100/10
    MU->>M2: 99/2 mais lento (a cada 5 ms)
    Note over MU: corrente volta ao normal
    M2->>R: 101/2 FIM do evento (após 100 ms)
```

Todos os pacotes são **JSON compacto em UDP** (UTF-8, um objeto por datagrama, no máximo 1472 bytes).

### Endereços e portas

| O quê | Valor | Observação |
|---|---|---|
| Rede | 192.168.10.0/24 | a mesma do relatório do Módulo 1 |
| IP do Módulo 2 | **192.168.10.21** (fixo) | precisa estar no `ipsPermitidos` das MUs |
| IP das MUs | 192.168.10.(10 + idMU) | o Módulo 2 responde ao IP de origem, então DHCP também funciona |
| PC do Módulo 3 | 192.168.10.31 | também é o servidor SNTP |
| Porta **5000** | medidas (99/1, 99/2, 99/3) | broadcast das MUs; o Módulo 2 escuta |
| Porta **5001** | comandos para a MU (100/10) | o Módulo 2 envia |
| Porta **5002** | eventos de proteção (101/1, 101/2) | o Módulo 2 envia em **broadcast** (192.168.10.255) |

### O que cada módulo precisa saber

**Módulo 1 (MU):**
- O Módulo 2 lê os pacotes **99/1** e **99/2** na porta 5000. Os campos obrigatórios são `uri`, `versaoSchema` ("1.x"), `idMU` (1–254), `numPct`, `smpCnt` (0–9599), `timeStamping` e `medidas` (cada uma com `fase`, `corrente` e `qualidade`). O 99/2 traz também `correnteMeioCiclo`, que é usado na função 50.
- A saturação vem em `flags` (`"SATURACAO"`). Fase com `qualidade: "INVALIDA"` é ignorada, e a fase `N` não entra na 50 nem na 51.
- Depois do trip, a MU recebe um **100/10** (comando 0, `parametro1` = 5 ms) e deve responder ao IP e à porta de origem com `refNumPct` e `reconhecimento`. Sem resposta, o Módulo 2 reenvia até 3 vezes, a cada 100 ms, com o mesmo `numPct`.

**Módulo 3 (supervisão):**
- Ouve a porta 5002 para mostrar **qual MU teve curto** (`idMU`), qual função atuou (`funcao`), a fase, a corrente e quando a falta acabou (101/2, com `duracaoMs`).
- O Módulo 2 **não** comanda o relé diretamente: quem abre é o Módulo 6, ao receber o 101/1. Os comandos de abrir e fechar do operador vão do Módulo 3 para o Módulo 6, sem passar pelo Módulo 2.

**Módulo 4 (condições):**
- Todos os campos do 101/1 e do 101/2 podem entrar numa condição. O campo **`evento`** traz `"TRIP"` ou `"FIM_EVENTO"`.
- Exemplo: `Ia > 15A && IDMU = 3 && PCT_mod2 = trip` vira `corrente > 15 && idMU == 3 && evento == "TRIP"`.
- **Cada trip chega 3 vezes** (as 3 cópias). Para a condição não disparar 3 vezes, ignore as cópias com um `idEventoProtecao` que você já viu.

**Módulo 6 (relé):**
- Ao receber um **101/1** com o `idMU` associado ao seu relé, **abra o relé**. Use a 1ª cópia que chegar e ignore as outras (mesmo `idEventoProtecao`).
- No orçamento de tempo, o Módulo 6 tem **até 10 ms** para abrir. A cadeia Módulo 1 + Módulo 2 + Módulo 6 precisa ficar abaixo de 32 ms.
- O 101/2 avisa que a falta acabou. Ele **não** manda fechar o relé: fechar é decisão do operador (Módulo 3).

### Pacotes que o Módulo 2 envia

Exemplos reais, gerados pelo próprio código.

**101/1: TRIP** (broadcast, porta 5002, 3 cópias com 1 ms entre elas)

```json
{"uri":"101/1","versaoSchema":"1.0","evento":"TRIP","idOrigem":"M2","numPct":118,"idMU":3,"svID":"MU03","idEventoProtecao":42,"copia":1,"funcao":"50","fase":"A","corrente":41.237,"ajuste":30.0,"idEventoMU":7,"timeStampingMedida":"2026-12-08T14:32:05.470Z","timeStampingRecepcao":"2026-12-08T14:32:05.471Z","timeStampingTrip":"2026-12-08T14:32:05.472Z","teste":false}
```

| Campo | Tipo | Significado |
|---|---|---|
| `uri` | texto | `"101/1"` |
| `versaoSchema` | texto | `"1.0"` |
| `evento` | texto | `"TRIP"` |
| `idOrigem` | texto | `"M2"` |
| `numPct` | inteiro | contador de pacotes do Módulo 2 (cada cópia tem o seu) |
| `idMU`, `svID` | inteiro, texto | **MU onde ocorreu o curto**: é por ele que o Módulo 6 sabe qual relé abrir |
| `idEventoProtecao` | inteiro | identificador do trip, **igual nas 3 cópias** |
| `copia` | inteiro | 1, 2 ou 3 |
| `funcao` | texto | `"50"` (instantânea) ou `"51"` (temporizada) |
| `fase` | texto | `"A"`, `"B"` ou `"C"` |
| `corrente` | número | corrente que causou o trip (A) |
| `ajuste` | número | ajuste ultrapassado: `limite50` na 50, `pickup` na 51 (A) |
| `idEventoMU` | inteiro | `idEvento` da MU (só aparece se a MU mandou) |
| `timeStampingMedida` | texto | horário da medida, dado pela MU (ISO 8601 UTC) |
| `timeStampingRecepcao` | texto | quando o Módulo 2 recebeu a medida |
| `timeStampingTrip` | texto | quando o Módulo 2 enviou esta cópia |
| `teste` | booleano | `true` se a medida veio de simulação ou do modo de teste |

**101/2: FIM DO EVENTO** (broadcast, porta 5002, uma vez, quando a corrente fica 100 ms abaixo do pickup)

```json
{"uri":"101/2","versaoSchema":"1.0","evento":"FIM_EVENTO","idOrigem":"M2","numPct":121,"idMU":3,"svID":"MU03","idEventoProtecao":42,"funcao":"50","timeStampingFim":"2026-12-08T14:32:06.852Z","duracaoMs":1380,"teste":false}
```

`idEventoProtecao` é o mesmo do trip que terminou, e `duracaoMs` é o tempo entre o trip e o fim.

**100/10: EVENTO RECONHECIDO** (para a MU que disparou, porta 5001)

```json
{"uri":"100/10","versaoSchema":"1.0","idMU":3,"idOrigem":"M2","numPct":57,"comando":0,"parametro1":5}
```

**Regras gerais:**
- Campos desconhecidos devem ser **ignorados**. Assim dá para acrescentar campos sem quebrar ninguém.
- Os horários estão em ISO 8601 UTC, com milissegundos (`...T14:32:05.470Z`).

### Como ouvir os pacotes do Módulo 2

Código Python pronto para os Módulos 3, 4 e 6. Ele já ignora as cópias repetidas e funciona mesmo com outro programa ouvindo a porta 5002 no mesmo computador:

```python
import json
import socket

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
if hasattr(socket, "SO_REUSEPORT"):          # vários programas na mesma porta (Linux/Mac)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
sock.bind(("0.0.0.0", 5002))

vistos = set()                               # idEventoProtecao já tratados
while True:
    dados, (ip, _) = sock.recvfrom(2048)
    ev = json.loads(dados)
    if ev.get("evento") == "TRIP":
        if ev["idEventoProtecao"] in vistos:
            continue                         # cópia 2 ou 3: ignora
        vistos.add(ev["idEventoProtecao"])
        print(f"TRIP na MU {ev['idMU']}: função {ev['funcao']}, fase {ev['fase']}, {ev['corrente']} A")
    elif ev.get("evento") == "FIM_EVENTO":
        print(f"Fim do evento na MU {ev['idMU']} ({ev['duracaoMs']} ms)")
```

No Windows não existe `SO_REUSEPORT`. Lá, só o `SO_REUSEADDR` já permite que vários programas recebam o broadcast.

### Como testar o seu módulo com o Módulo 2

Não precisa de hardware: o `simulador_mu.py` faz o papel do Módulo 1, seguindo o formato do relatório dele, e o Módulo 2 roda de verdade.

**Tudo no mesmo computador** (o seu módulo, o Módulo 2 e o simulador):

```bash
# 1. O Módulo 2, dividindo as portas com os outros programas
PYTHONPATH=src python3 -m modulo2 --rede config/rede-demo.json

# 2. O seu módulo, ouvindo a porta 5002 (e a 5000, se precisar das medidas)

# 3. As MUs simuladas, em broadcast, para todos receberem
python3 ferramentas/simulador_mu.py --destino 255.255.255.255                          # falta de 40 A → trip 50
python3 ferramentas/simulador_mu.py --destino 255.255.255.255 --corrente 12 --duracao 2 # falta de 12 A → trip 51
```

O `rede-demo.json` manda os eventos para `255.255.255.255` e liga `compartilharPorta`. Assim, os Módulos 3 e 4 podem ouvir a porta 5000 junto com o Módulo 2, e vários programas podem ouvir a 5002. Testado: com o Módulo 2, o relé (`escuta_eventos.py`) e mais dois ouvintes no mesmo computador, todos receberam todos os pacotes.

**Em computadores separados**, na rede do laboratório:

```bash
PYTHONPATH=src python3 -m modulo2                                       # usa config/rede.json (192.168.10.255)
python3 ferramentas/simulador_mu.py --destino 192.168.10.255            # em qualquer PC da rede
```

O `escuta_eventos.py` é um exemplo de Módulo 6 pronto: ele abre o relé na 1ª cópia e mostra as cópias repetidas e o fim do evento.

## Como rodar

```bash
# Rede de verdade (WiFi): ajuste config/rede.json (broadcast, destinos extras) e rode
PYTHONPATH=src python3 -m modulo2

# Tudo no mesmo computador (127.0.0.1), para testar sem o Módulo 1
PYTHONPATH=src python3 -m modulo2 --rede config/rede-local.json

# Mesmo computador, junto com os módulos dos colegas (veja "Como testar o seu módulo")
PYTHONPATH=src python3 -m modulo2 --rede config/rede-demo.json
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

**`config/rede.json`**: `ipBind`, `broadcast`, as 3 portas, `destinosExtrasTrip` (IPs que recebem o trip também em unicast, por exemplo o Módulo 6), `ipMUPorFormula`, `rcvbufBytes`, `timeoutMUs` (padrão 1 s) e `compartilharPorta` (padrão `false`; `true` deixa outros programas do mesmo computador ouvirem a porta 5000).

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
│   ├── rede-local.json     tudo em 127.0.0.1, para testar sozinho
│   └── rede-demo.json      mesmo computador com outros módulos (broadcast, portas compartilhadas)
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
├── testes/                 111 testes em pytest
└── docs/
    ├── arquitetura.md      threads, filas e interfaces
    ├── resultado-medido.md tabela e conclusão do RT-01
    ├── resultado-rt01.png  gráfico
    └── medicoes/           tempo de cada trip (CSV)
```

## Testes

```bash
python3 -m venv .venv && .venv/bin/pip install pytest
.venv/bin/pytest -q          # 111 passed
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

## Compatibilidade com o Módulo 1

Conferido com o documento de requisitos do Módulo 1 (seção 8 e Apêndice A):

| Ponto | O que o Módulo 1 faz | No Módulo 2 |
|---|---|---|
| Saturação do sensor | vem na lista `flags` (`SATURACAO`); `qualidade` é só `BOA`, `QUESTIONAVEL` ou `INVALIDA` | aceita nos dois lugares; saturada conta como acima do `limite50` |
| `qualidade` | `INVALIDA` em falha da MU | fase `INVALIDA` é ignorada; `QUESTIONAVEL` é usada |
| Fase `N` | corrente residual (iA + iB + iC) | fica **fora** da 50 e da 51 (seria a 50N/51N) |
| 99/1 sem `correnteMeioCiclo` | só o 99/2 traz o meio ciclo | a 50 usa a corrente de 1 ciclo no 99/1 |
| `numPct` | sobe em **todo** pacote da MU, inclusive 99/3 e respostas | esses pacotes são descontados: não contam como perdidos |
| `parametro1` do 100/10 | período do 99/2 depois do reconhecimento, em ms | 5 ms |
| Comando repetido | mesma origem e `numPct` → mesma resposta, sem reaplicar | o reenvio usa o mesmo `numPct` |
| Campos desconhecidos | devem ser ignorados | ignorados |

**Atenção na montagem da rede:**
- A MU **só aceita comandos de IPs da lista `ipsPermitidos`** (padrão: 192.168.10.21, .31 e .41). O computador do Módulo 2 precisa ter um desses IPs fixos, por exemplo **192.168.10.21**, ou a lista precisa ser mudada pelo 100/11. Sem isso, a MU responde ao 100/10 com `reconhecimento: false`.
- O Módulo 1 foi especificado em **Ethernet**, com o WiFi desligado (RNF-05). O Módulo 2 funciona igual nas duas redes: o que muda é a latência, que ainda precisa ser medida.

## Limitações e pendências

- O pior caso do RT-01 não é garantido no macOS (veja acima).
- Ainda não foi testado com as MUs de verdade, só com o simulador (que segue o formato do Módulo 1).
- Com WiFi, a latência da rede (Módulo 1 → 2 e Módulo 2 → 6) ainda precisa ser medida.

## Licença

[MIT](LICENSE): pode usar, copiar e modificar, mantendo o aviso de autoria.

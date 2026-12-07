# `simulador_mu.py` e `escuta_eventos.py` (pasta `ferramentas/`)

## Em uma frase

São os **"atores" da demo**. Não fazem parte do Módulo 2:
- **`simulador_mu.py`** faz o papel das **MUs** (Módulo 1): manda medidas e provoca uma falta;
- **`escuta_eventos.py`** faz o papel do **relé** (Módulos 3 e 6): recebe o trip e "abre o relé".

## Analogia

É um **simulador de voo**. Para testar o piloto (o Módulo 2), não precisa de um avião de verdade: o simulador gera as situações (falta forte, falta leve, MU que não responde) e o painel mostra o que o piloto fez.

```
[simulador_mu]  ──99/1, 99/2──▶  [Módulo 2]  ──101/1 ×3, 101/2──▶  [escuta_eventos]
  (MUs)         ◀──100/10─────                                       (relé)
```

---

## `simulador_mu.py`, parte por parte

**1. A classe `MU`: uma MU de mentira**
- em operação normal, manda **99/1 a cada 10 ms**, com cerca de 4 A por fase (abaixo do pickup)
- em falta, manda **99/2 a cada 0,83 ms**, com a corrente da falta na fase A
- o `smpCnt` e o `numPct` avançam como na MU real
- os pacotes saem com `teste: true` (dado simulado, Cenário 8)

**2. `ouvir_comandos()`: responde o 100/10**
- recebe o 100/10 → responde `reconhecimento: true` → a rajada cai para **5 ms**
- com `--sem-resposta`, não responde (para testar o reenvio, ensaio T7)

**3. O laço principal**
- na hora marcada, **começa a falta**; depois de `--duracao`, **termina**
- se o computador atrasar, manda os pacotes atrasados logo em seguida, então a média fica certa

**Opções principais:**

| Opção | Padrão | Para quê |
|---|---|---|
| `--mus 3` | 3 | quantas MUs |
| `--falta-mu 2` | MU 2 | qual MU terá a falta (**0 = todas juntas**, ensaio T10) |
| `--corrente 40` | 40 A | acima de 30 A → **função 50**; 12 A → **função 51** |
| `--apos 3` | 3 s | quando começa a falta |
| `--duracao 0.5` | 0,5 s | quanto dura |
| `--repetir 2` | — | uma falta a cada 2 s (para medir muitos trips: T9) |
| `--sem-resposta` | — | MU não responde o 100/10 (T7) |
| `--destino` | 127.0.0.1 | IP do Módulo 2 (ou o broadcast, na rede WiFi) |

## `escuta_eventos.py`, parte por parte

**1. Recebe na porta 5002** e mostra cada evento:
- **1ª cópia** do trip → `>>> TRIP #1 ... -> ABRIR RELÉ da MU02`
- **cópias 2 e 3** → `cópia 2 do trip #1 (+1,4 ms, repetida: ignorada)`
- **101/2** → `--- FIM DO EVENTO #1 ... duração 590 ms`

**2. `conferir()`**: confere os campos obrigatórios do **Apêndice B**. Se faltar algum, mostra `!!` (ensaio T5).

**3. Resumo no Ctrl+C**: quantos trips chegaram e se alguma cópia se perdeu.

O "tempo no Módulo 2" mostrado aqui vem dos horários dos pacotes, que só têm precisão de 1 ms. O valor preciso é o `rt01Ms` no log do Módulo 2.

## `analisar_rt01.py`: o resumo das medições

Lê o log do Módulo 2 e calcula o **RT-01** de cada trip (o `rt01Ms`, do pacote chegar até a 1ª cópia do trip sair):
- `python3 ferramentas/analisar_rt01.py logs/medicoes/t9.jsonl` → mediana, 90 %, 99 %, **pior caso**, quantos passaram de **5 ms** e um histograma em texto
- `--csv arquivo.csv` → grava o tempo de cada trip, para fazer um gráfico

## `medir.sh` e `grafico_rt01.py`: o resultado medido

- `./ferramentas/medir.sh normal` (ou `sudo ./ferramentas/medir.sh sudo`, num Terminal) → roda o **T9** e o **T10** sozinho (cerca de 6 min) e grava tudo em `logs/medicoes/`
- `python3 ferramentas/grafico_rt01.py saida.svg "nome=log.jsonl" ...` → o gráfico da apresentação (um ponto por trip)

O resultado está em `docs/resultado-medido.md`.

---

## Roteiro da demo (3 terminais)

```bash
# Terminal 1: o relé
python3 ferramentas/escuta_eventos.py

# Terminal 2: o Módulo 2
PYTHONPATH=src python3 -m modulo2 --rede config/rede-local.json

# Terminal 3: as MUs (uma falta de cada vez)
python3 ferramentas/simulador_mu.py                               # falta forte: função 50
python3 ferramentas/simulador_mu.py --corrente 12 --duracao 2     # falta leve: função 51
python3 ferramentas/simulador_mu.py --sem-resposta --apos 1       # MU não responde ao 100/10
```

**O que mostrar em cada terminal:**
- **Terminal 3:** "FALTA nº 1, 40 A" e "recebeu 100/10".
- **Terminal 2:** `mu_nova` (uma thread por MU), `trip ... rt01Ms=0.2`, `reconhecimento`, `fim_evento`.
- **Terminal 1:** "ABRIR RELÉ" na 1ª cópia, as cópias 2 e 3 ignoradas e o fim do evento.

## Testado: a demo completa

| Cenário | O que o relé viu | O que o Módulo 2 registrou |
|---|---|---|
| falta forte de 40 A | trip **50**, 3 cópias (+1,3 e +2,6 ms) | `rt01Ms` de 0,2 a 2,0 ms |
| falta leve de 12 A por 2 s | trip **51** cerca de 1 s depois do início | `rt01Ms = 0,37` |
| MU não responde | trip normal | 100/10 enviado 4 vezes (1 + 3 reenvios) → `sem_reconhecimento` |
| fim de cada falta | `FIM DO EVENTO` | `fim_evento` |
| total | 3 trips, **nenhuma cópia perdida** | 4071 pacotes recebidos, 0 inválidos |

O maior `rt01Ms` (2,0 ms) foi o **primeiro trip** do programa, quando o Python ainda está "aquecendo". Os seguintes ficaram em 0,2 a 0,4 ms.

## Se o professor perguntar

- **"Como testou sem o hardware?"** Com o simulador, que segue o mesmo formato dos pacotes do Módulo 1 (99/1, 99/2 e a resposta ao 100/10).
- **"Como sabe que o relé recebeu?"** A escuta faz o papel do Módulo 6: abre na 1ª cópia e ignora as repetidas pelo `idEventoProtecao`.
- **"Funciona na rede de verdade?"** É só trocar `--destino` pelo IP do Módulo 2 (ou o broadcast) e rodar o Módulo 2 com `config/rede.json`.

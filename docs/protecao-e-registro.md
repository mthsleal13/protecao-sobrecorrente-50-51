# `protecao.py` e `registro.py`

## Em uma frase

- **`protecao.py`**: a **thread de uma MU**. Pega os pacotes da fila dela, chama as funções 50 e 51 e, se precisar, manda o trip.
- **`registro.py`**: a **lista das MUs ativas**. Cria a thread de uma MU nova e remove a de uma MU que sumiu.

## Analogia

Pense num **hospital**:
- cada **MU** é um **paciente**, e cada thread de MU é a **enfermeira exclusiva** dele. Ela só olha os exames desse paciente (a fila dele) e chama o médico (o trip) se algo estiver grave;
- o **registro** é a **recepção**: paciente novo chega, ela designa uma enfermeira; paciente vai embora, ela libera a enfermeira.

Uma enfermeira ocupada não atrasa as outras. É por isso que existe **uma thread por MU**.

## Os estados de uma MU (Figura 4)

```
E0 Inicialização ──▶ E1 Monitorando ──(50 ou 51 dispara)──▶ E2 Trip
                          ▲                                    │
                          └──(100 ms abaixo do pickup: 101/2)──┘
           qualquer um ──(1 s sem pacote)──▶ E3 Encerrada
```

---

## `protecao.py`, parte por parte

**1. `entregar(pacote)`: a receptora põe um pacote na fila**
- fila com espaço → `True`
- fila cheia (1000 pacotes) → `False` (a receptora conta como perdido; ninguém espera)

**2. `run()`: o laço da thread**
```
E0 → E1
repete até mandarem parar:
    pega o próximo pacote da fila (espera no máximo 0,2 s)
    processar(pacote)
→ E3
```

**3. `processar(pacote)`: o que acontece com cada pacote (Figura 7)**
1. **perdas:** o `numPct` pulou de 10 para 14? → 3 pacotes perdidos
2. **Δt:** quanto tempo passou (`delta_t`)
3. **pior fase:** `escolher_fase` (todas inválidas → ignora o pacote)
4. **já está em E2 (trip)?** → não dispara de novo; só confere o fim do evento
5. **senão:** chama a **50 e a 51 com o mesmo pacote**. Alguma disparou? → trip

**4. `_disparar(...)`: manda o trip**
- **primeiro** muda para E2, **depois** chama o `trip.py`. Assim, enquanto as 3 cópias saem, é impossível disparar de novo.
- se a 50 e a 51 dispararem juntas, vale a **50** (o defeito mais grave).

**5. `_verificar_fim_evento(...)`: em E2, o defeito acabou?**
- corrente abaixo do pickup por **100 ms** → manda o 101/2, zera as funções, volta para **E1**
- a corrente subiu de novo no meio → a contagem dos 100 ms recomeça

**6. `encerrar()`: o supervisor manda parar** → a thread vai para **E3** e termina.

## `registro.py`, parte por parte

Um dicionário `idMU → thread`, protegido por uma **trava** (`Lock`). Duas threads mexem nele (a receptora cria e o supervisor remove), e a trava garante que **uma de cada vez**.

| Função | Quem chama | O que faz |
|---|---|---|
| `obter_ou_criar(3)` | receptora | MU 3 já existe → devolve a thread dela · não existe → **cria, liga e devolve** |
| `remover(3, so_se=thread)` | supervisor | tira a MU 3 da lista e manda a thread parar (só se ainda for a mesma thread que o supervisor viu) |
| `listar()` | supervisor | cópia da lista, para conferir quem está há 1 s sem pacote |
| `encerrar_todas()` | main (Ctrl+C) | para todas as threads |

Quem sabe **montar** uma thread nova (com config, trip e log) é o `main.py`. Ele entrega ao registro uma "receita" (a **fábrica**) e o registro só a usa.

## Testado (com config, trip e log falsos)

| Ensaio | Esperado | Resultado |
|---|---|---|
| T2: 12 A, NI | trip 51 em 1,0 s | trip 51 em 1,01 s |
| T3: 40 A, limite50 30 A | trip 50 no 2º pacote | 2º pacote |
| T4: picos isolados | nenhum trip | nenhum |
| T6: corrente alta depois do trip | um único trip | um |
| T11: fase saturada | trip 50 | trip 50 |
| T15: corrente cai depois do trip | 101/2 depois de 100 ms, volta a E1 | 100 ms, E1 |
| RF-13: 3 pacotes pulados | 3 perdidos | 3 |
| Cenário 7: limite50 muda para 50 A | 40 A não dispara mais | não dispara |
| Registro: 2 MUs | uma thread por MU | MU01 e MU02 |
| Remover MU | thread termina (E3) | terminou na hora |
| Fila cheia | recusa sem travar | recusou o 1001º |

## Se o professor perguntar

- **"Por que uma thread por MU?"** Cada MU tem seu próprio estado (contador da 50, balde da 51). Uma MU em falta não atrasa a outra. Foi exigência do enunciado.
- **"Como as threads conversam?"** Por **fila**: a receptora põe e a MU tira. Duas threads nunca mexem no mesmo dado ao mesmo tempo.
- **"Por que E2 antes de enviar o trip?"** As 3 cópias saem desta thread, com 1 ms entre elas. Já estando em E2, ela não dispara de novo nesse meio tempo (RF-09).
- **"Por que o registro tem trava e a thread da MU não?"** O registro é usado por duas threads. Os dados da MU (contador, balde) só são mexidos pela própria thread dela.
- **"E se a fila de uma MU encher?"** O pacote é contado como perdido, e o tamanho máximo da fila vai para o log (ensaio T10).

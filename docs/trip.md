# `trip.py`

## Em uma frase

Quando uma MU decide disparar, o `trip.py` **manda o aviso de desligar** (101/1) para o relé, em 3 cópias, e avisa a MU que o defeito foi visto (100/10).

## Analogia

Pense num **alarme de incêndio**:
- o **trip (101/1)** é **gritar "FOGO!" 3 vezes** para o prédio inteiro (broadcast). Se alguém não ouviu a primeira, ouve a segunda. O bombeiro (Módulo 6) age no primeiro grito e ignora os repetidos, porque todos têm o mesmo número de ocorrência;
- o **100/10** é **ligar para quem deu o alarme** (a MU) e dizer "recebido". Se ela não atender, liga de novo, até 3 vezes. Esse telefonema não atrasa o grito, porque vem **depois**.

```
thread da MU (já em E2)
   └─▶ disparar()
         ├─▶ 101/1 cópia 1 ─▶ 5002 (Módulo 6 abre o relé)   ← aqui para o cronômetro do RT-01
         │     espera 1 ms
         ├─▶ 101/1 cópia 2
         │     espera 1 ms
         ├─▶ 101/1 cópia 3
         └─▶ 100/10 ─▶ 5001 da MU ("vi seu defeito")
```

---

## O código, parte por parte

**1. `disparar(disparo)`: o trip (chamado pela thread da MU)**
- cria um **número de ocorrência** novo (`idEventoProtecao`): 1, 2, 3...
- manda as **3 cópias**, com **1 ms** entre elas, todas com o mesmo número
- mede o **RT-01**: da chegada do pacote até a 1ª cópia sair (limite: 5 ms)
- manda o **100/10** para a MU e anota como **pendente**
- devolve o número da ocorrência → ex.: `1`

**2. `fim_evento(...)`: o defeito acabou** → manda o **101/2** (uma vez só)

**3. `reenviar_pendentes()`: o supervisor chama a cada 100 ms**
- 100/10 sem resposta há 100 ms → **reenvia igual** (mesmo `numPct`)
- já reenviou 3 vezes → desiste e anota no log `sem_reconhecimento`

**4. `confirmar(ref, ok)`: a MU respondeu** → tira da lista de pendentes

**Os contadores têm trava (`Lock`).** Há um só `GeradorTrip` para todas as MUs. Se duas MUs dispararem juntas, a trava garante que cada uma ganhe um número diferente.

## Trecho para a apresentação

```python
for copia in range(1, COPIAS + 1):                     # 3 cópias (RF-08)
    dados = montar_trip(disparo, id_evento, copia, ...)  # mesmo id_evento nas 3
    self._canal.enviar_evento(dados)                    # broadcast na 5002
    if copia == 1:
        rt01_ms = relogio.ms_desde(disparo.pacote.t_recepcao_ns)   # RT-01
    if copia < COPIAS:
        time.sleep(INTERVALO_COPIAS_S)                  # 1 ms entre cópias
```

## Testado (UDP de verdade, em 127.0.0.1)

| Teste | Resultado |
|---|---|
| T5: 3 cópias com o mesmo `idEventoProtecao` | chegaram, cópias 1, 2, 3, mesmo id |
| intervalo entre as cópias | cerca de 1,3 ms (o `sleep` de 1 ms nunca é exato) |
| T7: MU não responde ao 100/10 | 3 reenvios, todos com o mesmo `numPct`, depois desiste |
| MU responde | lida e retirada dos pendentes |
| 101/2 | saiu igual ao Código 4 |
| 10 MUs disparando ao mesmo tempo | 10 números de ocorrência diferentes |

## Medido: RT-01 neste Mac

Em 900 trips (Mac comum, sem prioridade ajustada):

| | Tempo |
|---|---|
| mediana | **0,23 ms** |
| 99 % dos trips | abaixo de **1,6 ms** |
| pior caso | **31,9 ms** (1 trip em 900) |

**O que isso quer dizer:** o código é rápido: normalmente leva 0,2 ms, e o limite é 5 ms. Mas, de vez em quando, o **sistema operacional tira o programa da CPU** por alguns milissegundos para atender outra coisa. Isso não é erro do código; é o risco de tempo real que o relatório prevê. As defesas planejadas (seção 3.5.3) ficam no `main.py`:
- **prioridade alta** para o processo (no Linux, `SCHED_FIFO`);
- **coleta de lixo controlada** (`gc.freeze` / `gc.disable`);
- rodar a demo e os ensaios T9 e T10 **com essas medidas ligadas**, e de preferência em **Linux**.

Esse é um bom assunto para a parte de "tempo real" da apresentação: **a média não importa, o que importa é o pior caso.**

## Se o professor perguntar

- **"Por que 3 cópias?"** O UDP não confirma a entrega. Com 3 cópias, a chance de todas se perderem é muito menor (RF-08).
- **"Como o relé não abre 3 vezes?"** As 3 cópias têm o mesmo `idEventoProtecao`, e o Módulo 6 ignora as repetidas.
- **"Por que o 100/10 vai depois do trip?"** O trip é o que tem prazo. O 100/10 só serve para a MU diminuir a rajada.
- **"Como mediu os 5 ms?"** Com o relógio monotônico (`perf_counter_ns`): marca na chegada do pacote (receptora) e mede de novo quando a 1ª cópia sai.
- **"Quem manda as cópias 2 e 3?"** A própria thread da MU, que já está em E2. O `sleep` de 1 ms libera o GIL para as outras threads trabalharem (seção 3.5.3).

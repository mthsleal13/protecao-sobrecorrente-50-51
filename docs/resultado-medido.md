# Resultado medido: RT-01 (ensaios T9 e T10)

## Em uma frase

Em cerca de **17 000 trips** medidos, o Módulo 2 levou normalmente **cerca de 0,5 ms** para decidir e mandar o trip, **10 vezes menos** que o limite de 5 ms. Mas, no Mac, alguns trips raros (menos de 1 %) passaram do limite, porque o **sistema operacional pausa o programa** de vez em quando.

## Analogia

Pense num **motorista de ambulância**. Na maioria das viagens ele chega em 5 minutos, mas o que importa é a viagem em que pegou **o pior trânsito**. Em tempo real é igual: a média não salva ninguém; o que conta é o **pior caso**.

## O gráfico (para o slide)

![RT-01 por trip](resultado-rt01.png)

Arquivos: `docs/resultado-rt01.png` (para os slides) e `docs/resultado-rt01.svg` (vetor).
**Como ler:** cada ponto é um trip. O traço preto é a mediana. O anel marca o pior caso. A linha vermelha é o limite de 5 ms.

## A tabela

| | T9 · normal | T9 · alta | T10 · normal | T10 · alta |
|---|---|---|---|---|
| MUs em falta | 1 | 1 | 10 juntas | 10 juntas |
| duração | 5 min | **15 min** | 30 s | **5 min** |
| trips medidos | 995 | 2977 | 1000 | 9910 |
| mediana | 0,52 ms | 0,55 ms | 0,40 ms | 0,37 ms |
| 99 % dos trips | 1,70 ms | **1,30 ms** | 4,38 ms | **2,97 ms** |
| **pior caso** | 6,76 ms | **6,00 ms** | 6,53 ms | 23,9 ms |
| acima de 5 ms | 2 (0,2 %) | **1 (0,03 %)** | 7 (0,7 %) | 38 (0,38 %) |
| pacotes perdidos | 0 | 0 | 0 | 0 |
| maior fila de uma MU | 14 | 49 | 17 | 40 |

"Alta" = prioridade alta, rodando com `sudo` (`nice -10`). As medições com prioridade alta são as **longas** (cerca de 21 min no total).
Uma primeira rodada curta com `sudo` deu: T9 com 0 de 995 acima de 5 ms (pior 4,41 ms) e T10 com 5 de 1000 (pior 23,5 ms).

## O que os números dizem

1. **O código é rápido:** a mediana fica em cerca de 0,5 ms, e 99 % dos trips ficam abaixo de 3 ms.
2. **A prioridade alta ajuda:** com 1 MU em falta, só **1 trip em 2977** passou de 5 ms (6,0 ms). Sem prioridade alta, foram 2 em 995 (cerca de 6 vezes mais, em proporção).
3. **Os trips lentos são pausas do sistema, não do código:** no T10, os 38 trips lentos aconteceram em só **17 momentos** em 5 minutos. Em vários deles, **várias MUs atrasaram no mesmo milissegundo** (até 6 de uma vez), sinal de que o **processo inteiro** parou. Isso é o macOS tirando o programa da CPU: o código desse trecho não espera nada.
4. **Em 974 das 991 faltas do T10, todas as 10 MUs cumpriram os 5 ms.** Ou seja, 98 % das rodadas foram perfeitas.
5. **Nenhum pacote se perdeu** e as filas ficaram pequenas (no máximo 49 pacotes, de 1000 possíveis).
6. **Toda falta virou trip, reconhecimento e fim de evento:** 2977/2977/2977 no T9 longo e 9910/9910/9910 no T10 longo.

## Conclusão honesta (para o slide de limitações)

- O **projeto** (uma thread por MU, filas, log separado, gc controlado) cumpre o RT-01 com folga **na maioria absoluta dos casos**.
- O **pior caso** não é garantido no **macOS**, que não é um sistema de tempo real: o sistema pode pausar o programa por dezenas de milissegundos quando quiser. O `nice` só pede prioridade, não a garante.
- O próximo passo seria **Linux com `SCHED_FIFO`** (prioridade de tempo real, já preparada no `main.py`) e as MUs em outro computador.
- Esta medição é **conservadora**: o simulador rodou no mesmo Mac, disputando a CPU com o Módulo 2.

## Como repetir

```bash
./ferramentas/medir.sh normal            # prioridade normal (cerca de 6 min)
sudo ./ferramentas/medir.sh sudo         # prioridade alta: rodar num Terminal (pede a senha)
sudo ./ferramentas/medir.sh sudo-longo longo   # medição longa (cerca de 21 min)
```

Os tempos de cada trip estão em `docs/medicoes/*.csv`.

## Se o professor perguntar

- **"Cumpre os 5 ms?"** "Na mediana, com folga de 10 vezes. Com 1 MU e prioridade alta, 2976 de 2977 trips cumpriram. Com 10 MUs em falta ao mesmo tempo, 0,4 % passaram, por pausas do macOS. Num sistema de tempo real, como Linux com `SCHED_FIFO`, isso seria resolvido."
- **"Como mediu?"** Com o relógio monotônico (`perf_counter_ns`), da chegada do pacote até a 1ª cópia do trip sair, em cerca de 17 000 trips no total.
- **"Por que o pior caso e não a média?"** Porque, num curto-circuito, um trip atrasado é tão ruim quanto um que não saiu. Em tempo real, quem manda é o pior caso.
- **"Como sabe que os atrasos foram do sistema?"** Várias MUs diferentes atrasaram exatamente no mesmo milissegundo, e cada MU tem a sua própria thread. Se fosse o código de uma MU, só ela atrasaria.

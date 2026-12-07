# `curvas.py`

## Em uma frase

Calcula **quanto tempo a função 51 espera** antes de mandar desligar, conforme a corrente.

## Analogia

Pense num **forno**. Um pouco quente demais, você aguenta bastante tempo. Muito quente, você tira a mão na hora.
A função 51 é igual: **corrente um pouco alta → espera muito; corrente muito alta → espera pouco**. Isso se chama *tempo inverso*.

## A conta (norma IEC 60255-151)

```
t = dial × k / ((I / pickup)^α − 1)
```

- **I**: corrente medida agora.
- **pickup**: a partir de quanto a corrente é "alta demais" (padrão: 6 A).
- **dial**: deixa a curva mais lenta ou mais rápida (padrão: 0,1).
- **k e α**: dão o formato da curva (NI, MI ou EI, valores fixos da norma).

Exemplo: 12 A, pickup 6 A, curva NI, dial 0,1 → **t ≈ 1,0 s**.

## O código, parte por parte

A ideia: **prepara a curva uma vez** e depois **só pergunta o tempo** a cada pacote.

**1. `CURVAS`: a tabela da norma**
- `CURVAS["NI"]` → `(0.14, 0.02)`, que são o `k` e o `α`

**2. `criar_curva(curva, pickup, dial)`: prepara a curva de uma MU**
- `criar_curva("NI", 6, 0.1)` → curva pronta
- `criar_curva("XX", 6, 0.1)` → **erro** (curva não existe)
- `criar_curva("NI", 0, 0.1)` → **erro** (pickup zero)

**3. `curva.tempo(corrente)`: faz a conta**
- `tempo(12)` → `1.0` s
- `tempo(60)` → `0.3` s (corrente maior, tempo menor)
- `tempo(5)` → **infinito** (abaixo do pickup: não dispara)

**4. `tempo_atuacao(...)`: tudo numa linha, para testes**
- `tempo_atuacao(12, "NI", 6, 0.1)` → `1.0` s

## Trecho para a apresentação

```python
def tempo(self, corrente):
    if corrente <= self.pickup:
        return TEMPO_INFINITO          # abaixo do pickup: não dispara
    return self.fator / ((corrente / self.pickup) ** self.alfa - 1.0)
```

## Conferido com o relatório

| Caso (pickup 6 A, dial 0,1) | Relatório | Código |
|---|---|---|
| 12 A, NI | ≈ 1,0 s | 1,003 s |
| 12 A, EI | ≈ 2,7 s | 2,667 s |
| 60 A, NI | ≈ 0,30 s | 0,297 s |
| 60 A, EI | ≈ 0,08 s | 0,081 s |

## Se o professor perguntar

- **"Por que devolver infinito abaixo do pickup?"** Porque a conta daria divisão por zero ou um tempo negativo. "Infinito" quer dizer "nunca dispara", e no balde da 51 `Δt / infinito = 0`.
- **"Por que calcular antes?"** A MU manda até 1200 pacotes por segundo. Tudo o que dá para calcular uma vez só, sai da conta de cada pacote.
- **"Por que esse arquivo não tem rede nem thread?"** Para dar para testar só a matemática, sem rede (regra 3 da arquitetura).

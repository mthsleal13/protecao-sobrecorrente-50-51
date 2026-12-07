# `funcoes.py`

## Em uma frase

É o **cérebro da proteção**: olha cada pacote e decide se as funções 50 ou 51 devem disparar.

## Analogia

Pense num **segurança de festa** com duas regras:
- **Regra 50 (briga):** se vir uma briga, expulsa na hora. Mas, para não errar, olha **duas vezes** antes.
- **Regra 51 (barulho):** se o som estiver alto, vai **juntando paciência**. Som muito alto esgota a paciência rápido; som um pouco alto, devagar. Quando a paciência acaba, ele expulsa. Se o som abaixa, a paciência volta toda.

## O código, parte por parte

A cada pacote acontecem 4 passos:

```
pacote → 1. delta_t ───────→ quanto tempo passou?
       → 2. escolher_fase ─→ qual fase está pior?
                ├→ 3. Funcao50 → curto forte?   → dispara?
                └→ 4. Funcao51 → sobrecarga?    → dispara?
```

**1. `delta_t(smp, smp_anterior)`: quanto tempo passou desde o pacote anterior**
- `delta_t(96, 0)` → `0.01` s (10 ms)
- Usa o contador de amostras da MU (9600 por segundo), que é mais preciso que o relógio.

**2. `escolher_fase(medidas)`: qual fase está pior**
- A = 12 A, B = 5 A, C = 5 A → escolhe **A**
- fase marcada INVALIDA → ignorada
- fase SATURADA → ganha sempre na função 50
- todas inválidas → `None` (o pacote é ignorado)

**3. `Funcao50.avaliar(...)`: curto forte?** Dispara no **2º pacote seguido** acima do limite.
- 40 A, 40 A → não, **SIM**
- 40 A, 10 A, 40 A → não, não, não (pico isolado = ruído)

**4. `Funcao51.avaliar(...)`: sobrecarga?** Enche um **balde** a cada pacote; dispara quando chega a 100 %.
- 12 A → a curva diz 1 s → cada pacote de 10 ms enche 1 % → dispara em 1 s
- a corrente cai abaixo do pickup → o balde **esvazia**

## Trecho para a apresentação

```python
def avaliar(self, i50, saturada, limite50):     # Funcao50
    if saturada or i50 > limite50:
        self.cont50 += 1                        # mais um pacote acima
    else:
        self.cont50 = 0                         # voltou ao normal: recomeça
    return self.cont50 >= 2                     # 2 seguidos = curto confirmado
```

## Conferido com o relatório

| Ensaio | Esperado | Resultado |
|---|---|---|
| T2: 12 A, NI | trip em 1,0 s ± 5 % | 1,01 s |
| T3: 40 A, limite 30 A | trip no 2º pacote | trip no 2º pacote |
| T4: picos isolados | nenhum trip | nenhum trip |
| Figura 8 (12 A, depois 9 A) | ≈ 1,56 s | 1,57 s |

## Se o professor perguntar

- **"Por que 2 pacotes na 50?"** Para não dar falso trip por ruído (risco R4). Custa só 0,83 ms.
- **"Por que um balde na 51?"** Porque a corrente varia. O balde soma frações do tempo da curva, como os relés digitais reais.
- **"E se a medida vier inválida?"** É ignorada, e o contador e o balde não mudam (Cenário 8).
- **"Por que saturada conta como acima?"** O sensor satura em 100 A, que já passa do limite50.

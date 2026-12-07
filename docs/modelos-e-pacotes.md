# `modelos.py` e `pacotes.py`

## Em uma frase

- **`modelos.py`**: define as **"fichas"** com os dados que circulam no programa.
- **`pacotes.py`**: é o **tradutor** entre os bytes da rede (JSON) e essas fichas.

## Analogia

Pense numa **agência dos Correios**:
- os **`modelos`** são os **formulários padronizados**: todo mundo preenche os mesmos campos, então ninguém se perde;
- o **`pacotes`** é o **atendente do balcão**: recebe a carta, confere se está tudo certo, passa para o formulário e devolve o que estiver errado. Na saída, faz o caminho inverso: pega o formulário e monta a carta.

```
rede ──bytes──▶ pacotes (confere e traduz) ──▶ fichas (modelos) ──▶ proteção
proteção ──▶ ficha Disparo ──▶ pacotes (monta JSON) ──bytes──▶ rede
```

## `modelos.py`, parte por parte

São só **fichas para guardar dados**. Nenhuma ficha pode ser alterada depois de criada (`frozen=True`), assim várias threads leem a mesma ficha sem risco.

| Ficha | Guarda | Exemplo |
|---|---|---|
| `MedidaFase` | uma fase do pacote | fase A, 12,4 A, qualidade BOA |
| `PacoteMedida` | um pacote inteiro da MU | MU 3, fases A/B/C, chegou às 14:32:05.471 |
| `Ajustes` | os ajustes de uma MU | NI, pickup 6 A, dial 0,1, limite50 30 A |
| `Disparo` | a decisão de trip | função 50, fase A, 41,2 A |
| `EstadoMU` | o estado da thread | E1 monitorando, E2 trip |
| `ConfigRede` | IPs e portas | recebe na 5000, trip na 5002 |

A `MedidaFase` responde 3 perguntas sobre si mesma: `valida`, `saturada` e `i50` (qual corrente a função 50 usa).

## `pacotes.py`, parte por parte

**Entrada (chegou da rede):**

**1. `ler_uri(bytes)`: confere o básico e diz que tipo de pacote é**
- pacote certo → `("99/2", {...})`
- lixo, mais de 1472 bytes ou versão 2.0 → **erro** `PacoteInvalido`

**2. `ler_pacote_medida(...)`: confere campo por campo e preenche a ficha `PacoteMedida`**
- `idMU` 300, fase "D" ou corrente negativa → **erro**
- campo desconhecido → ignorado (não é erro)

**3. `ler_resposta_mu(bytes)`: lê a resposta da MU ao 100/10**
- `{"refNumPct": 57, "reconhecimento": true}` → `(57, True)`

**Saída (vai para a rede):**

**4. `montar_trip(...)`** → bytes do **101/1** (trip)
**5. `montar_fim_evento(...)`** → bytes do **101/2** (fim do defeito)
**6. `montar_reconhecimento(...)`** → bytes do **100/10** ("vi seu defeito", para a MU)

Ele só **monta** os bytes; quem envia é o `trip.py`.

## Conferido com o relatório

- Os pacotes 101/1, 101/2 e 100/10 saíram **idênticos** aos Códigos 3, 4 e 5.
- O pacote do Código 2 foi lido certo, mesmo com um campo extra.
- 15 tipos de pacote com defeito: **todos rejeitados**.

## Se o professor perguntar

- **"Por que objetos imutáveis?"** Para as threads compartilharem dados sem trava (regra 1 da arquitetura).
- **"E se chegar lixo na rede?"** É descartado e contado. A thread não cai (RR-01).
- **"E se o Módulo 1 mudar o pacote?"** Campos novos são ignorados, e qualquer versão 1.x é aceita (RI-03).
- **"Por que 1472 bytes?"** É o máximo que cabe num quadro Ethernet sem fragmentar: 1500 − 20 (IP) − 8 (UDP).

## A confirmar com o Módulo 1

- A SATURACAO vem no campo `qualidade` ou numa lista `flags`? O código aceita os dois.
- O `parametro1 = 5` do 100/10 é a nova cadência em ms?

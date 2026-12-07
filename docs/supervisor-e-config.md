# `supervisor.py` e `config.py`

## Em uma frase

- **`supervisor.py`**: uma thread que **faz a ronda a cada 100 ms**: encerra MUs que sumiram, cuida das respostas ao 100/10 e faz uma limpeza rápida da memória.
- **`config.py`**: **lê os arquivos de configuração**, confere se os ajustes fazem sentido e **troca os ajustes com o programa rodando**.

## Analogia

- O **supervisor** é o **vigia noturno** que passa de hora em hora (aqui, a cada 100 ms):
  - "esse apartamento está sem movimento há mais de 1 s?" → desliga as luzes (encerra a MU);
  - "ligaram de volta para o alarme?" → anota; "não ligaram?" → liga de novo;
  - de vez em quando, tira o lixo (coleta de lixo do Python).
- O **config** é o **síndico que lê o regulamento**. Se alguém cola um regulamento novo no mural, ele lê. Se o regulamento novo tiver um erro, ele **ignora o novo inteiro e continua com o antigo**, e anota a reclamação no livro (o log).

---

## `config.py`, parte por parte

**1. `ler_config_rede("config/rede.json")`** → ficha `ConfigRede` (IPs e portas)
- porta 70000 ou IP faltando → **erro**, e o programa nem começa

**2. `validar_ajustes(conteúdo)`: confere o `ajustes.json` inteiro (RI-05)**
- tudo certo → `(ajustes padrão, {3: ajustes da MU 3})`
- qualquer erro em **qualquer bloco** → **rejeita o arquivo todo**:

| Erro no arquivo | Mensagem |
|---|---|
| pickup 40, limite50 30 | pickup deve ser menor que limite50 |
| dial 0 ou 1,5 | dial deve ficar entre 0,05 e 1,0 |
| curva "XX" | curva deve ser uma de EI, MI, NI |
| "dail" no lugar de "dial" | falta dial; campo desconhecido dail |
| sem bloco "padrao" | falta o bloco "padrao" |
| chave "300" | idMU deve ser de 1 a 254 |

**3. `ConfigAjustes`: a thread de configuração**
- `ajustes_para(3)` → ajustes da MU 3 · `ajustes_para(7)` → MU 7 não está no arquivo → ajustes **padrão**
- a cada **500 ms**, olha se o arquivo foi salvo de novo (data e tamanho)
  - arquivo novo **válido** → troca **tudo de uma vez**, e a MU usa os novos já no próximo pacote (cenário 7)
  - arquivo novo **inválido** → **mantém os antigos** e anota no log (RI-05)

## `supervisor.py`, parte por parte

A cada **100 ms**, o `ciclo()` faz 4 coisas:

```
1. encerrar_inativas()   MU sem pacote há mais de 1 s → encerra a thread dela (RF-03)
2. tratar_respostas()    lê as respostas das MUs ao 100/10 → avisa o trip.py
3. reenviar_pendentes()  100/10 sem resposta há 100 ms → reenvia (até 3 vezes)
4. coletar_lixo()        a cada 1 s: limpeza rápida da memória (só objetos novos)
```

- Um erro inesperado numa rodada vai para o log, e **a ronda continua**.
- A **coleta de lixo** é feita aqui de propósito. O Python limpa a memória sozinho em momentos aleatórios, e essa limpeza pode pausar um trip. O plano (seção 3.5.3) é desligar a limpeza automática e deixar o supervisor fazer limpezas **pequenas e regulares**.

## Dois cuidados entre threads (corrigidos agora)

- **MU recém-criada:** antes, uma MU nova começava com "último pacote = nunca". Se o supervisor olhasse nesse instante, acharia que ela estava parada havia anos e a encerraria. Agora ela começa com a hora em que foi criada.
- **Remover a MU certa:** o supervisor só remove a thread **que ele viu parada**. Se a receptora tiver acabado de criar uma thread nova para o mesmo `idMU`, a nova não é apagada.

## Testado (peças reais, UDP de verdade)

| Teste | Resultado |
|---|---|
| ler `rede.json` e `ajustes.json` do projeto | MU 3 → EI / 25 A; outras → padrão NI / 30 A |
| 9 tipos de arquivo de ajustes inválido (T14) | todos rejeitados, com mensagem clara |
| salvar ajustes novos com o programa rodando (T12) | trocou em menos de 0,7 s |
| salvar arquivo inválido / JSON quebrado | manteve os ajustes antigos e registrou o erro |
| T8: MU para de mandar pacotes | encerrada depois de **1,03 s** |
| 100/10 respondido pela MU | o supervisor leu e tirou dos pendentes |
| coleta de lixo curta | pior caso **0,44 ms** |

## Se o professor perguntar

- **"Como muda o ajuste sem parar o programa?"** A thread de configuração olha o arquivo a cada 500 ms. Se ele foi salvo de novo e está válido, ela troca a tabela inteira de uma vez. A thread da MU pega os ajustes a cada pacote, então a mudança vale no pacote seguinte.
- **"E se o usuário errar o arquivo?"** O arquivo inteiro é rejeitado e a proteção continua com os ajustes antigos (RI-05, risco R7). Um ajuste errado poderia desligar a proteção.
- **"Por que rejeitar tudo, e não só o bloco errado?"** Para não ficar com metade dos ajustes novos e metade antigos.
- **"Como a MU lê os ajustes enquanto eles são trocados?"** Os ajustes são imutáveis, e a troca é uma única atribuição. A MU pega a tabela antiga inteira ou a nova inteira, nunca meio a meio.
- **"Por que o supervisor faz a coleta de lixo?"** Para que as pausas de limpeza aconteçam em hora controlada e curta (menos de 0,5 ms), e não no meio de um trip.

# Testes automáticos (pasta `testes/`)

## Em uma frase

São **103 verificações automáticas**: com um comando, o pytest roda os ensaios do relatório e diz se tudo continua funcionando.

## Analogia

É a **lista de checagem do piloto antes de decolar**. Em vez de conferir à mão, item por item, o pytest confere tudo sozinho em 4 segundos. Se alguém mexer no código e quebrar algo, a lista acusa na hora.

## Como rodar

```bash
.venv/bin/pytest            # roda tudo (cerca de 4 s)
.venv/bin/pytest -v         # mostra o nome de cada teste
.venv/bin/pytest testes/test_curvas.py   # só um arquivo
```

Resultado esperado: `103 passed`.

(O pytest foi instalado num ambiente separado, a pasta `.venv`, que não vai para o git.)

---

## Como é um teste

Um teste é uma função que começa com `test_` e usa `assert` ("garanta que..."):

```python
def test_t3_dispara_no_segundo_pacote():
    f = Funcao50()
    assert [f.avaliar(40, False, 30) for _ in range(2)] == [False, True]
```

Se o `assert` for verdadeiro, o teste passa. Se não, o pytest mostra o que veio e o que era esperado.

Dois recursos usados bastante:
- **`@pytest.mark.parametrize`**: o mesmo teste com vários valores. Por exemplo, as 4 linhas da Tabela 2 num teste só.
- **fixtures** (no `conftest.py`): peças prontas que o teste pede pelo nome, como `log`, `trip`, `config` e `pacotes_99_2`.

## Os dublês (`conftest.py`)

Para testar uma peça sozinha, as outras são trocadas por **versões falsas e simples**, os "dublês":

| Dublê | No lugar de | O que faz |
|---|---|---|
| `LogFalso` | `log_eventos.py` | guarda os eventos numa lista |
| `TripFalso` | `trip.py` | anota os disparos em vez de enviar |
| `ConfigFalsa` | `config.py` | devolve sempre os mesmos ajustes |
| `CanalFalso` | `rede.py` | anota o que seria enviado |
| `GeradorPacotes` | a MU | cria pacotes em sequência (`numPct`, `smpCnt` e tempo coerentes) |

## O que cada arquivo testa

| Arquivo | Testa | Ensaios |
|---|---|---|
| `test_curvas.py` | Tabela 2, tempo infinito no pickup, valores impossíveis | T2 |
| `test_funcoes.py` | `delta_t`, pior fase, função 50 (2 pacotes), função 51 (balde, Figura 8) | T2, T3, T4, T11 |
| `test_pacotes.py` | leitura do Código 2, pacotes inválidos, 101/1, 101/2 e 100/10 iguais aos Códigos 3, 4 e 5 | T5, T13 |
| `test_protecao.py` | thread da MU: trip 51 e 50, um só trip, fim de evento, perdas, ajuste novo, fila cheia, registro | T2, T3, T6, T11, T15 |
| `test_trip.py` | 3 cópias com o mesmo id, RT-01 medido, 100/10 com 3 reenvios, 10 MUs ao mesmo tempo | T5, T7 |
| `test_config.py` | arquivos do projeto, 9 ajustes inválidos, recarga sem parar, manter os antigos | T12, T14 |
| `test_esqueleto.py` | **tudo junto, com UDP de verdade**: sem trip em operação normal, thread por MU, MU encerrada após 1 s, falta vira trip na rede, lixo na porta | T1, T3, T8, T13 |

## Ensaios do relatório × testes

| Ensaio | Coberto? |
|---|---|
| T1–T8, T11–T15 | sim, automático |
| **T9** (RT-01 em 1000 trips) e **T10** (10 MUs em falta) | **não**: são **medições de tempo**, dependem do computador. Ficam para a etapa do "resultado medido", com o simulador (`--repetir`) e o `rt01Ms` do log |

## Se o professor perguntar

- **"Como garante que funciona?"** 103 testes automáticos cobrem os ensaios T1 a T15 do relatório, menos os de medição de tempo (T9 e T10), que são medidos à parte.
- **"Por que dublês?"** Para testar cada peça sozinha, sem rede e sem esperar. Assim, quando um teste falha, já se sabe onde está o problema.
- **"E testar tudo junto?"** O `test_esqueleto.py` sobe o Módulo 2 de verdade, com UDP em 127.0.0.1, e confere o caminho completo: pacote → thread da MU → trip na rede.

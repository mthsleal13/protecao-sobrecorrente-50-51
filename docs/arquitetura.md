# Arquitetura do Módulo 2

Como o Módulo 2 está montado: threads, filas e as interfaces entre os arquivos (o código segue este plano).

Base: relatório TR-02 v1.0 (31/10/2026), seções 1.2, 2.4, 3.1 a 3.5.
Mudança de 01/12/2026: **Módulo 1 → Módulo 2 e Módulo 2 → demais módulos por WiFi.**

## Threads e filas

```mermaid
flowchart LR
    MU(["MUs<br/>99/1, 99/2 · porta 5000"]) --> R["<b>Receptora</b>"]
    R -- "fila MU 1" --> T1["<b>MU 1</b><br/>F50 ‖ F51"]
    R -- "fila MU 2" --> T2["<b>MU 2</b><br/>F50 ‖ F51"]
    R -- "fila MU n" --> Tn["<b>MU n</b><br/>F50 ‖ F51"]
    R --> REG[("RegistroMUs<br/>idMU → thread")]
    T1 --> G["<b>GeradorTrip</b>"]
    T2 --> G
    Tn --> G
    G -- "101/1 ×3 · porta 5002" --> OUT(["Módulos 3, 4 e 6"])
    G -- "100/10 · porta 5001" --> MUR(["MU"])

    S["<b>Supervisor</b> · 100 ms<br/>timeout de 1 s, reenvio do 100/10, gc"] --> REG
    C["<b>Config</b> · 500 ms<br/>recarrega ajustes.json"] -. ajustes .-> T1
    L["<b>Log</b><br/>grava logs/eventos.jsonl"]
    T1 -. "registrar()" .-> L
    G -. "registrar()" .-> L

    style R fill:#257de0,color:#fff
    style T1 fill:#257de0,color:#fff
    style T2 fill:#257de0,color:#fff
    style Tn fill:#257de0,color:#fff
    style G fill:#257de0,color:#fff
```


| Thread | Arquivo | Quantas | Prioridade |
|---|---|---|---|
| Receptora | receptor.py | 1 | alta |
| MU | protecao.py | 1 por MU | alta |
| Supervisor | supervisor.py | 1 | média |
| Configuração | config.py | 1 | baixa |
| Log | log_eventos.py | 1 | baixa |

Regras de projeto:
1. Threads só conversam por **fila** ou por objetos **imutáveis** (modelos.py).
2. Thread de MU **nunca** escreve em disco nem dá `print`: usa `log.registrar()`.
3. Funções 50/51 (funcoes.py, curvas.py) não conhecem rede nem thread: são testadas com pytest.
4. Nenhum IP fixo no código: tudo em `config/rede.json`.

## Interfaces entre as partes

| De → para | Interface |
|---|---|
| rede → receptora | `CanalUDP.receber() -> (bytes, ip) \| None` (None = nada em 0,2 s) |
| receptora → pacotes | `ler_uri(bytes)`, `ler_pacote_medida(obj, uri, ip, t_ns, t_iso) -> PacoteMedida` |
| receptora → registro | `RegistroMUs.obter_ou_criar(id_mu) -> (ThreadMU, nova)` |
| receptora → MU | `ThreadMU.entregar(PacoteMedida) -> bool` (não bloqueia) |
| MU → funções | `escolher_fase(medidas) -> PiorFase \| None`, `delta_t(smp, smp_ant, dt_relogio)`, `Funcao50.avaliar(i50, saturada, limite50)`, `Funcao51.avaliar(i51, dt, curva)` |
| MU → config | `ConfigAjustes.ajustes_para(id_mu) -> Ajustes` |
| MU → trip | `GeradorTrip.disparar(Disparo) -> idEventoProtecao`, `GeradorTrip.fim_evento(Disparo, idEventoProtecao, duracao_ms)` |
| trip → rede | `CanalUDP.enviar_evento(bytes)`, `CanalUDP.enviar_para_mu(bytes, id_mu, ip)` |
| supervisor → rede | `CanalUDP.receber_resposta_mu(espera_s) -> (bytes, ip) \| None` |
| supervisor → trip | `GeradorTrip.reenviar_pendentes()`, `GeradorTrip.confirmar(ref_num_pct, reconhecido)` |
| supervisor → registro | `RegistroMUs.listar()`, `RegistroMUs.remover(id_mu, so_se=thread)` |
| supervisor → MU | `ThreadMU.encerrar()`; lê `ultimo_pacote_ns` |
| todos → log | `LogEventos.registrar(tipo, **dados)` |

## O que o WiFi muda (decisão de 01/12/2026)

Para o código, o socket UDP é o mesmo. Muda a configuração e o que precisa ser medido.

1. **IP das MUs pode vir de DHCP.** O 100/10 vai para o **IP de origem** do pacote recebido, não para 192.168.10.(10+idMU). A fórmula antiga continua disponível (`ipMUPorFormula`).
2. **Broadcast em WiFi perde mais.** Não tem confirmação na camada de enlace e sai na taxa básica do roteador. O trip já vai em 3 cópias; dá para mandar também em **unicast** para o IP do Módulo 6 (`destinosExtrasTrip`), que tem confirmação e retransmissão no WiFi.
3. **O receptor aceita broadcast e unicast** na porta 5000. Se a MU passar a mandar o 99/2 em unicast para o Módulo 2, nada muda no código.
4. **Orçamento de tempo:** o relatório supôs 1 ms por salto de rede (switch). Em WiFi, cada salto passa pelo roteador e varia mais. A folga de 4,2 ms precisa ser **medida** (ensaio novo: latência WiFi M1→M2 e M2→M6).
5. **Banda da rajada:** um 99/2 tem até 1175 bytes; a 1200 pacotes/s isso dá cerca de 11 Mbit/s por MU. Broadcast em WiFi costuma sair a 1–6 Mbit/s. Combinar com o Módulo 1: 99/2 em unicast para o Módulo 2 ou rajada mais lenta.
6. **Pontos a confirmar com o grupo:** o documento do Módulo 1 previa Ethernet (W5500) e WiFi desligado (RH-13, RNF-05). Com WiFi, a MU precisa desligar a economia de energia do rádio (`WIFI_PS_NONE` no ESP32).

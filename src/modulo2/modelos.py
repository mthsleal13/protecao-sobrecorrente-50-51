"""Tipos de dados trocados entre as partes (todos imutáveis).

Contém:
- EstadoMU: E0 Inicialização, E1 Monitorando, E2 Trip, E3 Encerrada (Figura 4);
- MedidaFase: fase, corrente (1 ciclo), correnteMeioCiclo, qualidade, flags;
- PacoteMedida: um 99/1 ou 99/2 já validado + IP de origem + horário de recepção;
- Ajustes: curva, pickup, dial, limite50 (Código 1);
- Disparo: função, fase, corrente, ajuste e o pacote que confirmou o defeito;
- ConfigRede: IPs e portas de config/rede.json.

Por que imutáveis: o mesmo objeto passa de uma thread para outra pela fila sem
precisar de trava.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from modulo2.curvas import CurvaAjustada, criar_curva

# ---------------------------------------------------------------------------
# Bloco 1 - Estados da thread de uma MU (Figura 4, Quadro 9)
# ---------------------------------------------------------------------------

class EstadoMU(Enum):
    INICIALIZACAO = "E0"   # cria a fila, carrega ajustes, zera contador e balde
    MONITORANDO = "E1"     # avalia 50 e 51 a cada pacote
    TRIP = "E2"            # já disparou; não dispara de novo (RF-09)
    ENCERRADA = "E3"       # 1 s sem pacote: libera a fila e termina


# ---------------------------------------------------------------------------
# Bloco 2 - Uma fase de um pacote de medidas
# ---------------------------------------------------------------------------

QUALIDADE_INVALIDA: str = "INVALIDA"
QUALIDADE_SATURACAO: str = "SATURACAO"


@dataclass(frozen=True, slots=True)
class MedidaFase:
    """Medida de uma fase (A, B ou C), como veio no array "medidas"."""

    fase: str                          # "A", "B" ou "C"
    corrente: float                    # RMS de 1 ciclo, em A
    corrente_meio_ciclo: float | None  # RMS de meio ciclo (só no 99/2)
    qualidade: str                     # "BOA", "INVALIDA", "SATURACAO"...
    flags: tuple[str, ...] = ()        # marcações extras, se a MU mandar

    @property
    def valida(self) -> bool:
        """False se a MU marcou a medida como INVALIDA (RF-12)."""
        return self.qualidade != QUALIDADE_INVALIDA

    @property
    def saturada(self) -> bool:
        """True se a fase saturou: conta como acima do limite50 (Cenário 8).

        Aceita SATURACAO no campo qualidade ou na lista flags, porque o
        relatório não fixa onde ela vem (seção 8.3 do Módulo 1).
        """
        return (self.qualidade == QUALIDADE_SATURACAO
                or QUALIDADE_SATURACAO in self.flags)

    @property
    def i50(self) -> float:
        """Corrente usada pela função 50: meio ciclo no 99/2, 1 ciclo no 99/1."""
        if self.corrente_meio_ciclo is None:
            return self.corrente
        return self.corrente_meio_ciclo


# ---------------------------------------------------------------------------
# Bloco 3 - Pacote de medidas recebido (99/1 ou 99/2)
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class PacoteMedida:
    """Um 99/1 ou 99/2 já validado, com os dados da recepção.

    Os campos vêm do Código 2 do relatório; os demais são ignorados (RI-03).
    """

    uri: str                       # "99/1" ou "99/2"
    versao_schema: str             # "1.x"
    id_mu: int                     # 1 a 254
    sv_id: str                     # nome da MU, ex.: "MU03"
    num_pct: int                   # contador de pacotes da MU (perdas, RF-13)
    estado: str                    # estado da MU: "NORMAL", "FALTA", ...
    teste: bool                    # dado sintético (modo de teste)
    smp_cnt: int                   # contador de amostras, 0 a 9599 (Δt)
    time_stamping: str             # horário da medida, dado pela MU (ISO 8601)
    id_evento: int | None          # idEvento da MU (só em rajada 99/2)
    medidas: tuple[MedidaFase, ...]
    # Preenchidos pelo Módulo 2 na recepção:
    ip_origem: str                 # para onde vai o 100/10 (WiFi/DHCP)
    t_recepcao_ns: int             # perf_counter_ns(): mede o RT-01
    t_recepcao_iso: str            # horário de recepção para o 101/1


# ---------------------------------------------------------------------------
# Bloco 4 - Ajustes de proteção de uma MU (Código 1)
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Ajustes:
    """Ajustes de uma MU, com a curva já calculada (seção 3.5.3).

    Mudar um ajuste = criar outro objeto Ajustes e entregar à thread da MU.
    """

    curva: CurvaAjustada   # curva, pickup e dial (curvas.py)
    limite50: float        # corrente da função 50, em A

    @classmethod
    def criar(cls, curva: str, pickup: float, dial: float, limite50: float) -> Ajustes:
        """Monta os ajustes a partir dos valores do ajustes.json.

        Levanta ValueError com valor impossível. As regras do usuário
        (RI-05: pickup < limite50, dial de 0,05 a 1,0) ficam no config.py.
        """
        if not limite50 > 0:
            raise ValueError(f"limite50 deve ser positivo: {limite50!r}")
        return cls(curva=criar_curva(curva, pickup, dial), limite50=float(limite50))

    @property
    def nome_curva(self) -> str:
        return self.curva.nome

    @property
    def pickup(self) -> float:
        return self.curva.pickup

    @property
    def dial(self) -> float:
        return self.curva.dial


# ---------------------------------------------------------------------------
# Bloco 5 - Disparo: o que a thread da MU entrega ao gerador de trip
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Disparo:
    """Decisão de trip, com tudo o que o 101/1 precisa (Quadro 13)."""

    funcao: str             # "50" ou "51"
    fase: str               # fase com a maior corrente
    corrente: float         # valor que causou o trip, em A
    ajuste: float           # ajuste ultrapassado: limite50 ou pickup
    pacote: PacoteMedida    # pacote que confirmou o defeito


# ---------------------------------------------------------------------------
# Bloco 6 - Configuração de rede (config/rede.json)
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class ConfigRede:
    """Endereços e portas. Nenhum IP fica fixo no código (regra 4)."""

    ip_bind: str                         # onde o socket escuta ("0.0.0.0")
    broadcast: str                       # destino do 101/1 e 101/2
    porta_medidas: int                   # 5000: recebe 99/x
    porta_comandos_mu: int               # 5001: envia 100/10
    porta_eventos: int                   # 5002: envia 101/1 e 101/2
    destinos_extras_trip: tuple[str, ...]  # unicast extra do trip (WiFi)
    ip_mu_por_formula: bool              # 100/10 para 192.168.10.(10+idMU)?
    rcvbuf_bytes: int                    # buffer do socket (4 MB)
    timeout_mus: float                   # 1 s sem pacote: encerra a MU
    # Deixa outros programas no MESMO computador (ex.: Módulos 3 e 4 na demo)
    # ouvirem a porta 5000 junto. Desligado: um Módulo 2 esquecido rodando
    # vira erro "porta ocupada" em vez de dividir os pacotes em silêncio.
    compartilhar_porta: bool = False

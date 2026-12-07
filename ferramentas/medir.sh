#!/bin/bash
# Mede o RT-01 (ensaios T9 e T10): liga o Módulo 2, roda o simulador e analisa o log.
#
# Uso (da pasta do projeto):
#   ./ferramentas/medir.sh normal               # prioridade normal, cerca de 6 min
#   sudo ./ferramentas/medir.sh sudo            # prioridade alta (pede a senha), cerca de 6 min
#   sudo ./ferramentas/medir.sh sudo-longo longo  # medição longa: cerca de 21 min, cerca de 13 000 trips
#
# Resultado: logs/medicoes/t9-<nome>.* e logs/medicoes/t10-<nome>.*

set -e
cd "$(dirname "$0")/.."

# Impede o Mac de entrar em repouso durante a medição (a tela pode apagar).
if [ -z "$CAFEINADO" ] && command -v caffeinate >/dev/null; then
    CAFEINADO=1 exec caffeinate -i "$0" "$@"
fi

NOME=${1:-normal}
MODO=${2:-curto}
if [ "$MODO" = "longo" ]; then
    TEMPO_T9=902     # 15 min: cerca de 3000 trips
    TEMPO_T10=301    # 5 min: cerca de 1000 rodadas x 10 MUs = 10 000 trips
else
    TEMPO_T9=302     # 5 min: cerca de 1000 trips
    TEMPO_T10=31     # 100 rodadas x 10 MUs = 1000 trips
fi
mkdir -p logs/medicoes

medir() {
    local ROTULO=$1; shift
    local LOG=logs/medicoes/$ROTULO.jsonl
    rm -f "$LOG"
    echo "=== $ROTULO ($(date +%H:%M)): simulador $*"
    PYTHONPATH=src python3 -m modulo2 --rede config/rede-local.json --log "$LOG" --sem-tela \
        > "logs/medicoes/$ROTULO-m2.txt" 2>&1 &
    local M2=$!
    sleep 1
    python3 ferramentas/simulador_mu.py "$@" > "logs/medicoes/$ROTULO-sim.txt" 2>&1
    sleep 0.5
    kill -TERM $M2; wait $M2 || true
    python3 ferramentas/analisar_rt01.py "$LOG" --csv "logs/medicoes/$ROTULO.csv"
    echo
}

echo "Medição '$NOME' ($MODO): T9 por $TEMPO_T9 s, depois T10 por $TEMPO_T10 s. Início: $(date +%H:%M)"

# T9: 3 MUs, uma falta na MU 2 a cada 0,3 s
medir "t9-$NOME" --mus 3 --falta-mu 2 --apos 1 --duracao 0.1 --repetir 0.3 --tempo $TEMPO_T9

# T10: 10 MUs em falta AO MESMO TEMPO, a cada 0,3 s
medir "t10-$NOME" --mus 10 --falta-mu 0 --apos 1 --duracao 0.1 --repetir 0.3 --tempo $TEMPO_T10

# Com sudo, os arquivos ficariam do root: devolve para o usuário.
if [ -n "$SUDO_USER" ]; then chown -R "$SUDO_USER" logs; fi
echo "Fim: $(date +%H:%M)"

"""Funções de proteção, sem rede e sem thread (testáveis com pytest).

Vai conter:
- delta_t(smpCnt atual, anterior): intervalo pelo contador de amostras (9600/s);
- escolher_fase(medidas): pior fase entre A, B e C, ignorando INVALIDA, SATURACAO conta como acima;
- Funcao50: dispara no 2º pacote seguido acima do limite50 (RF-05);
- Funcao51: método do "balde", soma Δt / t(I) até chegar a 1 (Figura 8, RF-06).
"""

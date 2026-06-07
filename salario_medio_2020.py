# ============================================================
# DISTRIBUIÇÃO DE RENDA — BRASIL 2020
# Metodologia: PNAD Contínua / LCA Consultores / Censo 2022
# Trabalhadores ocupados por faixa de salário mínimo
#
# FONTES:
#   - Salário mínimo 2020: Decreto 10.294/2020 (R$1.045)
#   - Faixas até 2SM: LCA Consultores via PNAD Contínua IBGE
#     (série histórica trimestral, publicada pelo Sindeprestem, 2022)
#   - Distribuição interna >2SM: Censo Demográfico 2022
#     (CNN Brasil / IBGE, out/2023)
# ============================================================

# --- PARÂMETRO BASE ---
SM_2020 = 1045.0  # Salário mínimo vigente em 2020

# --- ÂNCORAS REAIS POR FAIXA DE SM (média anual 2020) ---
ate_1sm   = 34.0   # % dos ocupados com até R$ 1.045
entre_1_2 = 33.0   # % dos ocupados com R$ 1.045 a R$ 2.090
acima_2sm = 33.0   # % dos ocupados com mais de R$ 2.090

# --- DISTRIBUIÇÃO INTERNA DO GRUPO >2SM (proxy Censo 2022) ---
# Censo 2022: 2–5SM = 24,4% dos ocupados; >5SM = 7,6% dos ocupados
# Do grupo >2SM: 76,25% estão entre 2–5SM; 23,75% estão acima de 5SM
share_2a5sm  = 24.4 / (24.4 + 7.6)   # 76.25%
share_acima5 = 7.6  / (24.4 + 7.6)   # 23.75%

pct_2a5sm_2020  = acima_2sm * share_2a5sm    # ~25.2% dos ocupados
pct_acima5_2020 = acima_2sm * share_acima5   # ~7.8%  dos ocupados

# --- CORTES DESEJADOS ---
corte1 = 2310.0   # R$ 2.310 = 2,21 SM de 2020
corte2 = 3450.0   # R$ 3.450 = 3,30 SM de 2020
# Ambos os cortes estão dentro da faixa 2SM–5SM (R$ 2.090 – R$ 5.225)

# --- INTERPOLAÇÃO DENTRO DA FAIXA 2SM–5SM ---
limite_2sm = SM_2020 * 2   # R$ 2.090
limite_5sm = SM_2020 * 5   # R$ 5.225

# Fração da faixa 2–5SM que fica abaixo de cada corte
frac1 = (corte1 - limite_2sm) / (limite_5sm - limite_2sm)  # 21,0% da faixa
frac2 = (corte2 - limite_2sm) / (limite_5sm - limite_2sm)  # 41,1% da faixa

# --- CÁLCULO DOS PERCENTUAIS FINAIS ---
pct_ate_r2310     = ate_1sm + entre_1_2 + pct_2a5sm_2020 * frac1
pct_r2310_a_r3450 = pct_2a5sm_2020 * (frac2 - frac1)
pct_acima_r3450   = pct_2a5sm_2020 * (1 - frac2) + pct_acima5_2020

# --- OUTPUT ---
print("=" * 52)
print("  DISTRIBUIÇÃO DE RENDA — BRASIL 2020")
print("  Fonte: PNAD Contínua / LCA Consultores / Censo 2022")
print("=" * 52)
print(f"  SM 2020  = R$ {SM_2020:,.0f}")
print(f"  2SM 2020 = R$ {limite_2sm:,.0f}")
print(f"  5SM 2020 = R$ {limite_5sm:,.0f}")
print(f"  R$ 2.310 = {corte1/SM_2020:.2f} SM")
print(f"  R$ 3.450 = {corte2/SM_2020:.2f} SM")
print("-" * 52)
print(f"  Até R$ 2.310          :  {pct_ate_r2310:.1f}%")
print(f"  R$ 2.310 a R$ 3.450   :  {pct_r2310_a_r3450:.1f}%")
print(f"  Acima de R$ 3.450     :  {pct_acima_r3450:.1f}%")
print("-" * 52)
print(f"  Soma de verificação   : {pct_ate_r2310 + pct_r2310_a_r3450 + pct_acima_r3450:.1f}%")
print("=" * 52)
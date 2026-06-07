# ============================================
# INSTALAR (rode uma vez no terminal):
# pip install yfinance pandas scipy matplotlib python-bcb
# ============================================

import pandas as pd
from bcb import sgs
import yfinance as yf
from scipy import stats
import matplotlib.pyplot as plt
import warnings
warnings.filterwarnings('ignore')

# ================================================
# BLOCO 1: TAXA REAL — Swap DI x IPCA 360 dias
# Fonte: Banco Central do Brasil, SGS série 7828
# ================================================

# Série 7828 = Swap DI x IPCA 360 dias (proxy de juro real 1Y)
# É pública, gratuita e via API — sem precisar de arquivo
taxa_raw = sgs.get({'taxa_real': 7828}, start='2020-01-01', end='2024-12-31')
taxa_raw.index = pd.to_datetime(taxa_raw.index)

# Resample mensal (último dia útil do mês)
taxa_mensal = taxa_raw['taxa_real'].resample('ME').last()
delta_taxa  = taxa_mensal.diff().dropna()  # variação em p.p.

print("✅ Taxa real carregada (BCB - SGS 7828):")
print(taxa_mensal.head())


# ================================================
# BLOCO 2: COTAÇÕES DAS AÇÕES (Yahoo Finance)
# ================================================

acoes = ['DIRR3.SA', 'CYRE3.SA', 'EZTC3.SA', 'MRVE3.SA', 'TEND3.SA']

precos = yf.download(acoes, start='2020-01-01', end='2024-12-31',
                     auto_adjust=True, progress=False)['Close']

# Retorno mensal
retornos_mensais = precos.resample('ME').last().pct_change().dropna()

print("\n✅ Cotações carregadas (Yahoo Finance):")
print(retornos_mensais.head())

# ================================================
# BLOCO 3: ALINHAR E CALCULAR CORRELAÇÃO
# ================================================

df = pd.concat([retornos_mensais, delta_taxa.rename('delta_taxa')], axis=1).dropna()

print(f"\n📅 Período: {df.index[0].date()} → {df.index[-1].date()}")
print(f"   Meses disponíveis: {len(df)}\n")

print("=" * 55)
print(f"{'Ação':<10} {'Correlação':>12} {'P-valor':>10} {'Sig?':>15}")
print("=" * 55)

resultados = {}
for acao in acoes:
    nome = acao.replace('.SA', '')
    if nome in df.columns:
        serie = df[nome].dropna()
        taxa_alinhada = df.loc[serie.index, 'delta_taxa']
        r, p = stats.pearsonr(serie, taxa_alinhada)
        resultados[nome] = {'r': round(r, 2), 'p': round(p, 3)}
        sig = "✅ sig." if p < 0.05 else "⚠️ não sig."
        print(f"{nome:<10} {r:>12.2f} {p:>10.3f} {sig:>15}")

print("=" * 55)
print("Fonte taxa: BCB SGS 7828 | Fonte ações: Yahoo Finance")

# ================================================
# BLOCO 4: GRÁFICO
# ================================================

nomes_validos = [a.replace('.SA','') for a in acoes if a.replace('.SA','') in df.columns]
fig, axes = plt.subplots(1, len(nomes_validos), figsize=(16, 4))

for i, nome in enumerate(nomes_validos):
    r = resultados[nome]['r']
    axes[i].scatter(df['delta_taxa'], df[nome], alpha=0.6, color='steelblue', s=40)
    axes[i].axhline(0, color='gray', linewidth=0.5)
    axes[i].axvline(0, color='gray', linewidth=0.5)
    axes[i].set_title(f"{nome}\nr = {r}", fontsize=11)
    axes[i].set_xlabel("Δ Taxa Real (p.p.)")
    axes[i].set_ylabel("Retorno Mensal")

plt.suptitle("Correlação: Retorno Ações vs Variação Taxa Real (BCB SGS 7828)",
             fontsize=12, fontweight='bold')
plt.tight_layout()
plt.savefig('correlacao_homebuilders.png', dpi=150, bbox_inches='tight')
plt.show()
print("\n✅ Gráfico salvo como 'correlacao_homebuilders.png'")
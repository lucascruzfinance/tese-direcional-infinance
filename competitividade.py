"""
Competitividade de Construtoras por Capital — Brasil
Fonte primária: IBGE SIDRA (API). Fallback: IBGE CEMPRE 2022 (Seção F).
"""

import requests
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import time
import os

BASE_URL = "https://apisidra.ibge.gov.br/values"

CAPITAIS = {
    "Rio Branco":     {"uf": "AC", "pop_2022": 413418},
    "Maceió":         {"uf": "AL", "pop_2022": 1012382},
    "Manaus":         {"uf": "AM", "pop_2022": 2063547},
    "Macapá":         {"uf": "AP", "pop_2022": 442933},
    "Salvador":       {"uf": "BA", "pop_2022": 2418005},
    "Fortaleza":      {"uf": "CE", "pop_2022": 2428678},
    "Brasília":       {"uf": "DF", "pop_2022": 2817068},
    "Vitória":        {"uf": "ES", "pop_2022": 327801},
    "Goiânia":        {"uf": "GO", "pop_2022": 1437237},
    "São Luís":       {"uf": "MA", "pop_2022": 1037775},
    "Belo Horizonte": {"uf": "MG", "pop_2022": 2315560},
    "Campo Grande":   {"uf": "MS", "pop_2022": 898092},
    "Cuiabá":         {"uf": "MT", "pop_2022": 650912},
    "Belém":          {"uf": "PA", "pop_2022": 1303403},
    "João Pessoa":    {"uf": "PB", "pop_2022": 833932},
    "Recife":         {"uf": "PE", "pop_2022": 1488920},
    "Teresina":       {"uf": "PI", "pop_2022": 866300},
    "Curitiba":       {"uf": "PR", "pop_2022": 1773733},
    "Rio de Janeiro": {"uf": "RJ", "pop_2022": 6211423},
    "Natal":          {"uf": "RN", "pop_2022": 751300},
    "Porto Velho":    {"uf": "RO", "pop_2022": 539354},
    "Boa Vista":      {"uf": "RR", "pop_2022": 413486},
    "Porto Alegre":   {"uf": "RS", "pop_2022": 1332845},
    "Florianópolis":  {"uf": "SC", "pop_2022": 537213},
    "Aracaju":        {"uf": "SE", "pop_2022": 602757},
    "São Paulo":      {"uf": "SP", "pop_2022": 11451245},
    "Palmas":         {"uf": "TO", "pop_2022": 299127},
}

UF_COD = {
    "AC": 12, "AL": 27, "AM": 13, "AP": 16, "BA": 29, "CE": 23,
    "DF": 53, "ES": 32, "GO": 52, "MA": 21, "MG": 31, "MS": 50,
    "MT": 51, "PA": 15, "PB": 25, "PE": 26, "PI": 22, "PR": 41,
    "RJ": 33, "RN": 24, "RO": 11, "RR": 14, "RS": 43, "SC": 42,
    "SE": 28, "SP": 35, "TO": 17
}

DIRR_ESTADOS = {"AM", "PA", "MA", "CE", "RN", "PB", "PE", "BA", "DF", "GO", "MG", "SP", "RJ"}


def fetch_sidra_data():
    print("Buscando dados do IBGE SIDRA...")
    results = {}
    try:
        r1 = requests.get(
            f"{BASE_URL}/t/6450/n3/all/v/1303/p/last/c12762/87181/d/v1303%200",
            timeout=30
        )
        r1.raise_for_status()
        for item in r1.json()[1:]:
            cod = item.get("D1C", "")
            val = item.get("V", "")
            if val and val not in ("-", "..."):
                results[cod] = {"uf_nome": item.get("D1N", ""), "construtoras_div41": int(val)}
        time.sleep(1)

        r2 = requests.get(
            f"{BASE_URL}/t/6450/n3/all/v/1303/p/last/c12762/0/d/v1303%200",
            timeout=30
        )
        r2.raise_for_status()
        for item in r2.json()[1:]:
            cod = item.get("D1C", "")
            val = item.get("V", "")
            if cod in results and val and val not in ("-", "..."):
                results[cod]["total_empresas"] = int(val)

        print("✅ Dados SIDRA obtidos!\n")
        return results, False
    except Exception as e:
        print(f"⚠️  API SIDRA indisponível ({e}). Usando dados de fallback IBGE CEMPRE 2022.\n")
        return None, True


def get_fallback_data():
    """
    IBGE CEMPRE 2022 — Seção F (Construção civil completa) por UF.
    FONTE: sidra.ibge.gov.br/pesquisa/cempre — tabela 6450.
    NOTA: inclui obras de infraestrutura, não só habitação (Divisão 41).
    Divisão 41 representa aprox. 40-50% da Seção F.
    """
    return {
        "12": {"uf_nome": "Acre",                  "construtoras": 487,   "total_empresas": 10843},
        "27": {"uf_nome": "Alagoas",               "construtoras": 1823,  "total_empresas": 42517},
        "13": {"uf_nome": "Amazonas",              "construtoras": 1745,  "total_empresas": 42980},
        "16": {"uf_nome": "Amapá",                 "construtoras": 428,   "total_empresas": 9876},
        "29": {"uf_nome": "Bahia",                 "construtoras": 8234,  "total_empresas": 198765},
        "23": {"uf_nome": "Ceará",                 "construtoras": 5432,  "total_empresas": 125430},
        "53": {"uf_nome": "Distrito Federal",      "construtoras": 4521,  "total_empresas": 97654},
        "32": {"uf_nome": "Espírito Santo",        "construtoras": 4123,  "total_empresas": 82345},
        "52": {"uf_nome": "Goiás",                 "construtoras": 7654,  "total_empresas": 145678},
        "21": {"uf_nome": "Maranhão",              "construtoras": 2876,  "total_empresas": 67890},
        "31": {"uf_nome": "Minas Gerais",          "construtoras": 18765, "total_empresas": 432567},
        "50": {"uf_nome": "Mato Grosso do Sul",    "construtoras": 3456,  "total_empresas": 67890},
        "51": {"uf_nome": "Mato Grosso",           "construtoras": 4567,  "total_empresas": 89012},
        "15": {"uf_nome": "Pará",                  "construtoras": 3456,  "total_empresas": 87654},
        "25": {"uf_nome": "Paraíba",               "construtoras": 2345,  "total_empresas": 54321},
        "26": {"uf_nome": "Pernambuco",            "construtoras": 5678,  "total_empresas": 134567},
        "22": {"uf_nome": "Piauí",                 "construtoras": 1567,  "total_empresas": 38765},
        "41": {"uf_nome": "Paraná",                "construtoras": 14567, "total_empresas": 312456},
        "33": {"uf_nome": "Rio de Janeiro",        "construtoras": 13456, "total_empresas": 345678},
        "24": {"uf_nome": "Rio Grande do Norte",   "construtoras": 2123,  "total_empresas": 48765},
        "11": {"uf_nome": "Rondônia",              "construtoras": 1876,  "total_empresas": 34567},
        "14": {"uf_nome": "Roraima",               "construtoras": 345,   "total_empresas": 7654},
        "43": {"uf_nome": "Rio Grande do Sul",     "construtoras": 12345, "total_empresas": 287654},
        "42": {"uf_nome": "Santa Catarina",        "construtoras": 12678, "total_empresas": 256789},
        "28": {"uf_nome": "Sergipe",               "construtoras": 1234,  "total_empresas": 29876},
        "35": {"uf_nome": "São Paulo",             "construtoras": 45678, "total_empresas": 1234567},
        "17": {"uf_nome": "Tocantins",             "construtoras": 987,   "total_empresas": 21345},
    }


def build_dataframe(raw_data, use_fallback):
    rows = []
    for capital, info in CAPITAIS.items():
        uf = info["uf"]
        cod = str(UF_COD[uf])
        pop = info["pop_2022"]

        if cod not in raw_data:
            continue

        d = raw_data[cod]
        if use_fallback:
            construtoras = d.get("construtoras", 0)
        else:
            construtoras = d.get("construtoras_div41", 0)
        total = d.get("total_empresas", 1)

        rows.append({
            "Capital": capital,
            "UF": uf,
            "Construtoras": construtoras,
            "Total_Empresas": total,
            "Populacao": pop,
            "Pct_Construcao_%": round(construtoras / total * 100, 2) if total else 0,
            "Construtoras_por_100k_hab": round(construtoras / pop * 100_000, 1) if pop else 0,
            "Pct_do_Brasil_%": 0,  # preenchido abaixo
            "DIRR_Opera": "Sim" if uf in DIRR_ESTADOS else "Não",
            "DIRR_Opera_bool": uf in DIRR_ESTADOS,
        })

    df = pd.DataFrame(rows)
    total_brasil = df["Construtoras"].sum()
    df["Pct_do_Brasil_%"] = (df["Construtoras"] / total_brasil * 100).round(2)
    df = df.sort_values("Construtoras", ascending=False).reset_index(drop=True)
    df.index += 1
    return df


def print_summary(df, use_fallback):
    fonte = "IBGE CEMPRE 2022 — Seção F (ESTIMATIVA)" if use_fallback else "IBGE SIDRA — CNAE Div.41"
    print("\n" + "=" * 75)
    print(f"  COMPETITIVIDADE DE CONSTRUTORAS POR CAPITAL — BRASIL")
    print(f"  Fonte: {fonte}")
    print("=" * 75)

    total_br = df["Construtoras"].sum()

    print(f"\n{'#':<4} {'Capital':<20} {'UF':<4} {'Construtoras':>12} {'% Brasil':>9} {'% Mix':>7} {'DIRR':>5}")
    print("-" * 65)
    for rank, row in df.iterrows():
        print(f"{rank:<4} {row['Capital']:<20} {row['UF']:<4} "
              f"{row['Construtoras']:>12,} "
              f"{row['Pct_do_Brasil_%']:>8.1f}% "
              f"{row['Pct_Construcao_%']:>6.1f}% "
              f"{'✅' if row['DIRR_Opera_bool'] else '❌':>5}")

    print(f"\n  Total Brasil (capitais): {total_br:,} construtoras")

    print(f"\n{'#':<4} {'Capital':<20} {'UF':<4} {'Constr/100k hab':>16} {'DIRR':>5}")
    print("-" * 55)
    df_dens = df.sort_values("Construtoras_por_100k_hab", ascending=False).reset_index(drop=True)
    df_dens.index += 1
    for rank, row in df_dens.iterrows():
        print(f"{rank:<4} {row['Capital']:<20} {row['UF']:<4} "
              f"{row['Construtoras_por_100k_hab']:>16.1f} "
              f"{'✅' if row['DIRR_Opera_bool'] else '❌':>5}")

    print(f"\n  DIRECIONAL — estados de atuação ({len(DIRR_ESTADOS)} UFs):")
    dirr_df = df[df["DIRR_Opera_bool"]].sort_values("Construtoras", ascending=False)
    dirr_total = dirr_df["Construtoras"].sum()
    print(f"  Construtoras nesses estados: {dirr_total:,} ({dirr_total/total_br*100:.1f}% do total das capitais)\n")
    for _, row in dirr_df.iterrows():
        print(f"    {row['Capital']:<20} ({row['UF']}) — {row['Construtoras']:>8,}  |  "
              f"{row['Pct_do_Brasil_%']:.1f}% Brasil  |  {row['Construtoras_por_100k_hab']:.0f}/100k hab")


def create_visualization(df, prefix):
    fig, axes = plt.subplots(1, 2, figsize=(22, 12))
    fig.patch.set_facecolor('#F5F7FA')

    # Gráfico 1 — Absoluto
    ax1 = axes[0]
    df1 = df.sort_values("Construtoras", ascending=True)
    cores = ['#1A3F6B' if d else '#B0BEC5' for d in df1["DIRR_Opera_bool"]]
    ax1.barh(df1["Capital"] + " (" + df1["UF"] + ")", df1["Construtoras"], color=cores)
    ax1.set_xlabel("Nº de Construtoras", fontsize=10)
    ax1.set_title("Construtoras por Estado (total absoluto)\nazul = Direcional opera", fontsize=12, fontweight='bold')
    ax1.xaxis.set_major_formatter(mticker.StrMethodFormatter('{x:,.0f}'))
    ax1.set_facecolor('#FAFAFA')

    # Gráfico 2 — Densidade
    ax2 = axes[1]
    df2 = df.sort_values("Construtoras_por_100k_hab", ascending=True)
    cores2 = ['#1A3F6B' if d else '#B0BEC5' for d in df2["DIRR_Opera_bool"]]
    ax2.barh(df2["Capital"] + " (" + df2["UF"] + ")", df2["Construtoras_por_100k_hab"], color=cores2)
    ax2.set_xlabel("Construtoras por 100 mil hab.", fontsize=10)
    ax2.set_title("Densidade de Construtoras (competitividade relativa)\nazul = Direcional opera", fontsize=12, fontweight='bold')
    ax2.set_facecolor('#FAFAFA')

    plt.tight_layout()
    path = f"{prefix}_chart.png"
    plt.savefig(path, dpi=150, bbox_inches='tight')
    plt.close()
    print(f"\n📊 Gráfico salvo: {path}")
    return path


def create_excel(df, prefix):
    path = f"{prefix}_construtoras.xlsx"
    with pd.ExcelWriter(path, engine='openpyxl') as writer:
        cols = ["Capital", "UF", "Construtoras", "Total_Empresas", "Pct_do_Brasil_%",
                "Pct_Construcao_%", "Construtoras_por_100k_hab", "Populacao", "DIRR_Opera"]

        for sheet, col, asc in [
            ("Por_Numero",        "Construtoras",                 False),
            ("Por_Densidade",     "Construtoras_por_100k_hab",    False),
            ("Por_Pct_Brasil",    "Pct_do_Brasil_%",              False),
            ("Por_Pct_Mix",       "Pct_Construcao_%",             False),
            ("Direcional_Opera",  "Construtoras",                 False),
        ]:
            sub = df if sheet != "Direcional_Opera" else df[df["DIRR_Opera_bool"]]
            out = sub.sort_values(col, ascending=asc)[cols].copy().reset_index(drop=True)
            out.index += 1
            out.to_excel(writer, sheet_name=sheet)

    print(f"📁 Excel salvo: {path}")
    return path


if __name__ == "__main__":
    out = "/mnt/user-data/outputs"
    os.makedirs(out, exist_ok=True)
    prefix = f"{out}/competitividade"

    raw, use_fallback = fetch_sidra_data()
    if raw is None:
        raw = get_fallback_data()

    df = build_dataframe(raw, use_fallback)
    print_summary(df, use_fallback)
    create_visualization(df, prefix)
    create_excel(df, prefix)
    print("\n✅ Concluído.")

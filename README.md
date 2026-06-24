# 📊 Trainee InFinance 26.1 - Asset Management: Direcional (DIRR3)

## Visão Geral

Este repositório contém os **scripts Python desenvolvidos durante meu Trainee de Asset Management no InFinance (Insper)** no primeiro trimestre de 2026. Os códigos foram utilizados para realizar uma **análise de investimento fundamentalista e técnica sobre Direcional Engenharia (DIRR3)**, uma construtora brasileira listada na B3, explorando aspectos macroeconômicos, competitivos e operacionais da empresa.

## 🎯 Objetivo

Desenvolver uma **tese de investimento estruturada** sobre DIRR3 a partir de análises quantitativas e qualitativas, considerando:
- Dinâmica de mercado imobiliário brasileiro
- Impacto de variáveis macroeconômicas (taxa de juros, inflação)
- Posicionamento competitivo no setor
- Métricas operacionais e de valuation

## 📁 Estrutura dos Arquivos

### 1. Correlação Juros x Preço Ações.py

**Finalidade:** Análise estatística da relação entre taxa Selic/taxa de juros e performance do preço da ação DIRR3.

**Conceitos Financeiros:**
A taxa de juros é uma das principais variáveis macroeconômicas que afetam empresas imobiliárias, pois impacta custo de financiamento e poder de compra dos consumidores. Este script busca identificar o grau de correlação (correlação de Pearson) entre Selic e preço de DIRR3, permitindo entender a sensibilidade da ação a mudanças em política monetária. Em contextos de aperto monetário, empresas imobiliárias tendem a sofrer pressão maior pela redução de demanda, enquanto períodos de redução de juros favorecem o setor.

---

### 2. Market share sp.py

**Finalidade:** Análise de participação de mercado (market share) da Direcional no mercado de Real Estate de São Paulo.

**Conceitos Financeiros:**
Market share é um indicador crítico de competitividade e poder de mercado que determina a relevância da empresa no setor e sua capacidade de precificação. Em real estate, market share reflete a quantidade de unidades vendidas ou a receita de vendas da empresa. Este indicador é fundamental para avaliar moat (vantagem competitiva) e a sustentabilidade de margens operacionais. Uma empresa com market share crescente em um mercado maduro demonstra ganho de participação em relação aos concorrentes, sugerindo vantagens competitivas defensáveis.

---

### 3. competicao.py

**Finalidade:** Análise do ambiente competitivo de Direcional — identificação e avaliação de concorrentes diretos.

**Conceitos Financeiros:**
Este script mapeia concorrentes (Cyrela, Brookfield, MRV, Klabin, PDG, etc.) e compara métricas operacionais como volume de vendas, preço médio por m² e margens. Também avalia posicionamento estratégico em segmentos específicos (baixa renda, mid-range, premium). A análise suporta avaliação das 5 Forças de Porter e dinâmica competitiva, ajudando a entender se Direcional é um player defensável ou se enfrenta pressão crescente.

---

### 4. competitividade.py

**Finalidade:** Análise aprofundada de **vantagens e desvantagens competitivas** de Direcional versus concorrentes.

**Conceitos Financeiros:**
Este script avalia ROIC (Return on Invested Capital) comparado e analisa CAP (Competitive Advantage Period) — por quanto tempo a empresa pode manter returns acima do WACC. Também avalia ativos intangíveis como marca e relacionamento com fornecedores/distribuidores. A análise conecta-se com o framework de "moat" de Greenwald & Kahn (Competition Demystified), determinando se Direcional possui vantagens sustentáveis ou se seu desempenho depende de ciclos econômicos.

---

### 5. preço medio.py

**Finalidade:** Cálculo de preço médio por unidade (preço por m² ou preço por apartamento) no portfólio de Direcional.

**Conceitos Financeiros:**
Esta é uma métrica operacional essencial em real estate que reflete positioning e poder de precificação. Variação de preço médio ao longo do tempo indica tendência de demanda e pricing power. A comparação com concorrentes revela diferenciação de produto. Esse número é a base para estimativas de receita futura em modelos de valuation e ajuda a entender se a empresa está "tradando para cima" ou perdendo poder de mercado.

---

### 6. salario_medio_2020.py

**Finalidade:** Análise de média salarial em 2020, contexto para demanda habitacional e poder de compra do consumidor potencial.

**Conceitos Financeiros:**
Real estate é fortemente correlacionado com renda média da população. Variações salariais afetam capacidade de financiamento e demanda por crédito imobiliário. Este script fornece contexto macroeconômico relevante para projeções de demanda futura e suporta análise de segmentação de mercado (baixa renda, mid-range, premium). Entender o poder de compra do consumidor é crítico para estimar mercado endereçável e potencial de crescimento.

---

## 🛠️ Tecnologias e Bibliotecas

Os scripts utilizam:
- **Python 3.8+**
- **Pandas** — manipulação e análise de dados
- **NumPy** — operações numéricas
- **Matplotlib / Seaborn** — visualização de dados
- **SciPy** — cálculos estatísticos (correlação, regressão)
- **yfinance** — coleta de dados de preços históricos (quando aplicável)

## 📊 Frameworks de Análise Utilizados

### 1. Competitive Moat Analysis
(Greenwald & Kahn, *Competition Demystified*)
Avaliação de sustentabilidade da vantagem competitiva, identificação de barreiras à entrada e imitação, determinando se Direcional pode manter rentabilidade superior ao custo de capital.

### 2. ROIC e WACC
Retorno sobre capital investido comparado ao custo de capital — determinante central de criação de valor. Empresas com ROIC > WACC criam valor; aquelas com ROIC < WACC destroem valor.

### 3. 5 Forças de Porter
Análise de rivalidade entre concorrentes, poder de barganha de fornecedores e clientes, ameaça de novos entrantes e produtos substitutos. Essencial para entender atratividade estrutural da indústria imobiliária.

### 4. Análise Macroeconômica
Impacto de juros, inflação, desemprego e dinâmica de crédito imobiliário sobre a demanda por habitação e performance de Direcional.

## 🎓 Contexto Educacional

Este repositório foi desenvolvido como parte de:
- **Programa Trainee InFinance** (Insper)
- **Núcleo de Equity Research e Asset Management**
- **Período:** Q1 2026

O objetivo foi combinar **conhecimento de finance** (valuation, análise competitiva, macroeconômica) com **skills de programação** (Python, análise quantitativa) para desenvolver uma **tese de investimento estruturada e defensável**.

## 📈 Como Executar

Para executar os scripts:

```bash
# Instalar dependências (se necessário)
pip install pandas numpy matplotlib seaborn scipy yfinance

# Executar um script específico
python "Correlação Juros x Preço Ações.py"
python "Market share sp.py"
python competicao.py
python competitividade.py
python "preço medio.py"
python salario_medio_2020.py
```

> **Nota:** Alguns scripts podem exigir dados em CSV ou de APIs. Verifique as dependências internas de cada arquivo.

## 📚 Referências Bibliográficas

**Frameworks e Conceitos Utilizados:**
- Greenwald, B. & Kahn, J. *Competition Demystified* — Análise competitiva e moat
- Mauboussin, M. & Callahan, D. *Measuring the Moat* — Quantificação de vantagem competitiva
- Porter, M. *Competitive Advantage* — Análise estrutural de indústrias
- Graham, B. & Dodd, D. *Security Analysis* — Fundamentos de equity research

## 🔗 Conexão com Objetivos de Carreira

Este repositório exemplifica a **integração de Ciência da Computação com Finance**:
- ✅ Desenvolvimento de **scripts de análise quantitativa**
- ✅ Aplicação de **frameworks de investment** a dados reais
- ✅ Prototipagem de **ferramentas de research** (futura automação)
- ✅ Demonstração de **pensamento estratégico** em investimentos

## 💡 Próximos Passos / Melhorias Planejadas

- [ ] Integração com APIs de dados (yfinance, B3 API)
- [ ] Automatização de coleta de dados
- [ ] Dashboard interativo com Plotly
- [ ] Modelo de valuation (DCF) integrado
- [ ] Backtesting de tese de investimento

## 📝 Notas Importantes

Este repositório reflete **análise em desenvolvimento** como parte de programa educacional. Os códigos servem como **ferramentas de aprendizado** e não devem ser considerados recomendação de investimento.

---

**Autor:** Lucas Cruz  
**Afiliação:** Insper — Ciências da Computação + InFinance  
**Data:** Q1 2026  
**Contato:** [lucascruzfinance](https://github.com/lucascruzfinance)

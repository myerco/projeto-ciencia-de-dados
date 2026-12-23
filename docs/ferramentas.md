# Ferramentas complementares para a disciplina

Este documento reúne sugestões de ferramentas para uma disciplina de graduação em Ciência de Dados, considerando o princípio de **equilibrar conceitos e ferramentas**: cada tema começa pelo conceito, é praticado com uma ferramenta principal e, quando possível, comparado com uma alternativa. O objetivo não é usar o maior número de ferramentas, mas formar estudantes capazes de escolher, justificar e combinar tecnologias.

## 1. Critérios de escolha

1. **Conceito antes da ferramenta:** só apresentar uma ferramenta depois que o problema e os conceitos envolvidos estiverem claros.
2. **Uma principal + uma alternativa por tema:** evita sobrecarga cognitiva e permite comparação crítica.
3. **Preferência por software livre e estável:** reduz custos e facilita a reprodução após o curso.
4. **Privacidade por padrão:** dados fictícios ou anonimizados; cautela com serviços em nuvem que mudam termos de uso ou cobram por créditos.
5. **Baixo custo de manutenção:** o professor deve conseguir manter o ambiente com os recursos institucionais disponíveis.
6. **Reprodutibilidade:** versões fixadas, ambiente em containers, testes e documentação.

## 2. Mapa de ferramentas por camada

| Camada | Já no DataLab | Sugestões complementares | Onde entra no curso | Cuidados |
| --- | --- | --- | --- | --- |
| Versionamento e reprodutibilidade | Git, GitHub, GitHub Actions, Docker | `uv` ou `conda-lock`, DVC, pre-commit | Semanas iniciais e projeto final | Evitar ensinar muitos gerenciadores de ambiente ao mesmo tempo |
| Linguagem e notebooks | Python, JupyterLab | Quarto ou Jupyter Book, nbgrader, marimo | Material didático, relatórios e avaliação | Não substituir conceitos de Python por “atalhos” de notebook |
| Manipulação de dados | Pandas, NumPy | Polars, DuckDB, PyArrow, Parquet | Análise exploratória e comparação de desempenho | Começar por Pandas; alternativas como comparação, não como obrigação |
| Bancos e SQL | PostgreSQL | DBeaver ou pgAdmin, SQLite (didático), modelagem com dbt Core | Modelagem relacional, SQL analítico e analytics engineering | dbt é mais útil depois de SQL básico consolidado |
| Qualidade e contratos de dados | Validações no ETL, testes com pytest | Pandera, Great Expectations | Pipeline ETL e projeto final | Começar com validações simples em Python antes de frameworks |
| Orquestração | Apache Airflow | Prefect ou Dagster (comparação conceitual), cron (motivação) | Engenharia de Dados e pipelines | Evitar operar dois orquestradores em produção na mesma oferta |
| Visualização e BI | Matplotlib | Seaborn, Plotly, Altair, Streamlit, Metabase ou Superset | Análise exploratória, comunicação e dashboards | Ensinar escolha de gráfico e leitura crítica antes da ferramenta |
| Estatística e inferência | NumPy, SciPy | statsmodels | Testes de hipótese, regressão e intervalos de confiança | Não reduzir estatística a “significância” automática |
| Machine Learning | Scikit-learn | XGBoost ou LightGBM, SHAP, Fairlearn, Yellowbrick | Modelagem, interpretabilidade, viés e avaliação | Priorizar validação, métricas e ética antes de modelos complexos |
| Experimentos e MLOps | Docker, GitHub Actions | MLflow, Optuna, FastAPI, Streamlit | Registro de experimentos, deploy e projeto final | Deploy é meio, não fim; evitar complexidade prematura |
| Nuvem e laboratório online | Docker Compose, plano de JupyterHub | GitHub Codespaces, Binder, Google Colab, Kaggle, nuvem para educação | Atividades assíncronas e ambiente online | Verificar custos, limites, privacidade e termos de uso; nunca usar dados reais |
| Ética, privacidade e governança | Dados fictícios, documentação | Model Cards, Datasheets for Datasets, checklist LGPD | Discussões transversais e projeto final | Ética deve ser avaliada em entregas, não apenas discutida em texto |

## 3. Sequência sugerida para um semestre

A proposta abaixo pressupõe encontros semanais e pode ser adaptada para 60 ou 90 horas. Cada bloco combina conceitos, prática guiada e exercício avaliativo.

| Semanas | Conceitos | Ferramentas principais | Alternativas e discussão |
| --- | --- | --- | --- |
| 1–2 | Ciclo de vida da Ciência de Dados, reprodutibilidade, versionamento, containers | Git/GitHub, Docker, JupyterLab, `uv` | `conda-lock`, DVC; por que não versionar dados no Git |
| 3–4 | Estatística descritiva, tipos de dados, limpeza e transformação | Python, Pandas, NumPy, Matplotlib | Polars e DuckDB; desempenho e legibilidade |
| 5–6 | Modelagem relacional, SQL, qualidade e linhagem | PostgreSQL, SQL parametrizado, Pandera | dbt Core, Great Expectations; normalização × modelagem dimensional |
| 7–8 | Análise exploratória, visualização e comunicação | Matplotlib, Seaborn/Plotly, Streamlit | Metabase/Superset; boas práticas de visualização |
| 9–10 | Probabilidade, inferência, regressão e classificação | SciPy, statsmodels, Scikit-learn | XGBoost/LightGBM; validação cruzada, métricas e overfitting |
| 11 | Interpretabilidade, viés e experimentos | SHAP, Fairlearn, MLflow | Optuna; limites éticos e sociais dos modelos |
| 12–13 | Pipelines, orquestração e deploy | Airflow, Docker, FastAPI/Streamlit | Prefect/Dagster; batch × streaming |
| 14–15 | Projeto integrador, testes e apresentação | GitHub Actions, pytest, documentação | Publicação de dashboard ou pacote; revisão por pares |

## 4. Stack mínima recomendada

Para uma disciplina com poucos recursos e uma equipe pequena, a stack mínima já é suficiente para um curso sólido:

- Git/GitHub + Docker + Python com `uv`;
- JupyterLab + Pandas/NumPy + Matplotlib;
- PostgreSQL + SQL parametrizado;
- Scikit-learn + statsmodels;
- Airflow para o módulo de Engenharia de Dados;
- pytest + GitHub Actions;
- Streamlit ou FastAPI para um projeto de deploy simples.

A partir dessa base, o professor pode adicionar **uma** ferramenta moderna por oferta (por exemplo, DuckDB em um semestre, dbt no seguinte) e comparar resultados com a abordagem anterior. Isso mantém o curso atualizado sem aumentar indefinidamente a complexidade do ambiente.

## 5. Ferramentas opcionais e cuidados

- **Serviços em nuvem para educação** (Colab, Kaggle, Codespaces, Binder, AWS Academy, Google Cloud e Azure para educação): úteis como complemento, mas sujeitos a cotas, mudanças de termos, disponibilidade e questionamentos de privacidade. Não devem ser o único ambiente do curso.
- **JupyterHub com DockerSpawner ou Kubernetes**: necessário para o ambiente online com ambientes individuais; o plano está em [`infraestrutura-online.md`](infraestrutura-online.md).
- **Ferramentas de BI e dashboards**: boas para comunicação, mas não substituem a compreensão de agregações, joins e qualidade dos dados.
- **Frameworks de Big Data** (Spark, Kafka): interessantes como panorama em Engenharia de Dados, porém geralmente desnecessários para turmas de graduação com conjuntos de dados pequenos; priorize conceitos de batch, streaming, partição e escalabilidade.
- **Ferramentas de IA generativa**: podem apoiar estudo e produtividade, mas exigem política explícita de uso, verificação de resultados e cuidado com dados sensíveis.

## 6. Relação com o DataLab

O DataLab já oferece a espinha dorsal para essa proposta: JupyterLab, PostgreSQL, Airflow, Docker, Git/GitHub, testes e CI, além do portal estático. As ferramentas sugeridas podem ser adicionadas gradualmente como:

- novos notebooks de comparação (Polars, DuckDB, Seaborn, Plotly, statsmodels);
- novas DAGs ou projetos de extensão (dbt, Pandera, MLflow, Streamlit);
- atividades optativas ou projetos finais;
- documentação de decisões e critérios de escolha.

Antes de incorporar qualquer ferramenta ao ambiente oficial, verifique licença, compatibilidade de versões, custo, impacto na segurança e disponibilidade de documentação oficial.

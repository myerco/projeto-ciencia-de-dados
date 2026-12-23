# Guia do professor

Este guia descreve como preparar, conduzir e avaliar o laboratório DataLab em aulas de graduação com até 30 acadêmicos. O ambiente local do repositório é de **usuário único no Jupyter**; para a turma toda simultaneamente, use o plano de [`infraestrutura-online.md`](infraestrutura-online.md).

## 1. Checklist antes da aula

1. Instale Docker Desktop/Engine com Compose v2 e Python 3.12+ (para o bootstrap).
2. Na raiz do projeto, gere o `.env`: `python scripts/bootstrap_env.py`.
3. Suba o ambiente: `docker compose up -d --build`.
4. Confirme que `airflow-init` encerrou com código 0 e os demais serviços estão saudáveis:
   ```bash
   docker compose ps -a
   ```
5. Valide a DAG (sem ativar o agendamento):
   ```bash
   docker compose exec airflow-scheduler airflow dags list-import-errors
   docker compose exec airflow-scheduler airflow dags list
   ```
   O primeiro comando deve responder `No data found`; o segundo deve listar `datalab_etl_pipeline`.
6. Execute a DAG uma vez para popular o banco dos alunos:
   ```bash
   docker compose exec airflow-scheduler airflow dags test datalab_etl_pipeline 2026-12-21
   ```
   (Qualquer data lógica válida funciona; o comando executa as tarefas em processo, sem ativar o agendamento.)
7. Confira os dados:
   ```bash
   docker compose exec students-db psql -U datalab -d datalab \
     -c "SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE approved) AS aprovados FROM academic.student_performance;"
   ```
   Resultado esperado com a base padrão: `total = 120`, `aprovados = 67`.
8. Abra o portal em <http://localhost:8000>, clique em **Abrir JupyterLab** e execute todas as células do notebook para confirmar o funcionamento antes da aula.

> **Privacidade:** as credenciais ficam no `.env`. Distribua o token do Jupyter apenas aos participantes da atividade e não o publique em repositórios, mensagens públicas ou capturas de tela.

## 2. Roteiro sugerido (4 encontros de 2 horas)

### Encontro 1 — Ambiente reproduzível e Engenharia de Dados

- Apresentar o problema: por que ambientes reproduzíveis importam em Ciência de Dados.
- Mostrar o portal (<http://localhost:8000>) como ponto de entrada e a arquitetura: containers independentes, dois PostgreSQLs, Airflow, Redis, JupyterLab e portal estático.
- Discutir o `compose.yaml`, variáveis de ambiente, volumes e portas em `127.0.0.1`.
- Abrir o Airflow, apresentar DAG, tarefas, dependências e logs.
- Disparar a DAG `datalab_etl_pipeline` e acompanhar `extract → transform → load → validate`.
- Exercício: executar a DAG duas vezes e comprovar que o total de linhas não muda (idempotência).

### Encontro 2 — Extração, qualidade e transformação de dados

- Ler `src/datalab/etl/extract.py`, `transform.py` e `load.py`.
- Discutir separação de responsabilidades, validação de esquema e regras de negócio.
- Mostrar os testes unitários e o teste de integração com PostgreSQL.
- Exercício: alterar a regra de aprovação (por exemplo, frequência mínima de 80%), atualizar os testes e reexecutar a DAG.
- Exercício: introduzir uma linha inválida no CSV e observar o tratamento de erro na transformação.

### Encontro 3 — Análise exploratória e visualização

- Abrir `notebooks/01_ciencia_de_dados_com_dados_ficticios.ipynb`.
- Percorrer a leitura do CSV, as validações, as estatísticas descritivas e os gráficos.
- Discutir boas práticas: dados fictícios, semente fixa, comunicação visual, interpretação crítica.
- Exercício: comparar a taxa de aprovação entre os semestres e por curso; criar um novo gráfico.
- Exercício: consultar o banco dos alunos com SQL parametrizado (seção 3 do notebook).

### Encontro 4 — Modelagem e projeto

- Discutir o modelo de regressão logística, acurácia, matriz de confusão e limitações.
- Debate ético: por que um modelo treinado com dados fictícios não deve orientar decisões reais sobre estudantes.
- Exercício: trocar o modelo por árvore de decisão e comparar os resultados.
- Apresentar o plano de nuvem/JupyterHub e os requisitos de segurança.
- Projeto final: pequeno pipeline ou análise reproduzível com dados fictícios, testes e documentação.

## 3. Operação do laboratório

### Comandos do dia a dia

```bash
# Subir e verificar
docker compose up -d
docker compose ps

# Logs
docker compose logs -f airflow-scheduler
docker compose logs -f airflow-worker
docker compose logs -f jupyter
docker compose logs -f portal

# Disparar a DAG manualmente (requer DAG despausada)
docker compose exec airflow-scheduler airflow dags unpause datalab_etl_pipeline
docker compose exec airflow-scheduler airflow dags trigger datalab_etl_pipeline
docker compose exec airflow-scheduler airflow dags list-runs datalab_etl_pipeline --limit 5

# Pausar o agendamento diário
docker compose exec airflow-scheduler airflow dags pause datalab_etl_pipeline
```

Também é possível ativar, pausar e disparar a DAG pela interface do Airflow em <http://localhost:8080>.

### Verificação de idempotência

```bash
docker compose exec students-db psql -U datalab -d datalab \
  -c "SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE approved) AS aprovados, ROUND(AVG(final_score), 2) AS media FROM academic.student_performance;"
```

Repita o disparo da DAG e a consulta: os totais devem permanecer iguais. A carga usa `INSERT ... ON CONFLICT (student_code, semester) DO UPDATE`, portanto atualiza registros existentes em vez de duplicá-los.

### Reinicialização e limpeza

```bash
# Parar mantendo volumes e dados
docker compose down

# Subir novamente (os dados persistidos são mantidos)
docker compose up -d --build

# Reiniciar do zero (APAGA volumes e dados dos dois bancos)
docker compose down -v
docker compose up -d --build
```

Use `down -v` apenas entre ofertas da disciplina ou quando quiser restaurar o estado inicial.

### Como adicionar conteúdo

- **Nova DAG**: crie um arquivo em `dags/`. O `airflow-dag-processor` a detecta automaticamente. Prefira importar a lógica de `src/datalab` e mantenha as DAGs curtas.
- **Nova biblioteca Python no Airflow**: adicione a versão fixada em `infrastructure/airflow/requirements.txt`, respeitando as constraints oficiais, e reconstrua a imagem (`docker compose build airflow-worker` e `docker compose up -d`).
- **Nova biblioteca no Jupyter**: adicione a versão fixada em `infrastructure/jupyter/requirements.txt` e reconstrua a imagem do Jupyter (`docker compose build jupyter` e `docker compose up -d jupyter`).
- **Novo notebook**: salve em `notebooks/`; o diretório é montado em `/home/jovyan/work/notebooks`.
- **Novos dados fictícios**: altere `scripts/generate_sample_data.py` e execute `python scripts/generate_sample_data.py`. Atualize os testes se mudar o esquema ou as regras.
- **Nova consulta SQL**: adicione em `sql/queries/` e, se for reutilizada, implemente uma função parametrizada em `src/datalab/queries.py`.

## 4. Avaliação

Sugestões de critérios para atividades práticas:

| Critério | Peso sugerido | Evidências |
| --- | --- | --- |
| Ambiente reproduzível | 20% | `docker compose up -d --build` funciona; `.env` não versionado; DAG executa |
| Qualidade e testes | 25% | Testes unitários e de integração passam; tratamento de erros; dados validados |
| Pipeline idempotente | 15% | Reexecução não duplica dados; SQL parametrizado |
| Análise e visualização | 20% | Notebook executável, gráficos claros, interpretação correta e ética |
| Documentação e segurança | 20% | README/documentação em português; nenhum segredo ou dado pessoal real; limitações explicadas |

Oriente os estudantes a **não** usar dados pessoais reais de colegas, familiares ou de bases institucionais. Todos os exemplos devem permanecer fictícios e anonimizados.

## 5. Limitações e uso responsável

- O JupyterLab do Compose é um servidor único com um token; **não** é adequado para uso simultâneo por vários acadêmicos. Para aulas online, é obrigatório o JupyterHub com ambientes individuais.
- O Airflow é uma ferramenta administrativa. Não o exponha diretamente na internet.
- O ambiente local usa HTTP sem TLS e não possui autenticação centralizada.
- A configuração do Compose segue o guia oficial do Airflow para desenvolvimento local e não oferece garantias de segurança para produção.

Consulte [`seguranca.md`](seguranca.md) e [`infraestrutura-online.md`](infraestrutura-online.md) antes de qualquer implantação em nuvem.

## 6. Validação realizada neste repositório

Durante a construção do projeto, o seguinte roteiro foi executado com Docker Desktop 29.9.3 e Docker Compose v5.7.0:

- build das imagens `datalab/airflow:3.4.1` e `datalab/jupyter:2026-12-15`;
- `docker compose up -d --wait` com todos os serviços saudáveis e `airflow-init` encerrando com código 0;
- `airflow dags list` exibindo `datalab_etl_pipeline` e `airflow dags list-import-errors` sem erros;
- execução da DAG via `airflow dags test` e via `airflow dags trigger` (Celery worker), incluindo a execução agendada diária;
- tabela `academic.student_performance` com 120 registros, 67 aprovados e média final 63,07, mantendo 120 registros após várias execuções;
- acesso ao JupyterLab com token e execução do notebook dentro do container `jupyter`, com uso do banco dos alunos;
- portal servido em `127.0.0.1:8000`, com cabeçalhos de segurança, sem erros de console e sem requisições externas; auditoria Lighthouse com pontuação 100 em acessibilidade, boas práticas e SEO;
- testes unitários, testes de integração com PostgreSQL, testes estáticos do portal e execução do notebook via `nbclient`.

Consulte o README para os comandos de teste.

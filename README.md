# DataLab — Laboratório de Ciência de Dados

Ambiente acadêmico reproduzível para o ensino de **Ciência de Dados** e **Engenharia de Dados** em cursos de graduação. O projeto sobe, com um único `docker compose up`, um Airflow com PostgreSQL de metadados próprio, um PostgreSQL separado para os dados dos alunos, um Redis interno, um JupyterLab com as principais bibliotecas Python da área, um pgAdmin com contas de professor e aluno e um portal estático que reúne os links das ferramentas.

Os exemplos usam **dados acadêmicos fictícios e anonimizados** (códigos como `EST-0001`). Nenhum dado pessoal real de estudante deve ser inserido neste ambiente.

## O que está incluído

- **Apache Airflow 3.4.1** (CeleryExecutor) com DAG didática `datalab_etl_pipeline` usando a TaskFlow API.
- **Dois PostgreSQLs independentes**: metadados do Airflow e dados dos alunos (containers, volumes e credenciais distintos).
- **Papéis PostgreSQL com privilégio mínimo**: `datalab` (serviço/ETL), `datalab_admin` (professor, com `CREATEDB`) e `datalab_student` (aluno: lê `academic` e cria tabelas apenas no schema `sandbox`).
- **pgAdmin 9.20** (`http://localhost:5050`) com conta administrativa do professor e conta não administrativa do aluno; a conta do aluno vê somente a conexão “DataLab — Aluno”.
- **JupyterLab** com Python 3.14, Pandas, NumPy, Matplotlib, Scikit-learn, SciPy e Psycopg, conectado ao banco como `datalab_student`.
- **Portal estático** (`http://localhost:8000`) com página inicial, cartões de acesso às ferramentas, trilha sugerida e links para a documentação, inspirado na estética do [CafeGeek](https://cafegeek.eti.br/).
- **Pacote Python `datalab`** com ETL separado em extração, transformação e carga idempotente, SQL parametrizado e configuração por variáveis de ambiente.
- **Notebook funcional** com análise exploratória, visualizações, classificação com regressão logística e consulta ao PostgreSQL.
- **Testes automatizados** (unitários, integração com PostgreSQL real e execução do notebook) e workflow de **GitHub Actions**.
- **Documentação em português** para professores, alunos e administradores.

## Arquitetura

```mermaid
flowchart LR
    subgraph Host["Máquina local (portas apenas em 127.0.0.1)"]
        U[Professor / Aluno]
    end

    subgraph Compose["Docker Compose — projeto datalab"]
        API["airflow-apiserver :8080"]
        SCH["airflow-scheduler"]
        DAGP["airflow-dag-processor"]
        WRK["airflow-worker"]
        TRG["airflow-triggerer"]
        INIT["airflow-init (executa e encerra)"]
        AFDB[("airflow-db\nPostgreSQL de metadados")]
        REDIS[("redis\nbroker interno")]
        SDB[("students-db\nPostgreSQL dos alunos :5432")]
        JUP["jupyter\nJupyterLab :8888\n(conecta como datalab_student)"]
        PGADM["pgadmin\npgAdmin :5050\n(professor e aluno)"]
        PORTAL["portal\nPágina inicial :8000"]
    end

    U -->|"http://localhost:8000"| PORTAL
    U -->|"http://localhost:5050"| PGADM
    U -->|"http://localhost:8080"| API
    U -->|"http://localhost:8888"| JUP
    U -.->|"opcional: localhost:5433"| SDB

    API --> AFDB
    SCH --> AFDB
    DAGP --> AFDB
    WRK --> AFDB
    TRG --> AFDB
    SCH --> REDIS
    WRK --> REDIS
    WRK -->|"ETL: UPSERT parametrizado (datalab)"| SDB
    JUP -->|"SELECT em academic + sandbox"| SDB
    PGADM -->|"login próprio: admin ou aluno"| SDB
```

- O **banco de metadados do Airflow** (`airflow-db`) não é exposto no host e não é acessado pelo código didático.
- O **banco dos alunos** (`students-db`) é acessado pelo worker do Airflow (conta de serviço `datalab`), pelo JupyterLab (como `datalab_student`) e pelo pgAdmin (contas `datalab_admin` e `datalab_student`); opcionalmente, fica disponível no host em `127.0.0.1:5433` para scripts e ferramentas de banco.
- O **JupyterLab local é de usuário único**. Ele serve para desenvolvimento e aulas presenciais/locais; **não** deve ser compartilhado por vários acadêmicos simultaneamente. O plano para o ambiente online com até 30 acadêmicos está em [`docs/infraestrutura-online.md`](docs/infraestrutura-online.md).
- O **pgAdmin** é uma interface visual para o banco dos alunos. O professor entra como administrador do pgAdmin e vê as conexões Admin e Aluno; o aluno entra como usuário não administrativo e vê apenas a conexão Aluno. O pgAdmin não acessa o banco de metadados do Airflow.
- O **portal** (`portal/`) é uma página estática servida por Nginx, sem segredos e sem CDNs externos. Ele apenas reúne links para os serviços locais; não faz proxy nem expõe o Airflow, o JupyterLab ou os bancos.

Mais detalhes em [`docs/arquitetura.md`](docs/arquitetura.md).

## Pré-requisitos

- Docker Engine ou Docker Desktop com Docker Compose v2 (`docker compose version`).
- Python 3.12 ou superior no host (apenas para executar `scripts/bootstrap_env.py`, os testes e o ETL fora dos containers). O ambiente Docker não depende do Python do host.
- Recomendado: 8 GB de RAM disponíveis para o Docker e 10 GB de espaço em disco livre.
- Portas locais livres: `8000` (portal), `5050` (pgAdmin), `8080` (Airflow), `8888` (JupyterLab) e `5433` (PostgreSQL dos alunos). Todas podem ser alteradas no `.env`.

## Início rápido

### 1. Clonar o repositório

```bash
git clone https://github.com/myerco/projeto-ciencia-de-dados.git datalab
cd datalab
```

### 2. Gerar o arquivo `.env` com segredos aleatórios

```bash
python scripts/bootstrap_env.py
```

No Windows, se o comando `python` não estiver disponível, use `py scripts/bootstrap_env.py`.

O script lê `.env.example`, gera senhas, chave Fernet, segredo JWT, token do Jupyter, credenciais dos papéis do banco e contas do pgAdmin, grava tudo em `.env`, cria os diretórios de trabalho e gera a configuração local do pgAdmin em `config/pgadmin/` (`servers.json` e `pgpass`, ambos ignorados pelo Git). O `.env` **nunca deve ser versionado**.

- Se o `.env` já existir no seu ambiente local, pule esta etapa.
- Para atualizar um `.env` antigo adicionando apenas as variáveis novas, sem trocar as senhas já usadas pelos volumes: `python scripts/bootstrap_env.py --update`.
- Para sobrescrever um `.env` existente e rotacionar todas as credenciais, use `--force` (os volumes antigos precisarão ser recriados com `docker compose down -v`, pois os bancos mantêm as senhas antigas).

### 3. Subir o ambiente

```bash
docker compose up -d --build
```

A primeira execução baixa as imagens oficiais e instala as dependências fixadas; pode levar alguns minutos. Acompanhe a inicialização com:

```bash
docker compose ps -a
docker compose logs -f airflow-init
```

Aguarde até que `airflow-init` tenha encerrado com código `0` e os demais serviços estejam `healthy` (ou `running`, no caso do worker/triggerer durante a inicialização). O serviço `airflow-init` é executado uma vez para migrar o banco de metadados e criar o usuário administrador.

### 4. Obter as credenciais locais

As credenciais ficam somente no arquivo `.env`:

```powershell
# PowerShell
Select-String -Path .env -Pattern '^(AIRFLOW_ADMIN_USER|AIRFLOW_ADMIN_PASSWORD|JUPYTER_TOKEN|PGADMIN_DEFAULT_EMAIL|PGADMIN_DEFAULT_PASSWORD|PGADMIN_STUDENT_EMAIL|PGADMIN_STUDENT_PASSWORD|DATALAB_ADMIN_DB_USER|DATALAB_ADMIN_DB_PASSWORD|DATALAB_STUDENT_DB_USER|DATALAB_STUDENT_DB_PASSWORD)='
```

```bash
# Bash
grep -E '^(AIRFLOW_ADMIN_USER|AIRFLOW_ADMIN_PASSWORD|JUPYTER_TOKEN|PGADMIN_DEFAULT_EMAIL|PGADMIN_DEFAULT_PASSWORD|PGADMIN_STUDENT_EMAIL|PGADMIN_STUDENT_PASSWORD|DATALAB_ADMIN_DB_USER|DATALAB_ADMIN_DB_PASSWORD|DATALAB_STUDENT_DB_USER|DATALAB_STUDENT_DB_PASSWORD)=' .env
```

### 5. Acessar os serviços

| Serviço | URL | Credenciais |
| --- | --- | --- |
| **Portal (página inicial)** | <http://localhost:8000> | Sem login (apenas loopback); não contém segredos |
| Airflow | <http://localhost:8080> | `AIRFLOW_ADMIN_USER` / `AIRFLOW_ADMIN_PASSWORD` do `.env` |
| JupyterLab | <http://localhost:8888/lab> | token `JUPYTER_TOKEN` do `.env` (use `http://localhost:8888/lab?token=<TOKEN>`) |
| pgAdmin — professor | <http://localhost:5050> | `PGADMIN_DEFAULT_EMAIL` / `PGADMIN_DEFAULT_PASSWORD`; conexões “DataLab — Admin” e “DataLab — Aluno” |
| pgAdmin — aluno | <http://localhost:5050> | `PGADMIN_STUDENT_EMAIL` / `PGADMIN_STUDENT_PASSWORD`; vê somente a conexão “DataLab — Aluno” |
| PostgreSQL dos alunos | `localhost:5433` | banco `DATALAB_DB_NAME`; usuários e senhas conforme a tabela de papéis abaixo |

**Papéis no PostgreSQL dos alunos:**

| Papel | Variáveis no `.env` | Permissões |
| --- | --- | --- |
| `datalab` | `DATALAB_DB_USER` / `DATALAB_DB_PASSWORD` | Conta de serviço do ETL/Airflow; dona do schema `academic`. Não é usada por pessoas no pgAdmin. |
| `datalab_admin` | `DATALAB_ADMIN_DB_USER` / `DATALAB_ADMIN_DB_PASSWORD` | Professor: `CREATEDB`, leitura/escrita em `academic` e leitura do `sandbox`. |
| `datalab_student` | `DATALAB_STUDENT_DB_USER` / `DATALAB_STUDENT_DB_PASSWORD` | Aluno: `SELECT` em `academic` (somente leitura) e criação/uso de tabelas no schema `sandbox`. Sem `CREATEDB`. |

O JupyterLab conecta como `datalab_student`; portanto, os notebooks conseguem ler `academic.student_performance` e criar tabelas em `sandbox`, mas não alterar os dados acadêmicos. As contas e permissões são provisionadas automaticamente pelos serviços `students-db-roles` e `pgadmin-users` a cada `docker compose up`.

As senhas do pgAdmin também são sincronizadas com o `.env` pelo `pgadmin-users`, e as duas contas são desbloqueadas a cada execução desse serviço. Se você alterar `PGADMIN_DEFAULT_PASSWORD` ou `PGADMIN_STUDENT_PASSWORD` no `.env`, aplique com:

```bash
docker compose up -d --force-recreate pgadmin pgadmin-users
```

Se uma conta aparecer como bloqueada após tentativas incorretas, o mesmo comando a desbloqueia (o serviço é idempotente).

O portal em <http://localhost:8000> é o ponto de entrada recomendado para os alunos: reúne os links do JupyterLab, do Airflow, do pgAdmin, do notebook principal, do banco dos alunos, da documentação e do repositório, além de uma trilha sugerida com os comandos iniciais. Os links usam as portas padrão; se você alterar `JUPYTER_PORT`, `PGADMIN_PORT`, `AIRFLOW_PORT` ou `PORTAL_PORT` no `.env`, ajuste os links em `portal/index.html`.

### 6. Executar o pipeline ETL no Airflow

1. Abra o Airflow em <http://localhost:8080> e faça login.
2. Localize a DAG `datalab_etl_pipeline`.
3. Ative a DAG (chave ao lado do nome) e clique em **Trigger** para executar imediatamente.
4. Acompanhe as tarefas `extract` → `transform` → `load` → `validate` na visão de grade e consulte os logs.

A DAG também está agendada para execução diária (`@daily`), sem `catchup` e com no máximo uma execução ativa por vez. Executá-la várias vezes é seguro: a carga usa `UPSERT` pela chave `(student_code, semester)`.

Alternativamente, pelo terminal:

```bash
# Ativar a DAG (despausar) e disparar uma execução manual
docker compose exec airflow-scheduler airflow dags unpause datalab_etl_pipeline
docker compose exec airflow-scheduler airflow dags trigger datalab_etl_pipeline

# Acompanhar as execuções
docker compose exec airflow-scheduler airflow dags list-runs datalab_etl_pipeline --limit 5
```

> Ao despausar a DAG, o agendamento diário também passa a valer. Se quiser apenas uma execução manual, pause-a novamente depois (`airflow dags pause datalab_etl_pipeline`).

### 7. Abrir o notebook

No JupyterLab, abra `notebooks/01_ciencia_de_dados_com_dados_ficticios.ipynb` e execute as células em ordem (`Run` → `Run All Cells`). O notebook:

- lê a base fictícia `data/raw/student_performance.csv`;
- valida a qualidade dos dados e calcula indicadores por curso e semestre;
- gera gráficos de taxa de aprovação e distribuição de notas;
- treina uma regressão logística para estimar aprovação;
- consulta a tabela `academic.student_performance` no PostgreSQL dos alunos.

Se o ETL ainda não tiver sido executado, a seção de banco do notebook apenas exibe um aviso; as demais seções continuam funcionando.

### 8. Conferir os dados no banco dos alunos

```bash
docker compose exec students-db psql -U datalab -d datalab \
  -c "SELECT course, COUNT(*) AS registros, ROUND(AVG(final_score), 1) AS media FROM academic.student_performance GROUP BY course ORDER BY course;"
```

## Serviços e portas

| Serviço | Imagem / build | Porta no host | Observação |
| --- | --- | --- | --- |
| `airflow-apiserver` | build `datalab/airflow:3.4.1` | `127.0.0.1:8080` | Interface web e API REST |
| `airflow-scheduler`, `airflow-dag-processor`, `airflow-worker`, `airflow-triggerer` | mesma imagem do Airflow | — | Componentes internos |
| `airflow-init` | mesma imagem do Airflow | — | Inicialização única; encerra ao concluir |
| `airflow-db` | `postgres:16.16-bookworm` | — | Metadados do Airflow (rede interna) |
| `redis` | `redis:7.2-bookworm` | — | Broker do Celery (rede interna) |
| `students-db` | `postgres:16.16-bookworm` | `127.0.0.1:5433` | Dados dos alunos |
| `students-db-roles` | build `datalab/airflow:3.4.1` | — | Serviço one-shot: cria/atualiza papéis, schema `sandbox` e grants |
| `jupyter` | build `datalab/jupyter:2026-12-15` | `127.0.0.1:8888` | JupyterLab local (usuário único), conectado como `datalab_student` |
| `pgadmin` | `dpage/pgadmin4:9.20` | `127.0.0.1:5050` | Interface visual do PostgreSQL dos alunos (professor e aluno) |
| `pgadmin-users` | `dpage/pgadmin4:9.20` | — | Serviço one-shot: sincroniza contas/senhas do pgAdmin com o `.env`, desbloqueia as contas e ajusta a conexão do aluno |
| `portal` | `nginx:1.30.9-alpine` | `127.0.0.1:8000` | Página inicial estática (sem segredos) |

Todas as portas publicadas usam o loopback `127.0.0.1`, ou seja, não ficam acessíveis diretamente por outras máquinas da rede. Isso é adequado para o uso local, mas **não substitui** autenticação, proxy reverso, TLS e isolamento por usuário no ambiente online.

## Estrutura do repositório

```text
.
├── .env.example                  # Modelo de configuração (sem segredos reais)
├── .github/workflows/ci.yml      # Integração contínua (lint, testes, integração)
├── compose.yaml                  # Infraestrutura local com Docker Compose
├── config/
│   ├── airflow/                  # Configuração gerada do Airflow (ignorada pelo Git)
│   └── pgadmin/                  # servers.json e pgpass gerados pelo bootstrap (ignorados)
├── dags/                         # DAGs do Airflow
├── data/                         # Dados fictícios (raw) e saídas (processed)
├── docs/                         # Documentação em português
├── infrastructure/
│   ├── airflow/                  # Dockerfile e dependências do Airflow
│   ├── jupyter/                  # Dockerfile e dependências do JupyterLab
│   └── portal/                   # Configuração do Nginx do portal
├── notebooks/                    # Notebooks didáticos
├── portal/                       # Página inicial estática (HTML, CSS, JS e SVGs próprios)
├── scripts/                      # Bootstrap, provisão de papéis/pgAdmin, dados fictícios e ETL
├── sql/
│   ├── init/                     # Scripts executados na criação do banco dos alunos
│   └── queries/                  # Consultas SQL de exemplo
├── src/datalab/                  # Pacote Python didático compartilhado
└── tests/                        # Testes unitários, de integração e do notebook
```

## Comandos úteis

```bash
# Status e logs
docker compose ps -a
docker compose logs -f airflow-scheduler
docker compose logs -f airflow-worker
docker compose logs -f jupyter
docker compose logs -f portal
docker compose logs -f pgadmin

# Atualizar um .env antigo com as variáveis novas, preservando as senhas atuais
python scripts/bootstrap_env.py --update

# Reaplicar papéis, grants e contas do pgAdmin sem apagar dados
docker compose up -d students-db-roles pgadmin pgadmin-users

# Após alterar senhas do pgAdmin no .env (ou para desbloquear contas)
docker compose up -d --force-recreate pgadmin pgadmin-users

# Parar sem apagar dados
docker compose down

# Reiniciar um serviço
docker compose restart jupyter

# Reconstruir imagens após alterar Dockerfiles ou requirements
docker compose build --pull
docker compose up -d

# Ver o estado das DAGs e erros de importação (Airflow 3)
docker compose exec airflow-scheduler airflow dags list
docker compose exec airflow-scheduler airflow dags list-import-errors

# Executar a DAG e acompanhar as execuções
docker compose exec airflow-scheduler airflow dags unpause datalab_etl_pipeline
docker compose exec airflow-scheduler airflow dags trigger datalab_etl_pipeline
docker compose exec airflow-scheduler airflow dags list-runs datalab_etl_pipeline --limit 5

# Executar o ETL a partir do host (requer dependências de desenvolvimento)
python -m pip install -r requirements-dev.txt
python scripts/run_etl.py

# Regerar a base fictícia (mesma semente => mesmos dados)
python scripts/generate_sample_data.py

# Apagar containers E volumes (perde os dados persistidos!)
docker compose down -v
```

> **Atenção:** `docker compose down -v` remove os volumes `airflow-db-data`, `students-db-data` e `pgadmin-data`. Use apenas quando quiser reinicializar o laboratório do zero.

## Testes e qualidade

```bash
# Criar ambiente virtual e instalar dependências de desenvolvimento
python -m venv .venv
# Windows: .venv\Scripts\activate    |    Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements-dev.txt

# Lint e formatação
ruff check .
ruff format --check .

# Testes unitários (não exigem banco nem Airflow)
pytest -m "not integration and not notebook"

# Testes de integração + notebook (com o students-db em execução e variáveis DATALAB_DB_* definidas)
pytest -m "integration or notebook"
```

O workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) executa:

- **quality**: instalação das dependências, Ruff, testes unitários, geração do `.env`/configuração do pgAdmin e validação do `compose.yaml` com `docker compose config`;
- **integration**: PostgreSQL 16.16 como serviço, provisionamento dos papéis, execução do ETL duas vezes (idempotência), testes de integração (incluindo permissões de admin/aluno), execução do notebook com `nbclient` usando o papel de aluno.

A validação completa com o Docker Compose (build das imagens, inicialização do Airflow, execução da DAG, acesso ao JupyterLab, ao pgAdmin e ao portal) é feita localmente e está descrita em [`docs/professor.md`](docs/professor.md). O CI não sobe o Airflow completo para manter o tempo de execução e o consumo de recursos adequados ao GitHub Actions. O portal possui testes estáticos em `tests/test_portal.py` (links, assets locais, CSP, ausência de segredos e configuração do Nginx).

## Versões fixadas

| Tecnologia | Versão | Onde é fixada |
| --- | --- | --- |
| Apache Airflow | `3.4.1` (imagem `3.4.1-python3.12`) | `compose.yaml`, `infrastructure/airflow/Dockerfile` |
| PostgreSQL | `16.16-bookworm` | `compose.yaml` |
| Redis | `7.2-bookworm` | `compose.yaml` |
| Jupyter Docker Stacks (`scipy-notebook`) | `2026-12-15` | `infrastructure/jupyter/Dockerfile` |
| Nginx (portal estático) | `1.30.9-alpine` | `compose.yaml` |
| pgAdmin | `9.20` (`dpage/pgadmin4:9.20`) | `compose.yaml` |
| Pandas | `3.1.2` | `infrastructure/*/requirements.txt`, `requirements-dev.txt` |
| NumPy | `2.5.5` | `infrastructure/*/requirements.txt`, `requirements-dev.txt` |
| Matplotlib | `3.11.2` | `infrastructure/jupyter/requirements.txt`, `requirements-dev.txt` |
| Scikit-learn | `1.10.0` | `infrastructure/jupyter/requirements.txt`, `requirements-dev.txt` |
| Psycopg | `3.3.9` (Airflow) / `3.3.10` (Jupyter e host) | `infrastructure/*/requirements.txt` |
| Ruff / Pytest / nbclient | `0.17.8` / `9.2.0` / `0.11.0` | `requirements-dev.txt` |

As versões do Airflow e das bibliotecas do ETL foram alinhadas às [constraints oficiais do Airflow 3.4.1 para Python 3.12](https://raw.githubusercontent.com/apache/airflow/constraints-3.4.1/constraints-3.12.txt). As imagens do Jupyter Docker Stacks são fixadas por data, conforme a recomendação oficial de versionamento.

## Documentação

- [`docs/arquitetura.md`](docs/arquitetura.md) — componentes, fluxo de dados e decisões arquiteturais.
- [`docs/configuracao.md`](docs/configuracao.md) — variáveis de ambiente, portas, permissões e rotação de segredos.
- [`docs/professor.md`](docs/professor.md) — roteiro de aula, operação do laboratório e avaliação.
- [`docs/aluno.md`](docs/aluno.md) — guia de acesso, uso do JupyterLab, banco de dados e exercícios.
- [`docs/seguranca.md`](docs/seguranca.md) — cuidados locais, limitações e checklist para o ambiente online.
- [`docs/ferramentas.md`](docs/ferramentas.md) — ferramentas complementares e sequência sugerida para a disciplina.
- [`docs/infraestrutura-online.md`](docs/infraestrutura-online.md) — arquitetura proposta para até 30 acadêmicos com JupyterHub.
- [`data/README.md`](data/README.md) — dicionário dos dados fictícios.

## Limitações conhecidas

- O `compose.yaml` é destinado a **desenvolvimento e uso local**. O próprio guia oficial do Airflow alerta que essa configuração não oferece garantias de segurança para produção.
- O JupyterLab local é um único servidor com um único token; não oferece isolamento entre acadêmicos. Para a turma online, é obrigatório usar JupyterHub com ambientes individuais (DockerSpawner ou Kubernetes), conforme [`docs/infraestrutura-online.md`](docs/infraestrutura-online.md).
- O portal é uma página estática sem autenticação, publicada apenas em `127.0.0.1`; no ambiente online, ele deve ficar atrás do proxy autenticado do JupyterHub ou ser publicado como página institucional sem links administrativos.
- O pgAdmin local também escuta apenas em `127.0.0.1`. O professor tem conta administrativa e o aluno uma conta não administrativa com a conexão “DataLab — Aluno”; no ambiente local de usuário único, os papéis ensinam e evitam acidentes, mas não protegem contra o dono da máquina. No ambiente online, o pgAdmin administrativo deve ficar restrito ao professor/proxy autenticado.
- O Airflow, o pgAdmin e o JupyterLab não são publicados na internet por este projeto.
- O modelo de classificação do notebook é estritamente didático e não deve orientar decisões reais sobre estudantes.

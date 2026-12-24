# Arquitetura do DataLab

## Visão geral

O DataLab é composto por containers independentes orquestrados pelo Docker Compose (`compose.yaml`), todos na mesma rede interna criada pelo projeto (`datalab_default`). Apenas cinco portas são publicadas no host, sempre no endereço de loopback `127.0.0.1`:

- `8000` — portal estático (página inicial com links das ferramentas);
- `5050` — pgAdmin (interface visual do banco dos alunos, com contas de professor e aluno);
- `8080` — interface web/API do Airflow;
- `8888` — JupyterLab local;
- `5433` — PostgreSQL de dados dos alunos (opcional, para scripts e ferramentas no host).

```mermaid
flowchart TB
    subgraph Host["Host local"]
        Browser["Navegador / ferramentas de banco"]
    end

    subgraph Net["Rede interna do Docker Compose"]
        subgraph Airflow["Stack Airflow 3.4.1 (CeleryExecutor)"]
            API["airflow-apiserver"]
            SCH["airflow-scheduler"]
            DAGP["airflow-dag-processor"]
            WRK["airflow-worker"]
            TRG["airflow-triggerer"]
            INIT["airflow-init"]
        end
        REDIS["redis:7.2-bookworm"]
        AFDB["airflow-db\npostgres:16.16-bookworm\n(metadados)"]
        SDB["students-db\npostgres:16.16-bookworm\n(dados dos alunos)"]
        JUP["jupyter\ndatalab/jupyter:2026-12-15\n(conecta como datalab_student)"]
        PGADM["pgadmin\ndpage/pgadmin4:9.20\n(professor e aluno)"]
        ROLES["students-db-roles\n(one-shot: papéis e grants)"]
        PORTAL["portal\nnginx:1.30.9-alpine\n(página inicial estática)"]
    end

    Browser -->|"127.0.0.1:8000"| PORTAL
    Browser -->|"127.0.0.1:5050"| PGADM
    Browser -->|"127.0.0.1:8080"| API
    Browser -->|"127.0.0.1:8888"| JUP
    Browser -.->|"127.0.0.1:5433"| SDB

    API --> AFDB
    SCH --> AFDB
    DAGP --> AFDB
    WRK --> AFDB
    TRG --> AFDB
    INIT --> AFDB
    SCH --> REDIS
    WRK --> REDIS
    WRK -->|"ETL (datalab)"| SDB
    JUP -->|"SELECT academic + sandbox (datalab_student)"| SDB
    PGADM -->|"admin ou aluno"| SDB
    ROLES -->|"papéis, sandbox e grants"| SDB
```

## Componentes

### Airflow 3.4.1

A imagem é construída em `infrastructure/airflow/Dockerfile` a partir de `apache/airflow:3.4.1-python3.12` e recebe apenas as dependências do ETL (`numpy`, `pandas`, `psycopg[binary]`), instaladas com as constraints oficiais do Airflow 3.4.1 para Python 3.12. O executor é o `CeleryExecutor`, com Redis como broker e o PostgreSQL de metadados como backend de resultados.

Serviços:

| Serviço | Comando | Função |
| --- | --- | --- |
| `airflow-apiserver` | `api-server` | Interface web e API REST na porta 8080 |
| `airflow-scheduler` | `scheduler` | Agenda e dispara execuções |
| `airflow-dag-processor` | `dag-processor` | Lê e interpreta os arquivos de `dags/` |
| `airflow-worker` | `celery worker` | Executa as tarefas (por isso acessa o banco dos alunos) |
| `airflow-triggerer` | `triggerer` | Suporta tarefas adiáveis |
| `airflow-init` | script de inicialização | Migra o banco de metadados, cria o admin, gera `airflow.cfg` e ajusta permissões; encerra em seguida |

As configurações são passadas por variáveis de ambiente (`AIRFLOW__*`), sem editar a imagem oficial. O carregamento de DAGs de exemplo está desativado (`AIRFLOW__CORE__LOAD_EXAMPLES=false`) para reduzir ruído e consumo de recursos. As DAGs nascem pausadas (`DAGS_ARE_PAUSED_AT_CREATION=true`) e precisam ser ativadas pelo professor.

O código compartilhado fica em `src/datalab` e é montado como somente leitura em `/opt/datalab`; `PYTHONPATH=/opt/datalab` permite que as DAGs importem `datalab` sem reinstalar a imagem a cada alteração de código. Os dados fictícios são montados como somente leitura em `/opt/airflow/data` (variável `DATALAB_DATA_DIR=/opt/airflow/data`).

### PostgreSQL de metadados do Airflow (`airflow-db`)

- Imagem `postgres:16.16-bookworm`.
- Volume nomeado `airflow-db-data`.
- Credenciais: `AIRFLOW_DB_USER`, `AIRFLOW_DB_PASSWORD`, `AIRFLOW_DB_NAME`.
- **Não publica porta no host**; só é acessível pelos containers do Airflow na rede interna.
- Armazena metadados do Airflow (DAG runs, task instances, conexões, variáveis, usuários etc.). Não é usado pelo código didático.

### Redis (`redis`)

- Imagem `redis:7.2-bookworm`, fixada conforme a configuração oficial do Airflow 3.4.1 (a linha 7.2 é a última sob licença BSD usada pelo guia oficial).
- Broker de mensagens do Celery; sem porta publicada no host e sem volume persistente (as mensagens são transitórias).
- Healthcheck com `redis-cli ping`.

### PostgreSQL de dados dos alunos (`students-db`)

- Imagem `postgres:16.16-bookworm`.
- Volume nomeado `students-db-data`.
- Conta de serviço/ETL: `DATALAB_DB_USER` / `DATALAB_DB_PASSWORD` (padrão `datalab`), dona do banco `datalab` e do schema `academic`.
- Porta `127.0.0.1:${DATALAB_DB_HOST_PORT:-5433}:5432` para uso opcional no host.
- Na primeira criação do volume, o script `sql/init/01_create_schema.sql` cria o schema `academic`.
- A tabela `academic.student_performance` é criada de forma idempotente pela etapa de carga (`src/datalab/etl/load.py`), que também aplica os `UPSERT`s.

### Papéis e permissões (`students-db-roles`)

O serviço one-shot `students-db-roles` executa `scripts/provision_db_roles.py` usando a imagem do Airflow (que já contém Psycopg) após o `students-db` ficar saudável. Ele é idempotente e roda a cada `docker compose up`, atualizando senhas, atributos, schema e grants sem recriar o volume:

| Papel | Uso | Permissões |
| --- | --- | --- |
| `datalab` (`DATALAB_DB_*`) | Conta de serviço do Airflow/worker e de `scripts/run_etl.py` | Dono do banco/schema `academic`; superusuário do cluster dos alunos (criado pelo `POSTGRES_USER`). Não é usado por pessoas no pgAdmin. |
| `datalab_admin` (`DATALAB_ADMIN_DB_*`) | Professor no pgAdmin | `LOGIN`, `CREATEDB`, sem superusuário/`CREATEROLE`; leitura/escrita em `academic`, criação de objetos e de novos bancos; leitura do `sandbox`. |
| `datalab_student` (`DATALAB_STUDENT_DB_*`) | Aluno (Jupyter e pgAdmin) | `LOGIN`, sem `CREATEDB`/`CREATEROLE`/superusuário; `USAGE` em `academic` e `SELECT` nas tabelas (incluindo tabelas futuras via `ALTER DEFAULT PRIVILEGES`); dono do schema `sandbox`, onde pode criar/alterar/apagar tabelas. |

- `search_path` padrão: `datalab_student` → `sandbox, academic, public`; `datalab_admin` → `academic, sandbox, public`.
- O provisionamento revoga privilégios de escrita do aluno em `academic` antes de aplicar os grants, garantindo que o papel não consiga `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE` ou `CREATE TABLE` nesse schema.
- O schema `sandbox` é criado com `AUTHORIZATION datalab_student`; o admin recebe `USAGE` e `SELECT` para acompanhar as atividades.

### pgAdmin (`pgadmin` e `pgadmin-users`)

- Imagem fixada `dpage/pgadmin4:9.20`, sem build próprio; volume nomeado `pgadmin-data:/var/lib/pgadmin`.
- Porta `127.0.0.1:${PGADMIN_PORT:-5050}:80`.
- `PGADMIN_DISABLE_POSTFIX=1`, `PGADMIN_CONFIG_SERVER_MODE=True`, `PGADMIN_CONFIG_ENHANCED_COOKIE_PROTECTION=True` e `PGADMIN_CONFIG_MASTER_PASSWORD_REQUIRED=False` (ambiente local).
- `PGADMIN_DEFAULT_EMAIL`/`PGADMIN_DEFAULT_PASSWORD`: conta **Administrator** do pgAdmin (professor), com as conexões “DataLab — Admin” e “DataLab — Aluno”.
- `PGADMIN_STUDENT_EMAIL`/`PGADMIN_STUDENT_PASSWORD`: conta **User** (não administrativa) criada pelo one-shot `pgadmin-users` (`scripts/provision_pgadmin_user.py`), com apenas a conexão “DataLab — Aluno”.
- O one-shot executa `setup.py load-users` (ignora usuários existentes), `setup.py update-user --password ... --active` para **sincronizar as senhas atuais do `.env`** nas duas contas (o que também encerra sessões antigas), `load-servers --user <aluno> --replace` para registrar a conexão do aluno e zera `locked`/`login_attempts` no banco interno do pgAdmin. Assim, alterar as senhas no `.env` e executar `docker compose up -d --force-recreate pgadmin pgadmin-users` aplica as novas senhas e desbloqueia contas.
- O one-shot grava um `.pgpass` com **somente** a credencial de banco do respectivo usuário no diretório de armazenamento do professor (`datalab_admin`) e do aluno (`datalab_student`), com permissão restrita. O `.pgpass` de origem montado em `/pgadmin4/pgpass` contém as duas linhas e é lido pelo entrypoint oficial.
- `config/pgadmin/servers.json` (sem senhas) e `config/pgadmin/pgpass` (com senhas) são gerados por `scripts/bootstrap_env.py`, ignorados pelo Git e montados somente leitura no container.
- O pgAdmin acessa apenas o `students-db` pela rede interna (`host=students-db`, `port=5432`); não conhece o `airflow-db`, o Redis nem o Docker Engine.

### JupyterLab (`jupyter`)

- Imagem construída em `infrastructure/jupyter/Dockerfile` a partir de `quay.io/jupyter/scipy-notebook:2026-12-15` (tag fixada por data).
- Instala versões fixadas de `numpy`, `pandas`, `scipy`, `matplotlib`, `scikit-learn`, `joblib`, `threadpoolctl` e `psycopg[binary]`.
- Executa como usuário `jovyan` (não-root) e inicia com `start-notebook.py --ServerApp.root_dir=/home/jovyan/work`.
- Token de acesso definido pela variável `JUPYTER_TOKEN`, lida nativamente pelo Jupyter Server.
- Conecta ao `students-db` como `DATALAB_STUDENT_DB_USER` (`datalab_student`): lê `academic` e pode criar tabelas em `sandbox`, mas não altera os dados acadêmicos.
- Depende do `students-db` saudável e do término bem-sucedido do `students-db-roles`.
- Volumes:
  - `./notebooks` → `/home/jovyan/work/notebooks` (leitura e escrita);
  - `./data` → `/home/jovyan/work/data` (leitura e escrita; saídas em `data/processed`);
  - `./sql` → `/home/jovyan/work/sql` (somente leitura);
  - `./src` → `/opt/datalab` (somente leitura; `PYTHONPATH=/opt/datalab`).

### Portal estático (`portal`)

- Imagem oficial `nginx:1.30.9-alpine`, sem build próprio.
- Publica apenas `127.0.0.1:${PORTAL_PORT:-8000}:80`.
- Monta `./portal` como somente leitura em `/usr/share/nginx/html` e `infrastructure/portal/nginx.conf` em `/etc/nginx/conf.d/default.conf`.
- Não acessa bancos, não faz proxy do Airflow/JupyterLab e não recebe variáveis de ambiente com segredos.
- A página (`portal/index.html`) é estática, com CSS, JavaScript e SVGs próprios; não carrega fontes, scripts, imagens ou rastreadores de terceiros.
- Cabeçalhos de segurança no Nginx: `Content-Security-Policy` restritiva (`default-src 'self'`), `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` e `server_tokens off`.
- Os links para JupyterLab e Airflow usam as portas padrão do ambiente local; se as portas forem alteradas no `.env`, os links do HTML precisam ser ajustados.
- O visual é inspirado na estética do [CafeGeek](https://cafegeek.eti.br/): tema claro, cabeçalho branco, hero escuro com sobreposição, cartões em três colunas, botões em cinza-ardósia e links em azul-petróleo.

## Fluxo de dados

1. **Origem fictícia**: `data/raw/student_performance.csv` (120 registros, 60 estudantes em 2 semestres, 3 cursos). Pode ser regenerado por `scripts/generate_sample_data.py` com semente fixa.
2. **Airflow** (ou `scripts/run_etl.py` no host):
   - `extract`: lê o CSV e valida arquivo, codificação e colunas obrigatórias;
   - `transform`: limpa textos, converte tipos, valida intervalos, remove duplicidades por `(student_code, semester)`, calcula `score_change`, `approved` e `performance_level`;
   - `load`: cria schema/tabela se necessário e faz `INSERT ... ON CONFLICT ... DO UPDATE` com parâmetros (`%s`);
   - `validate`: consulta o resumo no banco e confere se os dados estão disponíveis.
3. **JupyterLab**: conecta como `datalab_student`; lê o CSV para a análise exploratória e o modelo e consulta a tabela `academic.student_performance` no PostgreSQL com SQL parametrizado. Pode criar tabelas de exercício no schema `sandbox`.

### Regras de negócio do exemplo

- `score_change = final_score - previous_score`;
- `approved = final_score >= 60 e attendance_rate >= 0.75`;
- `performance_level`: `high` se `final_score >= 80`; `medium` se `final_score >= 60`; caso contrário, `low`;
- chave primária: `(student_code, semester)`.

## Decisões arquiteturais

| Decisão | Justificativa |
| --- | --- |
| Separar `airflow-db` de `students-db` | Atende ao princípio de isolamento entre metadados da orquestração e dados didáticos; evita que experimentos dos alunos corrompam o Airflow e permite backup/limpeza independentes. |
| Imagens próprias derivadas das oficiais | Permite fixar Python e bibliotecas sem alterar as imagens oficiais; as dependências do Airflow seguem as constraints oficiais. |
| `PYTHONPATH=/opt/datalab` com volume somente leitura | Reutilização do mesmo pacote no Airflow, no Jupyter e nos scripts do host, sem duplicação de código e sem reconstruir imagens a cada edição. |
| TaskFlow API (`airflow.sdk`) | API recomendada na documentação oficial do Airflow 3; deixa as dependências entre tarefas explícitas no código. |
| DAG com ETL separado em funções puras | Permite testar extração, transformação e carga isoladamente e reutilizar o pipeline fora do Airflow. |
| Carga com `UPSERT` e chave natural | Torna o pipeline idempotente: reexecuções atualizam registros em vez de duplicá-los. |
| Três papéis no PostgreSQL dos alunos | Separa a conta de serviço do ETL (`datalab`), o professor (`datalab_admin`, com `CREATEDB`) e o aluno (`datalab_student`, somente leitura em `academic` e escrita restrita ao `sandbox`). |
| Provisionamento one-shot e idempotente | `students-db-roles` e `pgadmin-users` rodam a cada `docker compose up`, funcionando tanto em volumes novos quanto existentes, sem depender apenas do script de inicialização do PostgreSQL. |
| pgAdmin com contas separadas | Oferece interface visual para o professor administrar e para o aluno explorar o banco; a conta do aluno é não administrativa e vê somente a conexão “DataLab — Aluno”. |
| SQL parametrizado com Psycopg 3 | Evita injeção de SQL e dispensa ORM para um exemplo didático. |
| Portas apenas em `127.0.0.1` | Reduz a exposição local; deixa explícito que o ambiente não foi projetado para acesso direto pela internet. |
| Jupyter local de usuário único | Simplicidade para uso em sala de aula e desenvolvimento. O ambiente online usa JupyterHub com um ambiente por acadêmico (ver `docs/infraestrutura-online.md`). |
| Portal estático em Nginx | Ponto de entrada único e didático sem adicionar backend, autenticação ou segredos; qualquer alteração de conteúdo é feita em arquivos versionados de `portal/`. |
| Segredos somente em `.env` | Mantém credenciais fora do Git e do código; `.env.example` contém apenas marcadores. |
| Dados fictícios com semente fixa | Reprodutibilidade e segurança (sem dados pessoais reais). |

## Persistência e reinicialização

| Volume | Conteúdo | Sobrevive a `docker compose down`? | Sobrevive a `docker compose down -v`? |
| --- | --- | --- | --- |
| `airflow-db-data` | Metadados, usuários e histórico do Airflow | Sim | Não |
| `students-db-data` | Tabelas e dados dos alunos (incluindo papéis, `academic` e `sandbox`) | Sim | Não |
| `pgadmin-data` | Usuários, preferências e conexões do pgAdmin | Sim | Não |
| `./logs`, `./config/airflow` | Logs e configuração gerada do Airflow (bind mounts) | Sim | Sim (arquivos no host) |
| `./notebooks`, `./data` | Notebooks e dados (bind mounts) | Sim | Sim |

Para reinicializar completamente o laboratório (por exemplo, no início de um semestre), execute `docker compose down -v` e depois `docker compose up -d --build`. O `airflow-init` recriará o usuário administrador e o banco dos alunos será inicializado novamente.

## Limitações e evolução

- Esta arquitetura é local e de usuário único no Jupyter. Não há proxy reverso, TLS, autenticação centralizada nem cotas por aluno.
- O portal local não possui autenticação; ele é aceitável apenas porque escuta em `127.0.0.1` e não contém segredos. No ambiente online, deve ficar atrás do proxy autenticado.
- O pgAdmin local e as contas de professor/aluno ensinam privilégios mínimos e evitam acidentes, mas não são uma fronteira de segurança contra o dono da máquina local (que controla Docker, `.env` e volumes). No ambiente online, o pgAdmin administrativo deve ficar restrito ao professor/proxy autenticado.
- O Airflow é administrativo e não deve ser exposto diretamente na internet.
- A evolução para até 30 acadêmicos com ambientes individuais está descrita em [`infraestrutura-online.md`](infraestrutura-online.md) e ainda não está implementada neste repositório.

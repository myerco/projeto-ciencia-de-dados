# Configuração do ambiente

## Arquivo `.env`

Toda a configuração sensível fica no arquivo `.env`, na raiz do projeto. Ele é criado por:

```bash
python scripts/bootstrap_env.py
```

O script lê o modelo `.env.example`, substitui os marcadores por valores aleatórios (`secrets.token_urlsafe(24)` e uma chave Fernet de 32 bytes), grava o `.env` e gera `config/pgadmin/servers.json` (sem senhas) e `config/pgadmin/pgpass` (com as credenciais do pgAdmin). O `.env` e `config/pgadmin/` estão no `.gitignore`; **nunca** os versione, publique ou anexe em mensagens.

Para atualizar um `.env` existente adicionando apenas as variáveis novas, sem trocar as senhas já usadas pelos volumes:

```bash
python scripts/bootstrap_env.py --update
```

Para gerar novas credenciais em um laboratório local sem dados a preservar:

```bash
python scripts/bootstrap_env.py --force
docker compose down -v   # remove os volumes: os dados dos bancos serão apagados
docker compose up -d --build
```

> A rotação sem apagar dados é possível, mas exige alterar as senhas dos usuários dentro dos PostgreSQLs existentes (`ALTER ROLE ... PASSWORD ...`) e do pgAdmin para que correspondam aos novos valores do `.env`. Como os containers oficiais do PostgreSQL ignoram `POSTGRES_PASSWORD` quando o volume já existe, apenas trocar o `.env` e reiniciar fará o Airflow, o Jupyter e o pgAdmin falharem na autenticação. Para um laboratório local, o caminho mais simples é recriar os volumes com `docker compose down -v` (isso também remove `pgadmin-data`).

## Variáveis de ambiente

| Variável | Exemplo (`bootstrap`) | Usada por | Descrição |
| --- | --- | --- | --- |
| `AIRFLOW_UID` | `50000` | Compose / Airflow | UID dos processos do Airflow nos bind mounts. No Linux, use `id -u`. |
| `AIRFLOW_PORT` | `8080` | Compose | Porta local da interface web do Airflow (publicada em `127.0.0.1`). |
| `AIRFLOW_DB_USER` | `airflow` | `airflow-db`, Airflow | Usuário do PostgreSQL de metadados. |
| `AIRFLOW_DB_PASSWORD` | aleatório | `airflow-db`, Airflow | Senha do banco de metadados. |
| `AIRFLOW_DB_NAME` | `airflow` | `airflow-db`, Airflow | Nome do banco de metadados. |
| `AIRFLOW_ADMIN_USER` | `datalab_admin` | `airflow-init` | Login do administrador criado na inicialização. |
| `AIRFLOW_ADMIN_PASSWORD` | aleatório | `airflow-init` | Senha do administrador do Airflow. |
| `AIRFLOW_FERNET_KEY` | aleatório (32 bytes base64) | Airflow | Chave usada pelo Airflow para criptografar conexões e variáveis. |
| `AIRFLOW_JWT_SECRET` | aleatório | Airflow | Segredo de assinatura dos tokens JWT da API do Airflow 3. |
| `DATALAB_DB_HOST` | `localhost` | Scripts/testes no host | Host do banco dos alunos fora do Docker. Nos containers, o Compose sobrescreve para `students-db`. |
| `DATALAB_DB_PORT` | `5433` | Scripts/testes no host | Porta do banco dos alunos vista pelo host. Nos containers, o Compose sobrescreve para `5432`. |
| `DATALAB_DB_HOST_PORT` | `5433` | `students-db` | Porta publicada em `127.0.0.1` para o banco dos alunos. |
| `DATALAB_DB_USER` | `datalab` | `students-db`, Airflow/ETL, scripts de ETL no host | Conta de serviço/ETL, dona do schema `academic`. Não é usada por pessoas no pgAdmin. |
| `DATALAB_DB_PASSWORD` | aleatório | `students-db`, Airflow/ETL | Senha da conta de serviço. |
| `DATALAB_DB_NAME` | `datalab` | `students-db`, Airflow, Jupyter, pgAdmin | Nome do banco dos alunos. |
| `DATALAB_ADMIN_DB_USER` | `datalab_admin` | `students-db-roles`, pgAdmin | Usuário administrativo humano (professor); pode criar bancos e ler/escrever em `academic`. |
| `DATALAB_ADMIN_DB_PASSWORD` | aleatório | `students-db-roles`, pgAdmin (`pgpass`) | Senha do usuário administrativo do banco. |
| `DATALAB_STUDENT_DB_USER` | `datalab_student` | `students-db-roles`, Jupyter, pgAdmin | Usuário aluno: lê `academic` e cria tabelas apenas em `sandbox`. |
| `DATALAB_STUDENT_DB_PASSWORD` | aleatório | `students-db-roles`, Jupyter, pgAdmin (`pgpass`) | Senha do usuário aluno no banco. |
| `PGADMIN_PORT` | `5050` | Compose | Porta local do pgAdmin (publicada em `127.0.0.1`). |
| `PGADMIN_DEFAULT_EMAIL` | `professor@datalab.edu.br` | `pgadmin` | Login da conta **Administrator** do pgAdmin (professor). |
| `PGADMIN_DEFAULT_PASSWORD` | aleatório | `pgadmin` | Senha da conta administrativa do pgAdmin. |
| `PGADMIN_STUDENT_EMAIL` | `aluno@datalab.edu.br` | `pgadmin-users` | Login da conta **User** (não administrativa) do aluno no pgAdmin. |
| `PGADMIN_STUDENT_PASSWORD` | aleatório | `pgadmin-users` | Senha da conta do aluno no pgAdmin. |
| `PORTAL_PORT` | `8000` | Compose | Porta local do portal estático (publicada em `127.0.0.1`). Se alterar, ajuste os links em `portal/index.html`. |
| `JUPYTER_PORT` | `8888` | Compose | Porta local do JupyterLab (publicada em `127.0.0.1`). |
| `JUPYTER_TOKEN` | aleatório | Jupyter | Token de acesso ao JupyterLab local. |

Variáveis internas adicionais definidas diretamente no `compose.yaml`:

| `DATALAB_DATA_DIR`: `/opt/airflow/data` no Airflow e `/home/jovyan/work/data` no Jupyter; no host, o padrão é `<raiz do projeto>/data`.
- `PYTHONPATH`: `/opt/datalab` nos containers, apontando para o pacote `src/datalab` montado somente leitura.
- `AIRFLOW__*`: configurações do Airflow (executor, banco de metadados, broker, Fernet, JWT, health check etc.), seguindo a documentação oficial de configuração por variáveis de ambiente.
- `DATALAB_DB_*` no serviço `jupyter`: o Compose sobrescreve usuário e senha com `DATALAB_STUDENT_DB_USER` e `DATALAB_STUDENT_DB_PASSWORD`, para que o notebook conecte como aluno.
- `PGADMIN_CONFIG_*` e `PGPASS_FILE`: configurações do container oficial do pgAdmin (modo servidor, cookies, ausência de Postfix e arquivo de credenciais).

## Portas e exposição

| Porta no host | Serviço | Endereço de bind | Como alterar |
| --- | --- | --- | --- |
| `8000` | Portal (página inicial) | `127.0.0.1` | `PORTAL_PORT` no `.env` (ajuste também os links em `portal/index.html`) |
| `5050` | pgAdmin | `127.0.0.1` | `PGADMIN_PORT` no `.env` (ajuste também o link do portal) |
| `8080` | Airflow | `127.0.0.1` | `AIRFLOW_PORT` no `.env` |
| `8888` | JupyterLab | `127.0.0.1` | `JUPYTER_PORT` no `.env` |
| `5433` | PostgreSQL dos alunos | `127.0.0.1` | `DATALAB_DB_HOST_PORT` no `.env` (ajuste também `DATALAB_DB_PORT`) |

O PostgreSQL de metadados (`airflow-db`) e o Redis não publicam portas. Para acessá-los em diagnóstico, use `docker compose exec` (por exemplo, `docker compose exec airflow-db psql -U airflow -d airflow`).

## pgAdmin e papéis do banco

- **Professor:** acessa <http://localhost:5050> com `PGADMIN_DEFAULT_EMAIL` / `PGADMIN_DEFAULT_PASSWORD`. Vê as conexões “DataLab — Admin” (`datalab_admin`) e “DataLab — Aluno” (`datalab_student`). Pode criar bancos pela conexão Admin.
- **Aluno:** acessa <http://localhost:5050> com `PGADMIN_STUDENT_EMAIL` / `PGADMIN_STUDENT_PASSWORD`. Vê somente a conexão “DataLab — Aluno”, criada pelo serviço one-shot `pgadmin-users`. Qualquer comando executado nela usa o papel `datalab_student`.
- O serviço one-shot `students-db-roles` cria/atualiza `datalab_admin`, `datalab_student`, o schema `sandbox` e os grants a cada `docker compose up`.
- O arquivo `config/pgadmin/servers.json` é montado no pgAdmin e substituído a cada inicialização (`PGADMIN_REPLACE_SERVERS_ON_STARTUP=True`). O `config/pgadmin/pgpass` é lido pelo entrypoint oficial e copiado para os diretórios de armazenamento dos usuários; o one-shot do aluno grava um `.pgpass` apenas com a credencial `datalab_student`.
- Ao alterar `DATALAB_ADMIN_DB_*` ou `DATALAB_STUDENT_DB_*` no `.env`, rode `python scripts/bootstrap_env.py --update` (para regenerar o `pgpass`) e `docker compose up -d students-db-roles pgadmin pgadmin-users`.
- Ao alterar `PGADMIN_DEFAULT_PASSWORD` ou `PGADMIN_STUDENT_PASSWORD` no `.env`, as contas existentes **não** são alteradas automaticamente enquanto o container não for recriado. Rode `docker compose up -d --force-recreate pgadmin pgadmin-users`: o one-shot `pgadmin-users` aplica as senhas atuais do `.env` às duas contas via `setup.py update-user` (encerrando sessões antigas) e também zera `locked`/`login_attempts`, desbloqueando contas após tentativas malsucedidas.
- O pgAdmin bloqueia a conta após poucas tentativas com senha incorreta (`MAX_LOGIN_ATTEMPTS`). Se aparecer “Your account is locked”, execute `docker compose up -d --force-recreate pgadmin-users` e aguarde o serviço terminar com código 0 (`docker compose ps -a`).
- No ambiente local de usuário único, as permissões ensinam privilégios mínimos e evitam acidentes, mas não protegem contra o dono da máquina (que controla Docker, `.env` e volumes). No ambiente online, o pgAdmin administrativo deve ficar restrito ao professor/proxy autenticado.

## Permissões no Linux

- **Airflow**: o Compose executa os serviços com `${AIRFLOW_UID:-50000}:0`. Em Linux/macOS, defina `AIRFLOW_UID=$(id -u)` no `.env` antes de subir o ambiente para que os arquivos criados em `./logs`, `./dags`, `./config/airflow` e `./plugins` pertençam ao seu usuário. O `airflow-init` também ajusta as permissões desses diretórios.
- **Jupyter**: o container executa como `jovyan` (UID 1000). Os bind mounts `./notebooks` e `./data` precisam permitir escrita por esse UID. Na maioria dos desktops Linux o primeiro usuário tem UID 1000; se o seu UID for diferente, ajuste as permissões das pastas ou execute o container com `user: "<seu-uid>:100"` (e `--group-add users`). No Windows e no macOS com Docker Desktop, o mapeamento de permissões é tratado automaticamente.
- Evite executar os containers como `root` no uso cotidiano. O `airflow-init` usa `root` apenas para ajustar permissões e é encerrado em seguida.

## Execução de scripts e testes no host

Os scripts `scripts/run_etl.py` e os testes de integração acessam o banco dos alunos pela porta `127.0.0.1:5433`. O arquivo `.env` já contém `DATALAB_DB_HOST=localhost` e `DATALAB_DB_PORT=5433` para esse fim.

```bash
python -m pip install -r requirements-dev.txt
docker compose up -d students-db students-db-roles pgadmin pgadmin-users
python scripts/run_etl.py
```

O script `run_etl.py` carrega o `.env` automaticamente (via `python-dotenv`), sem sobrescrever variáveis já presentes no ambiente, e usa a conta de serviço `DATALAB_DB_*`. Já os testes de integração leem diretamente `os.environ`; portanto, para executá-los no host, exporte as variáveis `DATALAB_DB_*`, `DATALAB_ADMIN_DB_*` e `DATALAB_STUDENT_DB_*` antes:

```powershell
# PowerShell: exporta as variáveis DATALAB_* do .env (serviço, admin e aluno)
Get-Content .env | Where-Object { $_ -match '^DATALAB_' } | ForEach-Object {
    $name, $value = $_ -split '=', 2
    Set-Item -Path "Env:$name" -Value $value
}
$env:DATALAB_RUN_INTEGRATION = "1"
pytest -m "integration or notebook"
```

```bash
# Bash
set -a; source .env; set +a
export DATALAB_RUN_INTEGRATION=1
pytest -m "integration or notebook"
```

No Windows, o Python do host precisa estar no PATH ou ser invocado como `py`. O Docker Compose não depende do Python do host.

## Recursos recomendados para o Docker

- Pelo menos 4 GB de RAM para o Airflow (recomendado: 8 GB no total, considerando Jupyter e bancos).
- 2 CPUs ou mais.
- 10 GB de espaço livre para imagens, volumes e logs.

No Docker Desktop (Windows/macOS), ajuste esses limites em **Settings → Resources**.

## Solução de problemas

| Sintoma | Verificação / solução |
| --- | --- |
| `airflow-init` não termina com código 0 | `docker compose logs airflow-init`; verifique memória disponível e se `.env` foi gerado. |
| `airflow-apiserver` reinicia | `docker compose logs airflow-apiserver`; aguarde o `airflow-init` e confirme `docker compose ps`. |
| DAG não aparece na interface | `docker compose exec airflow-scheduler airflow dags list-import-errors`; confirme `PYTHONPATH` e os logs do `airflow-dag-processor`. |
| Erro de conexão no notebook | Verifique se `students-db` está saudável, se `students-db-roles` terminou com código 0 (`docker compose ps -a`) e se o ETL já foi executado (`docker compose exec students-db psql ...`). |
| `pgadmin` reinicia ou não fica saudável | `docker compose logs pgadmin`; verifique se o `.env` foi atualizado (`python scripts/bootstrap_env.py --update`) e se os e-mails do pgAdmin são válidos (use `professor@datalab.edu.br` / `aluno@datalab.edu.br`). |
| Conta do aluno não aparece no pgAdmin | `docker compose logs pgadmin-users`; execute `docker compose up -d --force-recreate pgadmin-users` novamente (o provisionamento é idempotente). |
| “Incorrect username or password. Your account is locked.” | Aguarde o `pgadmin-users` terminar (`docker compose up -d --force-recreate pgadmin-users`) e tente novamente com o e-mail e a senha atuais do `.env`. Se você alterou o `.env`, recrie também o `pgadmin`: `docker compose up -d --force-recreate pgadmin pgadmin-users`. |
| Aluno recebe “permission denied” ao consultar `academic` | Confirme que o notebook está conectado como `datalab_student` e que `students-db-roles` terminou com sucesso; rode `docker compose logs students-db-roles`. |
| Porta já em uso | Altere `PORTAL_PORT`, `PGADMIN_PORT`, `AIRFLOW_PORT`, `JUPYTER_PORT` ou `DATALAB_DB_HOST_PORT` no `.env` e recrie os containers. |
| Portal abre, mas os botões do JupyterLab/Airflow não funcionam | Os links usam as portas padrão (`8888` e `8080`). Se você alterou as portas no `.env`, ajuste os links em `portal/index.html` e recarregue a página. |
| Jupyter pede token e o token não funciona | Copie novamente `JUPYTER_TOKEN` do `.env` e acesse `http://localhost:8888/lab?token=<TOKEN>`. |
| `docker compose` reclama de variável não definida | Gere o `.env` com `python scripts/bootstrap_env.py` ou copie `.env.example` para `.env` e preencha os valores. |
| `docker compose down -v` apagou os dados | Comportamento esperado: os volumes foram removidos. Suba novamente com `docker compose up -d --build`. |

## Atualização de versões

As versões estão fixadas em `compose.yaml`, `infrastructure/*/Dockerfile` e `infrastructure/*/requirements.txt`. Ao atualizar:

1. Consulte as notas de versão e a documentação oficial (Airflow, Jupyter Docker Stacks, PostgreSQL, pgAdmin).
2. Verifique a compatibilidade entre Python, Airflow e bibliotecas (para o Airflow, confira as constraints oficiais da versão).
3. Atualize as versões em todos os lugares onde aparecem (incluindo `requirements-dev.txt` e `pyproject.toml`, se aplicável).
4. Reconstrua as imagens com `docker compose build --pull` e execute os testes e o roteiro de validação local.
5. Registre a mudança na documentação e no controle de versão.

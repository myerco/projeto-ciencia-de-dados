# Configuração do ambiente

## Arquivo `.env`

Toda a configuração sensível fica no arquivo `.env`, na raiz do projeto. Ele é criado por:

```bash
python scripts/bootstrap_env.py
```

O script lê o modelo `.env.example` e substitui os marcadores por valores aleatórios (`secrets.token_urlsafe(24)` e uma chave Fernet de 32 bytes). O `.env` está no `.gitignore`; **nunca** o versione, publique ou anexe em mensagens.

Para gerar novas credenciais em um laboratório local sem dados a preservar:

```bash
python scripts/bootstrap_env.py --force
docker compose down -v   # remove os volumes: os dados dos bancos serão apagados
docker compose up -d --build
```

> A rotação sem apagar dados é possível, mas exige alterar as senhas dos usuários dentro dos PostgreSQLs existentes (`ALTER ROLE ... PASSWORD ...`) para que correspondam aos novos valores do `.env`. Como os containers oficiais do PostgreSQL ignoram `POSTGRES_PASSWORD` quando o volume já existe, apenas trocar o `.env` e reiniciar fará o Airflow e o Jupyter falharem na autenticação. Para um laboratório local, o caminho mais simples é recriar os volumes com `docker compose down -v`.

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
| `DATALAB_DB_USER` | `datalab` | `students-db`, Airflow, Jupyter | Usuário do banco dos alunos. |
| `DATALAB_DB_PASSWORD` | aleatório | `students-db`, Airflow, Jupyter | Senha do banco dos alunos. |
| `DATALAB_DB_NAME` | `datalab` | `students-db`, Airflow, Jupyter | Nome do banco dos alunos. |
| `PORTAL_PORT` | `8000` | Compose | Porta local do portal estático (publicada em `127.0.0.1`). Se alterar, ajuste os links em `portal/index.html`. |
| `JUPYTER_PORT` | `8888` | Compose | Porta local do JupyterLab (publicada em `127.0.0.1`). |
| `JUPYTER_TOKEN` | aleatório | Jupyter | Token de acesso ao JupyterLab local. |

Variáveis internas adicionais definidas diretamente no `compose.yaml`:

- `DATALAB_DATA_DIR`: `/opt/airflow/data` no Airflow e `/home/jovyan/work/data` no Jupyter; no host, o padrão é `<raiz do projeto>/data`.
- `PYTHONPATH`: `/opt/datalab` nos containers, apontando para o pacote `src/datalab` montado somente leitura.
- `AIRFLOW__*`: configurações do Airflow (executor, banco de metadados, broker, Fernet, JWT, health check etc.), seguindo a documentação oficial de configuração por variáveis de ambiente.

## Portas e exposição

| Porta no host | Serviço | Endereço de bind | Como alterar |
| --- | --- | --- | --- |
| `8000` | Portal (página inicial) | `127.0.0.1` | `PORTAL_PORT` no `.env` (ajuste também os links em `portal/index.html`) |
| `8080` | Airflow | `127.0.0.1` | `AIRFLOW_PORT` no `.env` |
| `8888` | JupyterLab | `127.0.0.1` | `JUPYTER_PORT` no `.env` |
| `5433` | PostgreSQL dos alunos | `127.0.0.1` | `DATALAB_DB_HOST_PORT` no `.env` (ajuste também `DATALAB_DB_PORT`) |

O PostgreSQL de metadados (`airflow-db`) e o Redis não publicam portas. Para acessá-los em diagnóstico, use `docker compose exec` (por exemplo, `docker compose exec airflow-db psql -U airflow -d airflow`).

## Permissões no Linux

- **Airflow**: o Compose executa os serviços com `${AIRFLOW_UID:-50000}:0`. Em Linux/macOS, defina `AIRFLOW_UID=$(id -u)` no `.env` antes de subir o ambiente para que os arquivos criados em `./logs`, `./dags`, `./config/airflow` e `./plugins` pertençam ao seu usuário. O `airflow-init` também ajusta as permissões desses diretórios.
- **Jupyter**: o container executa como `jovyan` (UID 1000). Os bind mounts `./notebooks` e `./data` precisam permitir escrita por esse UID. Na maioria dos desktops Linux o primeiro usuário tem UID 1000; se o seu UID for diferente, ajuste as permissões das pastas ou execute o container com `user: "<seu-uid>:100"` (e `--group-add users`). No Windows e no macOS com Docker Desktop, o mapeamento de permissões é tratado automaticamente.
- Evite executar os containers como `root` no uso cotidiano. O `airflow-init` usa `root` apenas para ajustar permissões e é encerrado em seguida.

## Execução de scripts e testes no host

Os scripts `scripts/run_etl.py` e os testes de integração acessam o banco dos alunos pela porta `127.0.0.1:5433`. O arquivo `.env` já contém `DATALAB_DB_HOST=localhost` e `DATALAB_DB_PORT=5433` para esse fim.

```bash
python -m pip install -r requirements-dev.txt
docker compose up -d students-db
python scripts/run_etl.py
```

O script `run_etl.py` carrega o `.env` automaticamente (via `python-dotenv`), sem sobrescrever variáveis já presentes no ambiente. Já os testes de integração leem diretamente `os.environ`; portanto, para executá-los no host, exporte as variáveis antes:

```powershell
# PowerShell: exporta as variáveis DATALAB_DB_* do .env para a sessão atual
Get-Content .env | Where-Object { $_ -match '^DATALAB_DB_' } | ForEach-Object {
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
| Erro de conexão no notebook | Verifique se `students-db` está saudável e se o ETL já foi executado (`docker compose exec students-db psql ...`). |
| Porta já em uso | Altere `PORTAL_PORT`, `AIRFLOW_PORT`, `JUPYTER_PORT` ou `DATALAB_DB_HOST_PORT` no `.env` e recrie os containers. |
| Portal abre, mas os botões do JupyterLab/Airflow não funcionam | Os links usam as portas padrão (`8888` e `8080`). Se você alterou as portas no `.env`, ajuste os links em `portal/index.html` e recarregue a página. |
| Jupyter pede token e o token não funciona | Copie novamente `JUPYTER_TOKEN` do `.env` e acesse `http://localhost:8888/lab?token=<TOKEN>`. |
| `docker compose` reclama de variável não definida | Gere o `.env` com `python scripts/bootstrap_env.py` ou copie `.env.example` para `.env` e preencha os valores. |
| `docker compose down -v` apagou os dados | Comportamento esperado: os volumes foram removidos. Suba novamente com `docker compose up -d --build`. |

## Atualização de versões

As versões estão fixadas em `compose.yaml`, `infrastructure/*/Dockerfile` e `infrastructure/*/requirements.txt`. Ao atualizar:

1. Consulte as notas de versão e a documentação oficial (Airflow, Jupyter Docker Stacks, PostgreSQL).
2. Verifique a compatibilidade entre Python, Airflow e bibliotecas (para o Airflow, confira as constraints oficiais da versão).
3. Atualize as versões em todos os lugares onde aparecem (incluindo `requirements-dev.txt` e `pyproject.toml`, se aplicável).
4. Reconstrua as imagens com `docker compose build --pull` e execute os testes e o roteiro de validação local.
5. Registre a mudança na documentação e no controle de versão.

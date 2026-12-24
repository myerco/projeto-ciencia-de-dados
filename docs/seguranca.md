# Segurança e privacidade

Este documento descreve os controles de segurança adotados no ambiente local, o que **não** está protegido e os requisitos mínimos para levar o DataLab para a internet.

## 1. Princípios adotados

1. Containers independentes para cada serviço.
2. Banco de metadados do Airflow separado do banco de dados dos alunos (containers, volumes e credenciais diferentes).
3. Imagens oficiais e versões estáveis, fixadas.
4. Configurações sensíveis somente em variáveis de ambiente (`.env` local, ignorado pelo Git).
5. Nenhuma senha, token ou chave privada real no repositório; `.env.example` contém apenas marcadores.
6. Serviços administrativos não são publicados diretamente na internet.
7. Dados de exemplo exclusivamente fictícios e anonimizados.
8. SQL parametrizado em todo o código que recebe valores externos.

## 2. Controles implementados no ambiente local

| Controle | Implementação |
| --- | --- |
| Exposição de rede | Portas publicadas apenas em `127.0.0.1` (`8000`, `5050`, `8080`, `8888`, `5433`). O banco de metadados e o Redis não publicam portas. |
| Portal estático | `portal` usa Nginx oficial com CSP restritiva e cabeçalhos de segurança, sem backend, sem formulários, sem segredos e sem assets/CDNs de terceiros. |
| pgAdmin | `dpage/pgadmin4:9.20` em modo servidor, com Postfix desabilitado, exposto apenas em `127.0.0.1:5050`. Conta administrativa do professor e conta não administrativa do aluno; o aluno vê somente a conexão `datalab_student`. |
| Privilégio mínimo no banco | Conta de serviço `datalab` (ETL), `datalab_admin` (professor, com `CREATEDB`, sem superusuário) e `datalab_student` (aluno, sem `CREATEDB`, somente leitura em `academic` e escrita restrita ao schema `sandbox`). O Jupyter conecta como aluno. |
| Separação de bancos | `airflow-db` e `students-db` são containers distintos, com volumes e credenciais distintas. O pacote `datalab` e o pgAdmin só conhecem o banco dos alunos. |
| Credenciais | `scripts/bootstrap_env.py` gera senhas, chave Fernet, segredo JWT, token do Jupyter, credenciais dos papéis e contas do pgAdmin com `secrets`; `.env` e `config/pgadmin/` são ignorados pelo Git; `pgpass` tem permissão restrita no container. |
| Usuário do Jupyter | O container do Jupyter executa como `jovyan` (não-root). O script de bootstrap não habilita `sudo` no Jupyter. |
| Usuário do Airflow | Serviços do Airflow executam com `${AIRFLOW_UID:-50000}:0`; o `airflow-init` usa root apenas para ajustar permissões e encerra. |
| Airflow | `LOAD_EXAMPLES=false`; DAGs nascem pausadas; credenciais padrão `airflow/airflow` não são usadas; `airflow-init` cria o admin com a senha gerada no `.env`. |
| Código didático | SQL parametrizado com Psycopg 3; validação de dados na transformação; erros tratados e mensagens sem senha. |
| Dados | Base sintética com semente fixa; nenhum nome ou identificador pessoal real. |
| Dependências | Versões fixadas e imagens oficiais; dependências do Airflow alinhadas às constraints oficiais. |
| Segredos no Git | `.gitignore` exclui `.env`, `config/pgadmin/`, logs gerados, `airflow.cfg` e caches. |

## 3. Limitações do ambiente local

O `compose.yaml` é destinado a **desenvolvimento e uso local**. Ele **não** oferece:

- HTTPS/TLS: o tráfego local do portal, do pgAdmin, do Airflow e do Jupyter é HTTP;
- autenticação no portal local: a página não pede login (por isso escuta apenas em `127.0.0.1` e não contém segredos);
- separação real de máquina no pgAdmin local: embora existam contas de professor e aluno e permissões distintas no PostgreSQL, quem controla a máquina local controla Docker, `.env` e volumes (as permissões servem para ensinar e evitar acidentes);
- autenticação centralizada (SSO/LDAP/OAuth);
- isolamento entre acadêmicos: o JupyterLab é um servidor único com um único token;
- cotas de CPU, memória ou disco por usuário;
- criptografia dos volumes em repouso;
- backups automáticos;
- auditoria centralizada ou monitoramento contínuo;
- proteção contra acesso físico ao host ou ao Docker Engine (quem controla o Docker controla os containers e volumes).

O próprio guia oficial do Airflow alerta que a configuração Docker Compose de desenvolvimento não fornece garantias de segurança para produção.

## 4. Gestão de segredos

- **Nunca** versione o `.env` nem `config/pgadmin/` (que contém `pgpass`), anexe-os em issues/PRs ou os inclua em imagens Docker.
- Para adicionar variáveis novas a um `.env` existente sem trocar os segredos atuais: `python scripts/bootstrap_env.py --update`.
- Para gerar novas credenciais locais: `python scripts/bootstrap_env.py --force` e recrie os containers/volumes conforme [`configuracao.md`](configuracao.md). A rotação sem apagar dados exige alterar as senhas também dentro dos bancos e do pgAdmin. No pgAdmin, alterar `PGADMIN_*_PASSWORD` no `.env` e rodar `docker compose up -d --force-recreate pgadmin pgadmin-users` sincroniza as senhas e desbloqueia as contas; faça isso apenas no ambiente local.
- Se um segredo for exposto (captura de tela, commit, log), considere-o comprometido: rotacione imediatamente e verifique o histórico do Git.
- Em produção, use um gerenciador de segredos (Docker Swarm secrets, Kubernetes Secrets com criptografia, Vault, AWS Secrets Manager etc.), nunca um arquivo `.env` no repositório.
- Tokens do Jupyter e senhas do Airflow devem ser individuais no ambiente online; não compartilhe o token local com a turma.

## 5. Dados e privacidade (LGPD)

- O projeto foi concebido para usar **dados fictícios**. Não carregue notas, nomes, matrículas, CPFs ou quaisquer dados pessoais reais de estudantes neste ambiente.
- Se uma instituição for usar dados reais em atividades de ensino, isso exige base legal, anonimização/pseudonimização, controle de acesso, registro de operações e aprovação institucional (incluindo conformidade com a LGPD). Esse uso não é coberto pela configuração padrão deste repositório.
- Os dados fictícios não permitem identificar pessoas e servem apenas para aprender o método.

## 6. Checklist mínimo para o ambiente online

Antes de expor qualquer serviço na internet:

- [ ] Publicar somente um proxy reverso com **HTTPS/TLS** (certificados válidos, HSTS, redirecionamento de HTTP para HTTPS).
- [ ] Colocar JupyterHub e o proxy atrás de **autenticação institucional** (OAuth2/OIDC/SAML/LDAP), com MFA quando disponível.
- [ ] Usar **JupyterHub com um ambiente isolado por acadêmico** (DockerSpawner ou Kubernetes/KubeSpawner). Nunca compartilhar um único JupyterLab entre os alunos.
- [ ] Não montar o socket do Docker (`/var/run/docker.sock`) dentro dos containers dos usuários.
- [ ] Aplicar limites de CPU, memória, disco e tempo ocioso (culler) por usuário.
- [ ] Isolar redes: proxy/JupyterHub, ambientes de alunos, banco dos alunos e Airflow em redes separadas, com políticas de firewall/NetworkPolicy.
- [ ] Não expor o Airflow, o pgAdmin administrativo, o PostgreSQL de metadados, o Redis nem o PostgreSQL dos alunos diretamente na internet; acesso administrativo somente por VPN/bastião ou rede interna.
- [ ] Se o pgAdmin for usado por alunos, disponibilizá-lo apenas no ambiente individual (ou com SSO e conexão de aluno), sem compartilhar a conta administrativa do professor.
- [ ] Usar credenciais e bancos/schemas individuais por acadêmico, com privilégio mínimo, e senhas geradas por um gerenciador de segredos.
- [ ] Fixar imagens por digest/tag imutável, escanear vulnerabilidades e ter processo de atualização e rollback.
- [ ] Configurar backups criptografados e testar a restauração.
- [ ] Centralizar logs e alertas (falhas de autenticação, uso excessivo de recursos, indisponibilidade).
- [ ] Definir política de retenção e remoção de dados ao final do semestre.
- [ ] Realizar teste de carga com o número esperado de acadêmicos (até 30) e revisão de segurança antes da abertura.

O plano detalhado está em [`infraestrutura-online.md`](infraestrutura-online.md).

## 7. Resposta a incidentes no laboratório local

1. **Parar a exposição:** `docker compose down` (mantém volumes) ou bloqueie a porta afetada.
2. **Rotacionar segredos:** `python scripts/bootstrap_env.py --force`; se necessário, recriar volumes (`docker compose down -v`) para aplicar novas credenciais aos bancos.
3. **Verificar exposição:** confirme que os binds continuam em `127.0.0.1` (`docker compose ps`) e que o `.env` não foi versionado (`git status --ignored`).
4. **Remover dados indevidos:** se dados pessoais reais foram inseridos, remova-os do banco e dos arquivos; registre o ocorrido conforme a política institucional.
5. **Comunicar:** informe a coordenação/segurança da instituição quando houver vazamento de credenciais ou dados.

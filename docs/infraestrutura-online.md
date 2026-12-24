# Infraestrutura online — plano para até 30 acadêmicos

> **Status:** documento de planejamento. Esta arquitetura **não está implementada** neste repositório. O que existe hoje é o ambiente local de usuário único descrito no [`README.md`](../README.md). Este plano orienta a próxima etapa, com decisões que dependem dos recursos institucionais (servidores, identidade, rede e orçamento).

## 1. Objetivo

Disponibilizar o DataLab pela internet para uma turma de até 30 acadêmicos, com:

- **um ambiente isolado por acadêmico** (nunca um JupyterLab compartilhado);
- autenticação institucional e comunicação criptografada;
- persistência dos trabalhos de cada aluno durante o semestre;
- proteção dos serviços administrativos (Airflow, bancos de metadados, Redis e Docker Engine);
- consumo de recursos previsível e sustentável;
- operação simples o suficiente para uma equipe acadêmica pequena.

## 2. Alternativas avaliadas

| Critério | JupyterHub + DockerSpawner (um servidor) | JupyterHub + Kubernetes (KubeSpawner) |
| --- | --- | --- |
| Complexidade operacional | Baixa/média | Alta |
| Infraestrutura necessária | 1 VM Linux com Docker | Cluster Kubernetes gerenciado ou próprio |
| Isolamento por aluno | Container por usuário, com limites e volumes próprios | Pod por usuário, com namespaces, quotas, NetworkPolicy e volumes |
| Escala para 30 alunos | Adequada com uma VM bem dimensionada | Adequada e mais elástica |
| Alta disponibilidade | Ponto único de falha (VM/Hub) | Possível com réplicas e múltiplos nós |
| Esforço de manutenção | Menor | Maior (cluster, ingress, storage, políticas) |
| Quando escolher | Instituição tem poucos servidores e equipe pequena; piloto e operação padrão | Instituição já opera Kubernetes e exige HA, políticas avançadas ou integração com a plataforma de nuvem |

### Recomendação

- **Fase inicial (até 30 acadêmicos):** JupyterHub com **DockerSpawner** em uma VM Linux dedicada, atrás de proxy reverso com TLS e autenticação institucional. Atende ao requisito de ambiente individual com menor complexidade.
- **Evolução:** migrar para **Kubernetes com KubeSpawner** caso a instituição já disponibilize cluster, exija alta disponibilidade ou políticas de rede/armazenamento mais rigorosas.

## 3. Arquitetura de referência (DockerSpawner)

```mermaid
flowchart TB
    U["Acadêmico (navegador)"] -->|"HTTPS 443"| RP["Proxy reverso\n(Traefik/Caddy/Nginx)\nTLS + cabeçalhos de segurança"]
    RP -->|"OIDC/OAuth2"| IDP["Provedor de identidade institucional\n(SSO, MFA)"]
    RP --> HUB["JupyterHub\n(autenticação, spawner, culler)"]

    subgraph Host["VM Linux dedicada (acesso administrativo só interno/VPN)"]
        HUB -->|"API Docker local"| DOCKER["Docker Engine"]
        DOCKER -->|"um container por acadêmico"| S1["jupyter-aluno-1\nCPU/memória limitadas\nvolume próprio"]
        DOCKER -->|"..."| S30["jupyter-aluno-30\nCPU/memória limitadas\nvolume próprio"]
        HUB --> PG["PostgreSQL\n(banco de alunos)"]
        HUB --> CONTENT["Conteúdo do curso\n(somente leitura)"]
        AF["Airflow + metadados + Redis\n(admin-only, sem exposição pública)"]
    end

    S1 -->|"credencial individual"| PG
    S30 -->|"credencial individual"| PG
```

### Componentes

1. **Proxy reverso** (Traefik, Caddy ou Nginx):
   - termina TLS com certificados válidos (ACME/Let's Encrypt ou certificado institucional);
   - redireciona HTTP para HTTPS, envia HSTS e cabeçalhos de segurança;
   - publica somente o JupyterHub; não publica Airflow, bancos, Redis nem Docker API;
   - o portal estático (`portal/`) pode ser servido como página inicial no mesmo domínio, atrás da autenticação; no ambiente online, os links devem apontar para o JupyterHub/domínio institucional e nunca para portas administrativas internas.
2. **JupyterHub**:
   - autenticação via OAuth2/OIDC/SAML/LDAP institucional, com MFA quando disponível;
   - autorização restrita à turma/professores (allowlist de usuários/grupos);
   - DockerSpawner configurado com a imagem fixada `datalab/jupyter:<tag>` publicada em registro de imagens;
   - `idle_culler` para encerrar servidores ociosos (por exemplo, após 60–120 minutos);
   - limites por container: CPU, memória, processos e armazenamento;
   - volume persistente individual por usuário (por exemplo, `jupyterhub-user-<nome>` montado em `/home/jovyan/work`);
   - conteúdo do curso (notebooks, dados fictícios, `sql/`) montado **somente leitura** a partir de uma imagem ou volume comum; o aluno copia para sua pasta de trabalho para editar;
   - variáveis de ambiente do container com a credencial individual do banco dos alunos;
   - se o pgAdmin for ofertado aos alunos, cada um deve acessar com conta própria via SSO e ver apenas a conexão correspondente ao seu banco/papel; o pgAdmin administrativo permanece restrito ao professor. A alternativa mais simples é manter o pgAdmin como ferramenta do professor e usar o JupyterLab para as consultas SQL dos alunos.
3. **Docker Engine no host do Hub**:
   - acessado apenas pelo processo do JupyterHub no host; **não** montar `/var/run/docker.sock` dentro dos containers dos acadêmicos;
   - containers dos alunos sem privilégios, com usuário não-root, `no-new-privileges`, limites de recursos e sistema de arquivos raiz somente leitura quando viável (com volumes de trabalho graváveis).
4. **PostgreSQL dos alunos**:
   - banco dedicado no host ou serviço gerenciado, sem porta pública;
   - **uma credencial e um schema (ou banco) por acadêmico**, com privilégio mínimo apenas no próprio schema; o professor tem acesso de leitura/administração;
   - dados fictícios por padrão; qualquer dado real exige avaliação de privacidade/LGPD.
5. **Airflow**:
   - permanece uma ferramenta administrativa do professor, em rede interna ou VM separada, acessível apenas por VPN/bastião ou proxy autenticado com allowlist;
   - nunca expor a interface web, o banco de metadados ou o Redis diretamente na internet;
   - se necessário para a turma, publicar apenas uma visão de leitura ou dashboards derivados, nunca o ambiente de execução.
6. **Observabilidade e backups**:
   - logs do proxy, Hub e containers centralizados;
   - métricas de CPU, memória, disco e número de servidores ativos;
   - alertas para falhas de autenticação, disco cheio e indisponibilidade;
   - backup criptografado dos volumes dos alunos e do banco dos alunos, com teste periódico de restauração;
   - política de retenção e remoção ao final do semestre.

## 4. Dimensionamento inicial

Estimativa para 30 acadêmicos com notebooks de pequeno a médio porte (Pandas/Scikit-learn):

| Recurso | Estimativa |
| --- | --- |
| Por container de aluno | 1–2 vCPU, 2–4 GB de RAM (limite máximo), 5–10 GB de disco |
| VM do JupyterHub/DockerSpawner | 16 vCPU, 64 GB de RAM, 500 GB SSD (ou discos separados para sistema e dados) |
| Imagem base | `datalab/jupyter` pré-baixada no host para acelerar o *spawn* |
| Rede | 100 Mbps+; acesso ao registro de imagens apenas na construção/atualização |
| Overcommit | Moderado; monitorar uso real e ajustar limites; usar culler para reduzir picos |

Os valores são um ponto de partida para teste de carga, não uma garantia. Meça o consumo real com uma turma piloto antes de fixar cotas definitivas. O Airflow pode ficar em uma VM separada (por exemplo, 4 vCPU, 8 GB de RAM) ou em um ambiente administrativo já existente.

## 5. Segurança e conformidade

- **Superfície de ataque mínima:** somente 443/tcp público no proxy. SSH administrativo restrito a VPN/bastião/chaves.
- **TLS e cabeçalhos:** HSTS, CSP adequada ao JupyterLab, `X-Content-Type-Options`, `Referrer-Policy`, limites de tamanho de requisição.
- **Autenticação forte:** SSO institucional, MFA, allowlist de usuários/grupos, sessões com expiração e revogação.
- **Isolamento:** containers sem privilégios, sem Docker socket, com limites e políticas de rede; idealmente separar redes de alunos, banco e administração.
- **Segredos:** gerenciador de segredos (Vault, Secrets Manager, SOPS+age etc.); nunca no Git ou em imagens.
- **Cadeia de suprimentos:** imagens fixadas por digest/tag imutável, varredura de vulnerabilidades, builds no CI e publicação em registro institucional.
- **Banco:** sem exposição pública, credenciais individuais, backups criptografados, auditoria de acessos administrativos.
- **Privacidade:** dados fictícios por padrão; uso de dados reais somente com base legal e aprovação institucional.
- **Resposta a incidentes:** contatos, procedimento de revogação de credenciais, isolamento de containers, preservação de logs e comunicação.

## 6. Implantação em fases

### Fase 1 — Laboratório local consolidado (atual)

- Docker Compose reproduzível, ETL idempotente, DAG, notebook, testes e documentação.
- Uso em sala de aula presencial ou demonstração controlada pelo professor.

### Fase 2 — Piloto online com DockerSpawner

1. Provisionar VM Linux dedicada com Docker e JupyterHub.
2. Publicar a imagem `datalab/jupyter` em registro institucional com tag imutável.
3. Configurar autenticação institucional, proxy reverso com TLS, allowlist da turma e, se desejado, o portal estático como página inicial autenticada.
4. Configurar DockerSpawner com limites, volumes individuais, conteúdo do curso somente leitura e culler.
5. Criar banco PostgreSQL dos alunos com credenciais/schemas individuais (por exemplo, um schema `sandbox_<usuario>` por aluno e leitura no schema acadêmico comum); se o pgAdmin for usado por alunos, provisionar contas individuais via SSO e nunca compartilhar a conta administrativa.
6. Configurar backups, logs e alertas.
7. Executar teste de carga com 30 sessões simultâneas e revisão de segurança.
8. Realizar o piloto com um grupo reduzido antes da turma completa.

### Fase 3 — Endurecimento e escala

- Migrar para Kubernetes/KubeSpawner se houver requisito de alta disponibilidade ou plataforma institucional.
- Adicionar quotas, políticas de rede, imagem assinada, automação de atualização e testes de restauração.
- Integrar com o sistema de gestão da turma (lista de usuários) e dashboards de uso.

## 7. Critérios de aceite para entrar em produção

- [ ] Um acadêmico não consegue acessar arquivos, processos, volumes ou banco de outro.
- [ ] Acesso somente por HTTPS, com SSO institucional e allowlist.
- [ ] Airflow, bancos, Redis e Docker API inacessíveis pela internet.
- [ ] Limites de CPU/memória/disco e culler funcionando.
- [ ] Backup e restauração testados.
- [ ] Teste de carga com 30 usuários simultâneos aprovado.
- [ ] Imagens fixadas e processo de atualização/rollback documentado.
- [ ] Revisão de segurança e de privacidade (LGPD) aprovada pela instituição.
- [ ] Procedimento de incidentes e contatos definidos.

## 8. O que ainda precisa ser implementado

Este repositório **não** inclui, nesta etapa:

- configuração do JupyterHub, DockerSpawner ou KubeSpawner;
- manifesto Kubernetes/Helm ou infraestrutura como código da VM;
- proxy reverso com TLS e integração com provedor de identidade;
- provisionamento automático de credenciais/schemas por acadêmico;
- backups, monitoramento e culler configurados.

Esses itens devem ser implementados em um repositório ou módulo de infraestrutura separado, após a definição dos recursos institucionais, reutilizando a imagem `datalab/jupyter`, o pacote `datalab` e os princípios de segurança aqui descritos.

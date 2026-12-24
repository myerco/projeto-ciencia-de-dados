# Guia do aluno

Bem-vindo(a) ao **DataLab**! Este laboratório reúne, em containers Docker, um ambiente de Ciência de Dados com JupyterLab, PostgreSQL, pgAdmin, Apache Airflow e um pacote Python didático. Todos os dados usados aqui são **fictícios**.

## 1. Acessando o laboratório

O professor informará o endereço do ambiente e as credenciais. No uso local, os endereços são:

- **Portal (página inicial):** <http://localhost:8000> — reúne os links de todas as ferramentas, uma trilha sugerida e a documentação.
- **JupyterLab:** <http://localhost:8888/lab> — informe o token ou abra `http://localhost:8888/lab?token=<TOKEN>`.
- **pgAdmin (aluno):** <http://localhost:5050> — entre com o e-mail e a senha de aluno fornecidos pelo professor; você verá apenas a conexão **DataLab — Aluno**.
- **Airflow (para observar as DAGs):** <http://localhost:8080> — use usuário e senha fornecidos pelo professor.
- **PostgreSQL dos alunos:** `localhost:5433`, banco `datalab`, usuário `datalab_student` (senha fornecida pelo professor).

> **Não compartilhe seu token nem suas credenciais.** O portal não pede login e não contém senhas; ele apenas aponta para os serviços locais. No ambiente local, o JupyterLab é de usuário único; no ambiente online, cada acadêmico terá seu próprio ambiente por meio do JupyterHub.

### Seu papel no banco de dados

Como aluno, você usa o papel **`datalab_student`**, tanto no JupyterLab quanto no pgAdmin:

- pode **consultar** (somente leitura) o schema `academic`, incluindo `academic.student_performance`;
- pode **criar, alterar e apagar tabelas** no schema `sandbox`, que é o seu espaço de experimentos;
- **não pode** alterar ou apagar dados de `academic`, criar tabelas em `academic` nem criar novos bancos de dados.

O JupyterLab já conecta automaticamente com esse papel. No pgAdmin, a conexão **DataLab — Aluno** também usa `datalab_student`.

## 2. Conhecendo o JupyterLab

Ao abrir o JupyterLab, você verá as pastas:

| Pasta | Conteúdo | Pode alterar? |
| --- | --- | --- |
| `notebooks/` | Notebooks didáticos, incluindo `01_ciencia_de_dados_com_dados_ficticios.ipynb` | Sim |
| `data/raw/` | Base fictícia `student_performance.csv` | Melhor não alterar diretamente; use o gerador |
| `data/processed/` | Espaço para salvar resultados dos seus exercícios | Sim |
| `sql/` | Scripts SQL de exemplo | Não (somente leitura) |

O pacote Python `datalab` já está instalado no ambiente e pode ser importado nos notebooks e terminais:

```python
from datalab.config import get_raw_data_file
from datalab.db import connect
from datalab.queries import course_summary

print(get_raw_data_file())
print(course_summary("2026.2"))
```

## 3. Executando o notebook principal

1. Abra `notebooks/01_ciencia_de_dados_com_dados_ficticios.ipynb`.
2. Execute as células em ordem com **Run → Run All Cells** (ou `Shift+Enter` célula a célula).
3. Leia os textos explicativos e os comentários no código.
4. Se o professor já tiver executado a DAG `datalab_etl_pipeline`, a última seção consultará o PostgreSQL dos alunos. Caso contrário, ela exibirá um aviso e você poderá rodar o restante normalmente.

O notebook cobre:

- leitura e validação da base fictícia;
- estatísticas descritivas e indicadores por curso/semestre;
- gráficos de taxa de aprovação e distribuição de notas;
- classificação de aprovação com regressão logística;
- consultas SQL parametrizadas ao PostgreSQL.

## 4. Acessando o banco de dados dos alunos

O banco fica em um container separado do banco de metadados do Airflow. O schema didático é `academic` (somente leitura para você) e o seu espaço de prática é o schema `sandbox`.

### Pelo pgAdmin (interface visual)

1. Abra <http://localhost:5050> e entre com a conta de aluno fornecida pelo professor.
2. No menu lateral, expanda **Servers → DataLab → DataLab — Aluno → Databases → datalab → Schemas**.
3. Explore `academic` e a tabela `academic.student_performance`, ou abra a **Query Tool** para escrever SQL.
4. Para criar suas próprias tabelas, use o schema `sandbox` (por exemplo, `CREATE TABLE sandbox.minha_tabela (...)`).

Se a conexão “DataLab — Aluno” não aparecer, peça ao professor para executar `docker compose up -d pgadmin-users` ou adicione uma conexão com: host `students-db`, porta `5432`, banco `datalab`, usuário `datalab_student` e a senha de aluno.

### Pelo Python (recomendado nos notebooks)

```python
from datalab.db import connect

# SQL parametrizado: o valor do semestre é enviado separadamente da consulta.
with connect() as connection:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT course, COUNT(*) AS estudantes, ROUND(AVG(final_score), 2) AS media
            FROM academic.student_performance
            WHERE semester = %s
            GROUP BY course
            ORDER BY course
            """,
            ("2026.2",),
        )
        for row in cursor.fetchall():
            print(row)
```

### Criando tabelas no sandbox

O `search_path` do usuário aluno começa por `sandbox`; portanto, um `CREATE TABLE` sem schema cai nesse espaço. Você também pode usar o nome explícito:

```python
from datalab.db import connect

with connect() as connection:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS sandbox.minha_tabela (
                id INTEGER PRIMARY KEY,
                descricao TEXT NOT NULL
            )
            """
        )
        cursor.execute(
            "INSERT INTO sandbox.minha_tabela (id, descricao) VALUES (%s, %s)",
            (1, "primeiro registro"),
        )
        cursor.execute("SELECT id, descricao FROM sandbox.minha_tabela ORDER BY id")
        print(cursor.fetchall())
```

Se você tentar criar uma tabela em `academic` ou alterar `academic.student_performance`, o PostgreSQL responderá com `permission denied` — isso é esperado e faz parte do aprendizado sobre privilégios.

### Por outras ferramentas gráficas (DBeaver etc.)

- Host: `localhost` (ou o endereço informado pelo professor)
- Porta: `5433`
- Banco: `datalab`
- Usuário: `datalab_student`
- Senha: fornecida pelo professor
- Schemas: `academic` (leitura) e `sandbox` (leitura/escrita)

A criação de novos bancos de dados é permitida apenas ao professor, pela conexão administrativa.

### Pelo terminal do JupyterLab

```bash
psql "host=students-db port=5432 dbname=datalab user=datalab_student" -c "\dt academic.*"
```

O `psql` pode não estar instalado na imagem do Jupyter; nesse caso, use Python ou o pgAdmin.

> **Nunca** monte consultas concatenando textos digitados pelo usuário. Use sempre parâmetros (`%s` com Psycopg). Além de evitar injeção de SQL, isso torna o código mais legível e seguro.

## 5. Regras de convivência e segurança

- **Não insira dados pessoais reais** de estudantes, colegas, familiares ou de sistemas institucionais. Use apenas dados fictícios ou anonimizados.
- Não tente acessar o banco de metadados do Airflow, nem containers, nem credenciais de outros serviços.
- Não use a conta administrativa do professor no pgAdmin nem tente contornar as permissões do papel `datalab_student` (por exemplo, criar bancos ou escrever em `academic`).
- Não execute `docker compose down -v` nem apague volumes: isso apaga os dados de todos.
- Não altere as DAGs nem os dados de `academic` durante as atividades, a menos que o professor solicite.
- Não exponha o JupyterLab, o pgAdmin ou o Airflow diretamente na internet.
- Ao encontrar um problema de segurança, avise imediatamente o professor.

## 6. Exercícios propostos

1. **Qualidade dos dados:** insira temporariamente uma linha inválida em uma cópia do CSV (por exemplo, frequência `1.2`) e verifique como o pipeline reage.
2. **Regra de negócio:** altere a regra de aprovação para exigir frequência mínima de 80% e compare a taxa de aprovação.
3. **Visualização:** crie um gráfico comparando a média de notas entre os semestres de cada curso.
4. **Modelagem:** substitua a regressão logística por uma árvore de decisão e compare acurácia e matriz de confusão.
5. **SQL parametrizado:** escreva uma consulta que receba o semestre como parâmetro e retorne os cinco estudantes com maior nota final.
6. **Idempotência:** execute a DAG mais de uma vez e comprove que a quantidade de registros não aumenta.
7. **Ética:** escreva um parágrafo explicando por que o modelo do notebook não deve ser usado para decisões reais sobre estudantes.
8. **Privilégios:** pelo pgAdmin, tente inserir uma linha em `academic.student_performance` e depois crie uma tabela com o mesmo conteúdo em `sandbox`. Explique a diferença entre os resultados.
9. **Modelagem no sandbox:** crie em `sandbox` uma tabela normalizada com estudantes e outra com notas por semestre, relacione-as com chave estrangeira e escreva uma consulta com `JOIN`.

## 7. Problemas comuns

| Problema | O que fazer |
| --- | --- |
| O Jupyter pede token e não aceito o valor | Copie novamente o token informado pelo professor e use `http://localhost:8888/lab?token=<TOKEN>`. |
| `ModuleNotFoundError: No module named 'datalab'` | Você está executando o notebook fora do ambiente do laboratório. Use o JupyterLab do container ou defina `PYTHONPATH` apontando para `src/`. |
| A seção de banco do notebook mostra aviso | O ETL ainda não foi executado ou o banco está indisponível. Peça ao professor para executar a DAG `datalab_etl_pipeline`. |
| `permission denied` ao escrever em `academic` | Comportamento esperado: o papel `datalab_student` é somente leitura em `academic`. Crie suas tabelas em `sandbox`. |
| A conta de aluno não vê a conexão “DataLab — Aluno” no pgAdmin | Peça ao professor para executar `docker compose up -d pgadmin-users`; depois recarregue a página do pgAdmin. |
| O pgAdmin não aceita o login do aluno | Confirme o e-mail e a senha de aluno fornecidos pelo professor (não use a conta do professor). Se aparecer “Your account is locked”, peça ao professor para executar `docker compose up -d --force-recreate pgadmin-users`. |
| O kernel reinicia ou fica lento | Feche kernels não utilizados no painel lateral do JupyterLab e tente novamente. |
| `FileNotFoundError` para o CSV | Verifique se está executando o notebook a partir da pasta `notebooks/` e se o arquivo `data/raw/student_performance.csv` existe. |
| Alterei um arquivo e a mudança não aparece | Confirme que salvou o arquivo e, se necessário, recarregue a página do JupyterLab. |

Em caso de dúvidas, consulte o professor ou a documentação do projeto em [`README.md`](../README.md).

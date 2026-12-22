# Dados do DataLab

Todos os dados deste diretório são **fictícios e anonimizados**. Não há nomes, matrículas, documentos ou qualquer informação pessoal real. Os códigos de estudante (`EST-0001`, `EST-0002` etc.) são identificadores sintéticos.

## Estrutura

```text
data/
├── raw/
│   └── student_performance.csv   # base bruta fictícia (versionada, 120 registros)
└── processed/                    # saídas de exercícios e análises (ignorado pelo Git, exceto .gitkeep)
```

## Base bruta: `data/raw/student_performance.csv`

A base contém 60 estudantes fictícios, cada um com registros em dois semestres (`2026.1` e `2026.2`), distribuídos em três cursos. Total: 120 linhas.

| Coluna | Tipo | Descrição | Intervalo esperado |
| --- | --- | --- | --- |
| `student_code` | texto | Código fictício do estudante | `EST-0001` a `EST-0060` |
| `course` | texto | Curso fictício | `Ciência de Dados`, `Engenharia de Dados`, `Sistemas de Informação` |
| `semester` | texto | Semestre letivo | `2026.1`, `2026.2` |
| `study_hours` | decimal | Horas de estudo semanais (fictícias) | 1,0 a 20,0 |
| `attendance_rate` | decimal | Frequência relativa (0 a 1) | 0,35 a 1,0 |
| `previous_score` | decimal | Nota anterior (0 a 100) | 20,0 a 98,0 |
| `final_score` | decimal | Nota final (0 a 100) | 15,0 a 100,0 |

A chave natural de um registro é `(student_code, semester)`.

## Como os dados são gerados

O script `scripts/generate_sample_data.py` cria a base de forma determinística:

```bash
python scripts/generate_sample_data.py
python scripts/generate_sample_data.py --students 90 --seed 7
```

- Semente padrão: `42`. A mesma semente produz exatamente o mesmo CSV.
- Cada estudante recebe uma "habilidade latente" aleatória que influencia horas de estudo, frequência, nota anterior e nota final, com ruído para evitar separação perfeita.
- O teste `tests/test_generate_sample_data.py` verifica que o CSV versionado é reproduzido pelo gerador e que há exemplos das duas classes (aprovado/reprovado) para o exercício de classificação.

## Tabela carregada pelo ETL

O pipeline ETL grava os dados transformados no PostgreSQL de dados dos alunos, no schema `academic`, tabela `student_performance`:

| Coluna | Tipo PostgreSQL | Descrição |
| --- | --- | --- |
| `student_code` | `VARCHAR(20)` | Código fictício (parte da chave primária) |
| `semester` | `VARCHAR(10)` | Semestre (parte da chave primária) |
| `course` | `VARCHAR(100)` | Curso fictício |
| `study_hours` | `NUMERIC(6,2)` | Horas de estudo semanais |
| `attendance_rate` | `NUMERIC(6,4)` | Frequência relativa (0 a 1) |
| `previous_score` | `NUMERIC(5,2)` | Nota anterior |
| `final_score` | `NUMERIC(5,2)` | Nota final |
| `score_change` | `NUMERIC(6,2)` | `final_score - previous_score` |
| `approved` | `BOOLEAN` | `final_score >= 60` **e** `attendance_rate >= 0.75` |
| `performance_level` | `VARCHAR(10)` | `high` (nota >= 80), `medium` (nota >= 60) ou `low` |
| `updated_at` | `TIMESTAMPTZ` | Data/hora da última carga/atualização |

Restrições (`CHECK`) no banco validam intervalos de notas, frequência, horas de estudo e valores de `performance_level`. A carga usa `UPSERT` pela chave primária, portanto é idempotente.

## Regras de qualidade e privacidade

- Nunca adicione dados pessoais reais de estudantes neste diretório.
- Para atividades com dados próprios, use apenas bases fictícias ou anonimizadas e documente a origem.
- Se precisar alterar o esquema, atualize o gerador, o transformador, a carga, os testes e este documento.
- `data/processed/` é destinado a saídas de exercícios e não é versionado (exceto o arquivo `.gitkeep`).

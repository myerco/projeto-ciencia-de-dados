-- =============================================================================
-- DataLab — inicialização do PostgreSQL de dados dos alunos
-- =============================================================================
-- Este script é executado automaticamente pelo container students-db apenas
-- na primeira criação do volume de dados. Ele cria o schema didático usado
-- pelo pipeline ETL. As tabelas são criadas de forma idempotente pelo próprio
-- código de carga (src/datalab/etl/load.py), que também aplica os UPSERTs.
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS academic AUTHORIZATION CURRENT_USER;

COMMENT ON SCHEMA academic IS
    'Schema didático do DataLab com dados acadêmicos fictícios.';

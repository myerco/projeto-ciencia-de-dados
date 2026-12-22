# Imagem oficial Jupyter Docker Stacks fixada por data (recomendação oficial).
ARG BASE_IMAGE=quay.io/jupyter/scipy-notebook:2026-12-15
FROM ${BASE_IMAGE}

# Instala as versões fixadas das bibliotecas de Ciência de Dados e do driver PostgreSQL.
COPY --chown=${NB_UID}:${NB_GID} infrastructure/jupyter/requirements.txt /tmp/requirements.txt

RUN pip install --no-cache-dir --requirement /tmp/requirements.txt && \
    fix-permissions "${CONDA_DIR}" && \
    fix-permissions "/home/${NB_USER}"

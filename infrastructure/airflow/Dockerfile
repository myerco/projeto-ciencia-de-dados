# Imagem oficial do Airflow com Python fixado (o padrão pode mudar entre releases).
FROM apache/airflow:3.4.1-python3.12

ARG AIRFLOW_VERSION=3.4.1
ARG PYTHON_VERSION=3.12

USER airflow

# Instala as dependências do ETL usando as constraints oficiais do Airflow.
# Isso evita que o pip altere a versão do próprio Airflow ou de seus providers.
COPY infrastructure/airflow/requirements.txt /tmp/requirements.txt

RUN pip install --no-cache-dir \
        --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt" \
        --requirement /tmp/requirements.txt

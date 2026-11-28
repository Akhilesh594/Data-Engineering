FROM apache/airflow:3.1.7-python3.12
USER root
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && mkdir -p /opt/de01-dbt /opt/de01-gx && chown airflow:root /opt/de01-dbt /opt/de01-gx
USER airflow
RUN pip install --no-cache-dir "apache-airflow==3.1.7" psycopg2-binary \
    --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.1.7/constraints-3.12.txt
RUN python -m venv /opt/de01-dbt \
    && env -u PIP_CONSTRAINT -u PIP_REQUIREMENT PIP_USER=false /opt/de01-dbt/bin/pip install --no-cache-dir "dbt-core==1.9.8" "dbt-postgres==1.9.1"
RUN python -m venv /opt/de01-gx \
    && env -u PIP_CONSTRAINT -u PIP_REQUIREMENT PIP_USER=false /opt/de01-gx/bin/pip install --no-cache-dir \
       "great-expectations==0.18.22" "numpy==1.26.4" "pandas==2.1.4" "psycopg2-binary==2.9.10"

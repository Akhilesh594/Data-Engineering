FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates
RUN pip install --no-cache-dir "dbt-core==1.9.8" "dbt-postgres==1.9.1"
WORKDIR /project
ENTRYPOINT ["dbt"]

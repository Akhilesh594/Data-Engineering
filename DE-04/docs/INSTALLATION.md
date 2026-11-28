# Installation and clean-machine setup

This is the recreation procedure, not evidence that a clean-machine installation has already passed. Existing users should follow TECHNICAL_CHECKS.md without recreating services. The documentation pack must eventually accompany the full source; it cannot run the platform alone.

## 1. Prerequisites and source layout

Install Git, Python 3.11, Docker Desktop with Linux containers/WSL2, and enough CPU/RAM for Airbyte. Keep data and local runtime state on persistent storage. Obtain the Olist CSVs from Kaggle under the dataset's applicable license; do not put the source records in the public code repository.

Place the verified source in one project directory with `olist_analytics/`, `orchestration/`, `feature_platform/`, and the dashboard builder. Keep the three virtual environments at that directory's root because the current Dagster implementation resolves those paths. The working original expects Windows `Scripts` executable paths.

## 2. Separate Python environments

From the full project root, run these only on a new setup:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install 'dbt-core==1.12.7' 'dbt-bigquery==1.12.3'
python -m venv .venv-dagster
.\.venv-dagster\Scripts\python.exe -m pip install -r orchestration\requirements.txt
python -m venv .venv-feast
.\.venv-feast\Scripts\python.exe -m pip install 'feast[gcp]==0.68.0'
.\.venv\Scripts\python.exe -m pip check
.\.venv-dagster\Scripts\python.exe -m pip check
.\.venv-feast\Scripts\python.exe -m pip check
```

Check each command's exit status before proceeding. These are top-level version pins, not a complete transitive lockfile. The existing installation uses Python 3.11.9; document any variation and verify it rather than silently upgrading.

## 3. PostgreSQL source

For a FRESH machine with no conflicting container/port, an illustrative PostgreSQL setup is:

```powershell
$dbSecret = Read-Host 'Choose a local PostgreSQL password' -AsSecureString
$env:POSTGRES_PASSWORD = ([System.Net.NetworkCredential]::new('', $dbSecret)).Password
docker run -d --name nexvia-postgres -e POSTGRES_USER=nexvia -e POSTGRES_DB=retail_source -e POSTGRES_PASSWORD -p 127.0.0.1:5432:5432 -v nexvia-pgdata:/var/lib/postgresql/data postgres:17
Remove-Item Env:POSTGRES_PASSWORD
```

Do not run this against an existing installation or delete its volume. Retain the chosen password privately. The database login is separate from Windows/Google/Airbyte credentials.

Create schema `raw`. Using pgAdmin or psql, create each table with the CSV header names, using text columns for this raw stage. Import as UTF-8 CSV with headers and proper double-quote escaping; review messages can include embedded newlines. Preserve postal codes as text. dbt performs analytical casting downstream.

| CSV file | `raw` table | Original row count |
|---|---|---:|
| olist_orders_dataset.csv | orders | 99,441 |
| olist_customers_dataset.csv | customers | 99,441 |
| olist_order_items_dataset.csv | order_items | 112,650 |
| olist_order_payments_dataset.csv | order_payments | 103,886 |
| olist_order_reviews_dataset.csv | order_reviews | 99,224 |
| olist_products_dataset.csv | products | 32,951 |
| olist_sellers_dataset.csv | sellers | 3,095 |
| olist_geolocation_dataset.csv | geolocation | 1,000,163 |
| product_category_name_translation.csv | category_translation | 71 |

For psql CSV import, use `\copy raw.table_name FROM 'local-file-path' WITH (FORMAT csv, HEADER true)` after creating the matching columns. With Docker, that path must exist where the psql client is running; a host path is not automatically a container path. Confirm actual row counts, not physical text-line counts.

## 4. BigQuery and credentials

Create/use a Google Cloud project and US datasets `olist_raw`, `olist_analytics`, and `olist_feast_work`. Use a dedicated Google service account with job execution permission and dataset-scoped read/write permissions needed by Airbyte/dbt/Feast. Keep its JSON key outside the repository and do not expose it in screenshots. Sandbox quotas and expiration apply; keep source/rebuild code independently.

The working original uses `retail-data-platform-514710`. For another project, update it consistently in:

- `olist_analytics/models/staging/sources.yml` database.
- dbt profile project/dataset/location.
- Feast feature_store.yaml offline project/billing project.
- Customer and product feature definitions' source table paths.
- `feature_platform/run_feast_demo.py` PROJECT.
- Dashboard builder PROJECT and any manual verification SQL.
- Any installer payload that would rewrite those files later.

The local publication-preparation checkout introduced environment configuration; do not assume those changes also exist in the working original. Establish which source version you are reproducing and test it end to end.

Create a private `profiles.yml` in a chosen profile directory:

```yaml
olist_analytics:
  target: dev
  outputs:
    dev:
      type: bigquery
      method: service-account
      project: YOUR_PROJECT_ID
      dataset: olist_analytics
      location: US
      threads: 2
      keyfile: "{{ env_var('GOOGLE_APPLICATION_CREDENTIALS') }}"
```

Set `GOOGLE_APPLICATION_CREDENTIALS` to the external key path and `DBT_PROFILES_DIR` to that profile directory. Never commit the populated profile. Run dbt debug and correct its actual errors before starting a pipeline.

## 5. Airbyte

Use the [official abctl quickstart](https://docs.airbyte.com/platform/using-airbyte/getting-started/oss-quickstart). The demonstrated platform version was 2.5.0; abctl/Helm chart version and Airbyte platform version are different. Record the installed versions and verify compatibility rather than blindly choosing latest.

Create the PostgreSQL source and BigQuery destination. In the local Docker arrangement, source host is `host.docker.internal`, port 5432, database retail_source, schema raw, and the chosen DB login. Destination namespace/dataset is `olist_raw`, location US. Select the nine tables with Full Refresh/Overwrite and Manual schedule. Dagster supplies the trigger.

Record the new connection ID. The working original has a connection constant in `orchestration/airbyte_client.py`; replace it with the ID of YOUR connection. Airbyte application Client-ID/Client-Secret are separate from the source database password and UI login. Supply them through the launcher prompts or process environment.

## 6. Metabase

Use a persistent local Metabase installation compatible with the demonstrated v0.65 API. Its container listens on port 3000; the working host UI uses port 3001. Preserve its application database. H2 is suitable for a local demonstration; production migration to a supported external application database is separate work.

Create a BigQuery connection with the correct project, billing project, and dataset `olist_analytics`. Do not assume its Metabase connection ID is always 2. To recreate the demonstrated dashboards manually:

1. Connect Metabase to the BigQuery dataset olist_analytics.
2. Create questions using the metric definitions in
   docs/METRIC_DEFINITIONS.md.
3. Arrange the questions into two dashboards:
   Sales Overview and Marketplace Breakdown.
4. Compare the layouts with the screenshots in evidence/Screenshots/.

The dashboards are stored in Metabase's application database.
Screenshots are included in the repository; an automated dashboard
creation script is not included.

## 7. Validate, build, and document

Follow TECHNICAL_CHECKS.md. Validate definitions and offline tests first. Start the existing launcher and materialize all five assets once. Inspect all dbt/Feast results, then dashboards and schedule behavior. A dependency installation alone is not end-to-end success.

Optional dbt-generated model site, after successful connection setup:

```powershell
.\.venv\Scripts\dbt.exe docs generate --project-dir .\olist_analytics
.\.venv\Scripts\dbt.exe docs serve --project-dir .\olist_analytics --port 8080
```

The generated site reflects metadata currently present in dbt YAML and may also include tutorial models still present locally. The complete human-readable production dictionary is MODEL_DICTIONARY.md. Adding descriptions to dbt YAML must merge into existing model entries without duplicating resource definitions or removing tests; this pack does not silently rewrite those files.

Do not commit generated manifests/catalogs/logs without reviewing their project paths, SQL, and metadata. The default final evidence should be sanitized aggregates and reviewed screenshots, not a dump of every runtime file.

## Clean-machine acceptance

Record Python/package versions, source row counts, connection settings without passwords, successful five-stage execution, current tests, both Feast entities, and both rendered dashboards. Retain actual timings. Until that reproduction is performed, mark it pending rather than claiming universal reproducibility.

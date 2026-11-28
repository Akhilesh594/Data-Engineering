# DataHub operations and reproducibility

## Verified configuration

Quickstart server reported v1.6.0.4. Both UI sources use ingestion CLI 1.6.0.17.
The Windows CLI 1.6.0 quickstart resolved a v1.6.0.4 image/Compose plan. Its initial
disk check failed with NoneType.decode under the host's Docker logging behavior;
a local compatibility fix forced json-file logging for only the temporary check
container. This was not a warehouse failure or a reason to reset Docker.

The PostgreSQL connector originally failed installing sqlglotc 30.8.0. The UI CLI
override1.6.0.17 installed sqlglot 30.12.0 / sqlglotc 30.12.0 and succeeded. Server
version and ingestion-CLI version are separate; this solution does not require
replacing the entire server stack.

## First-time DataHub CLI setup on Windows

Prerequisites:
- Docker Desktop running Linux containers.
- Python 3.11 installed.
- PowerShell opened in the DE-01 project folder.
- Internet access for package and container downloads.

Create a local Python environment:

```powershell
py -3.11 -m venv .venv-datahub
```

Install the DataHub CLI used for this project's quickstart:

```powershell
.\.venv-datahub\Scripts\python.exe -m pip install "acryl-datahub==1.6.0"
```

Start the DataHub quickstart:

```powershell
.\.venv-datahub\Scripts\python.exe -m datahub docker quickstart --version v1.6.0
```

The project's observed quickstart server version was v1.6.0.4.
First startup may take several minutes.

Open http://localhost:9002.

For this local quickstart, the default username and password are
both `datahub`. Configure authentication before exposing it publicly.

The `.venv-datahub` folder is a local environment and is excluded
from GitHub.

## Existing stack startup

From DE-01, with the existing Windows virtual environment:

```powershell
.\.venv-datahub\Scripts\python.exe -m datahub docker quickstart --version v1.6.0
```

For a new machine, create the venv/install the CLI per official quickstart and
inspect actual version dependencies. Do not blindly copy the old local package
patch to a different release. Initial quickstart downloads multiple large images.

Open http://localhost:9002. The default LOCAL quickstart login is datahub/datahub;
replace authentication before any shared deployment. Quickstart has its own
Compose project/network/volumes, not DE-01's warehouse or broker.

## Warehouse source

Connect the actions container to DE-01's network:

```powershell
docker network connect nexvia-de01_default datahub-datahub-actions-quickstart-1
```

Already-connected is not a failure requiring deletion. Recreating the actions
container can lose this additional network connection; reconnect it then.
Use warehouse:5432, username/database warehouse and the local demo password from
compose.yaml. The host's127.0.0.1:55432 address is not the ingestion container's
localhost. Create a DataHub Secret for credentials before sharing configurations.

Schemas allowed: raw_northwind, cdc_northwind, de01_staging,
de01_intermediate, de01_marts. Tables/views on; profiling off; schedule manual.
Use the example datahub/warehouse.recipe.yml and replace its secret reference
with a DataHub Secret named DE01_WAREHOUSE_PASSWORD.

## dbt source and artifact refresh

Recipe: datahub/dbt.recipe.yml. UI name: DE01 dbt Lineage. CLI override1.6.0.17.
Do not use Windows paths in a Linux ingestion container.

The supplied Refresh-DataHubArtifacts.ps1 obtains the latest successful mart
verification directory from audit.airflow_dbt_runs and copies its target manifest
and catalog out of Airflow and into /tmp/de01-dbt in the actions container.
It validates JSON and checks that every model is in the catalog. It cannot prove
the warehouse has not changed since those artifacts were created.

```powershell
powershell -ExecutionPolicy Bypass -File .\Refresh-DataHubArtifacts.ps1
```

If deliberately importing the separate manual runner's artifacts instead:

```powershell
powershell -ExecutionPolicy Bypass -File .\Refresh-DataHubArtifacts.ps1 -UseManualArtifacts
```

After the copy, run the dbt source in DataHub. Artifacts under the actions
container's/tmp are temporary: refresh after recreating the container. The helper
keeps a host copy in ignored datahub/artifacts; it does not change source files
or run transformations. Airflow must have completed a successful verified run
first for the default mode. It can be stopped while docker cp reads its files.

## Warnings and accepted lineage

The first accepted dbt import reported 22 assets and three warning categories:
naming preservation, missing catalog node for an operation, and unsupported
column-lineage SQL for the same on-run-start DO block. All 9 model parses succeeded.
The new recipe explicitly preserves identifier case with
convert_urns_to_lowercase:false. This removes naming ambiguity without switching
existing identities; do not claim the next run warning-free until observed.
Keep the guard SQL. Do not disable all column lineage merely to hide its warning.

The graph visibly links int_order_lines → fact_sales → three summaries.
It also represents dbt/PostgreSQL sibling entities; their two logos do not mean
duplicate physical business tables were created. Upstream staging/source nodes
can be expanded. Direct source-PostgreSQL→Debezium→consumer lineage is not
automatically registered by this dbt recipe.

## Stopping DataHub

Use Docker Desktop to stop the DataHub project when not needed, without deleting
its volumes. Do not stop/delete the DE-01 warehouse as part of DataHub cleanup.
UI source recipes, metadata and lineage persist in DataHub storage. Temporary
artifact copies and an extra network attachment should be refreshed if containers
are recreated. Preserve the downloaded lineage image separately as demo evidence.

References:
- https://docs.datahub.com/docs/generated/ingestion/sources/dbt/
- https://docs.datahub.com/docs/generated/ingestion/sources/postgres/
- https://github.com/datahub-project/datahub/releases/tag/v1.6.0.5

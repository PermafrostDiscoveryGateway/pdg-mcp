# arcticdata-mcp

A [FastMCP](https://gofastmcp.com) server that exposes the [NSF Arctic Data Center](https://arcticdata.io)
DataONE REST API (`https://arcticdata.io/metacat/d1/mn/v2`) to MCP clients. Agents can search the catalog,
inspect datasets, and download raw data files. HTTP access is per-user, through Keycloak login.

All tools are **read-only** and only see **public** content.

Guides: [connecting from Claude, ChatGPT and Claude Code](docs/user-guide.md) (users) and
[Keycloak and deployment setup](docs/admin-guide.md) (admins).

## Quick start

```bash
uv sync
cp config.example.toml config.toml   # then set [auth] realm_url
uv run arcticdata-mcp                 # serves http://127.0.0.1:8000/mcp
```

On macOS 14 or older, `uv.lock` has no prebuilt netCDF4/rasterio wheels (only `macosx_15_0`), so `uv sync` builds
netCDF4 from source and fails without the netCDF C headers. Install them first (`brew install netcdf hdf5`) or run
the Docker image instead.

Connect Claude Code:

```bash
claude mcp add --transport http arcticdata http://127.0.0.1:8000/mcp   # then /mcp to sign in via Keycloak
```

Or from Python:

```python
from fastmcp import Client
async with Client("http://127.0.0.1:8000/mcp", auth="<keycloak-access-token>") as c:
    await c.call_tool("search_datasets", {"query": "permafrost"})
```

## Authentication

In HTTP mode every request must carry a Keycloak access token (`Authorization: Bearer <jwt>`). The server
verifies the signature against the realm's JWKS, plus issuer, expiry and (optionally) audience, and serves
OAuth discovery metadata so MCP clients can run the login flow themselves. Each user has their own Keycloak
account. Users can self-register but are rejected until an admin grants them the realm role in
`auth.required_role` (default `mcp-user`); revoke access by removing the role or disabling the user. Requests without a valid token get `401`. The server refuses to
start in HTTP mode without `auth.realm_url` unless you pass `--insecure`. `--transport stdio` runs locally for
a single client and skips auth.

Auth protects this MCP server only. The Arctic Data Center read endpoints are public and are called
anonymously, so no ADC credentials are involved.

## Configuration

See [config.example.toml](config.example.toml). Any key can be overridden with
`ARCTICDATA_MCP_<SECTION>_<KEY>`.

| Key | Default | Meaning |
|-----|---------|---------|
| `auth.realm_url` | — | Keycloak realm URL (required for HTTP) |
| `auth.base_url` | `http://127.0.0.1:8000` | Public URL of this server, for OAuth discovery |
| `auth.audience` | empty | Expected `aud` claim (skipped if empty) |
| `auth.required_role` | `mcp-user` | Realm role granted by an admin to approve a user (empty = any user) |
| `auth.required_scopes` | `openid` | Scopes the token must carry |
| `server.host` / `port` / `path` | `127.0.0.1` / `8000` / `/mcp` | HTTP listener |
| `downloads.max_inline_bytes` | 10 MiB | Largest file returned inline to the agent |
| `downloads.allow_server_save` | `false` | Allow `delivery="server"` to write files on the server host |
| `downloads.download_dir` | `./downloads` | Where server-side saves go |
| `profile.sample_bytes` | 5 MiB | Bytes `profile_file` reads in `scan="sample"` mode (for Parquet: column data read, on top of the footer) |
| `profile.max_full_bytes` | 100 MiB | Most bytes `profile_file` reads in `scan="full"` mode; bigger files are profiled up to this |
| `profile.max_columns` | `500` | Columns profiled per file (the rest are listed by name) |
| `profile.chunk_rows` | `100000` | Rows pandas parses at a time |
| `profile.max_distinct` / `top_values` | `1000` / `5` | Distinct values tracked per text column, and most common values reported |
| `profile.sentinels` | `-9999`, `-99999` | Numeric codes counted as missing, comma-separated in env vars |
| `profile.sample_blocks` / `sample_block_pixels` | `16` / `65536` | Rasters in `scan="sample"` mode: blocks read, spread over the image, and the pixels each window is grown to |
| `profile.max_full_pixels` | `25000000` | Raster pixels (times bands) read in `scan="full"` mode; bigger rasters are sampled |
| `profile.sample_values` | `20000` | Values read per NetCDF variable in `scan="sample"` mode, half from its start and half from its end |
| `profile.max_full_values` | `5000000` | NetCDF values read in total in `scan="full"` mode; the rest are sampled |
| `profile.timeout` | `120` | Seconds a raster, NetCDF or Parquet profile may take |
| `compare.files_per_schema` | `3` | Data files `compare_eml_vs_data` profiles per group of entities that share an attribute list |
| `compare.max_files` | `24` | Most files profiled in one comparison |
| `compare.budget` | `300` | Seconds after which `compare_eml_vs_data` starts no further files |
| `compare.bbox_tolerance` | `0.05` | Degrees data may stray outside the EML bounding box before it is flagged |
| `ratelimit.max_concurrent` | `6` | Global cap on in-flight requests to ADC (0 = unlimited) |
| `ratelimit.queue_timeout` | `30` | Seconds to wait for a free slot before failing |
| `ratelimit.per_user_rate` | `2.0` | Sustained tool calls per second per user (0 = unlimited) |
| `ratelimit.per_user_burst` | `20` | Back-to-back calls allowed before the per-user rate applies |
| `ratelimit.max_retries` | `3` | Retries on 429/502/503/504 from ADC |
| `ratelimit.retry_backoff` / `retry_max_delay` | `1.0` / `30` | Exponential backoff base and cap, in seconds |
| `ontology.bioportal_api_key` | empty | Optional BioPortal key; adds BioPortal ECSO search to variable lookups |
| `portals.portal_url` | `https://arcticdata.io/catalog/portals` | Base of portal web pages (`<portal_url>/<label>`) |
| `portals.cache_ttl` | `3600` | Seconds to cache the portal list and dataset counts (0 = no cache) |
| `portals.exclude_labels` | empty | Portal labels to hide, such as test or spam portals |
| `metadata.cache_max_chars` | `20000000` | Total characters of metadata documents cached for paging (a parsed document uses about 5-6x its size in memory; 0 = no cache) |
| `metadata.cache_ttl` | `600` | Seconds to keep a cached metadata document |

### Rate limiting

ADC does not rate-limit on its side, so this server limits itself. There are two layers:

- **Per user.** Each user gets a token bucket keyed on the Keycloak `sub` claim. The bucket holds `per_user_burst`
  calls and refills at `per_user_rate` per second. A tool call over the limit fails with a "retry in N s" error.
  Without auth (stdio or `--insecure`), all callers share one bucket.
- **Global.** At most `max_concurrent` requests are in flight to arcticdata.io at once, across all users. Other
  requests wait for up to `queue_timeout` seconds. Responses with 429/502/503/504 are retried with exponential
  backoff, and backing-off requests don't hold a slot.

`get_server_config` reports the active limits to agents. Limits are kept in memory per process, so with several
replicas the effective limits are multiplied by the replica count.

### How downloads reach the agent

`download_file` returns files up to `max_inline_bytes` **inline** as an MCP embedded resource: text for
CSV/XML/JSON, a base64 blob for anything else. For larger files it returns the direct
`/object/{pid}` URL with its size and checksum, plus a ready-made `curl` command. `preview_file` reads just
the first bytes or lines of any file, however large.

`profile_file` summarizes a data file for metadata enrichment, so an agent can compare what a file contains with
what its EML says. `scan="sample"` (default) reads part of the file and `scan="full"` reads up to the configured
limits; the result says whether it was `complete`. It supports four kinds of file; other formats (Excel,
archives) return `supported: false` for now.

- **Delimited text (CSV, TSV)** is streamed to a temporary file and parsed in chunks, so memory stays bounded. Per
  column it reports the guessed type, missing values, min/max/mean, distinct or example values and a guessed unit,
  plus a spatial and temporal extent inferred from latitude, longitude, date and year columns (matched by name, e.g.
  `lat`, `latitude`, `Lon`). Empty cells, `NA`/`null`/`NaN` and the sentinels `-9999` and `-99999` count as missing;
  sentinels are excluded from statistics but reported as `sentinel_count`. If the line under the header holds units
  (short labels above numeric columns) it is read as a units row, which replaces the name-based guess and may also
  declare a date format; `header_rows` overrides this (1 = names only). Date columns named like `processing_time`,
  `created` or `modified` are left out of the temporal extent and listed under `ignored_columns`. In sample mode only
  the first `sample_bytes` are read, so row counts are estimates and ranges cover just that part.
- **GeoTIFF and other TIFF rasters** are read over HTTP range requests, so even multi-GB files are fine. The result
  has the size, driver, CRS (or its definition if it has no EPSG code), pixel size, a latitude/longitude bounding box,
  tiling and overviews, tags, and per band the data type, nodata value, unit, description and scale/offset. These come
  from the file itself, not from guesses. Band statistics (min, max, mean, standard deviation, valid fraction, and the
  distinct values of classified rasters) come from sampled blocks spread over the image unless `complete`. A file with
  no CRS is reported as such.
- **NetCDF (classic and NetCDF-4)** is read with `netCDF4`. Files up to `profile.max_netcdf_download` (64 MiB) are downloaded to a temporary file first, because HDF5 reads in many small pieces and over HTTP each costs a round trip; larger files are read over HTTP range requests (usually fine, but slow for some NetCDF-4 layouts and then they may hit the timeout). The result has the dimensions,
  selected global attributes (title, Conventions, history, declared coverage, ...) and, per variable, the dtype,
  shape, units, long name, standard name, fill value, scaling and statistics (computed after masking fill values and
  applying scaling). Spatial and temporal extents come from the latitude, longitude and time variables, found by CF
  attributes or name, with CF time units decoded. Large variables are read from their start and their end in sample
  mode, so their statistics are estimates.
- **Parquet and GeoParquet** are read over HTTP range requests with `pyarrow`, so file size does not matter. The
  footer alone gives the schema, the exact row count and, for most columns, the null count and min/max of every row
  group, so those are exact for the whole file (`range_from: "footer"`). Column data are then read for what the footer
  lacks (mean, distinct values, examples, sentinel counts): up to `sample_bytes` of column chunks from a few row
  groups in sample mode, and up to `max_full_bytes` in full mode. When a column is read in full its range comes from
  the rows instead, with sentinels excluded. Dates stored as text are recognized. For GeoParquet the geometry columns
  are listed with their geometry types and CRS, and the bounding box in the file's metadata gives the spatial extent
  (reprojected to latitude/longitude if needed); the geometries themselves, usually most of the file, are not read.

Raster, NetCDF and Parquet profiles hold one upstream slot while they run and give up after `profile.timeout` seconds.

### Comparing EML with the data

`compare_eml_vs_data` checks a dataset's EML against what its data files contain. It reads the EML attribute lists,
profiles a few files per group of entities that share one (`files_per_schema`, default 3, spread evenly over the
group; `"all"` takes every file up to `compare.max_files`), and returns findings, most severe first. Each has a
severity (`error`, `warning`, `info`), a confidence in the data side, the EML and data values, and a `suggested_edit`
naming the EML element to change. Files are matched to entities by the PID in the entity's URL, then by file name.

| Finding | Meaning |
|---|---|
| `documented_column_missing`, `undocumented_column`, `no_attribute_list`, `name_mismatch`, `inconsistent_columns` | The attribute list and the columns disagree. Names match exactly, then ignoring case and spacing, then NetCDF leaf names, then by position for tables with the same column count |
| `type_mismatch`, `number_type_mismatch`, `outside_declared_bounds` | The declared scale, number type or bounds contradict the values |
| `unit_mismatch`, `missing_unit`, `unit_unverified` | Units differ after normalising spellings (`celsius` = `degree_Celsius`, `metersPerSecond` = `m/s`). Units written in a NetCDF file are high confidence, a CSV units row medium, a name-derived guess low (reported as `info`) |
| `undocumented_missing_value`, `blank_values_undocumented` | `-9999`/`-99999`, NetCDF fill values or blank cells are not listed as missing-value codes |
| `date_format_mismatch` | The declared `formatString` has a different shape from the dates in the file; a corrected format is suggested |
| `data_outside_spatial_coverage`, `data_outside_temporal_coverage`, `coverage_missing_spatial`, `coverage_missing_temporal` | The data fall outside the declared coverage, or the EML has none |

A `scan="sample"` run reads part of each file: findings that data fall outside bounds or coverage are certain, the
others reflect the sample. Attribute checks cover tables and NetCDF; rasters feed only the coverage check.

## Tools (31 by default, 41 with `tools.exclude_tags = []`)

Every tool's schema is sent to the model on each turn, so the surface is kept small: one `search_datasets` with
combinable filters instead of a tool per field, and low-level DataONE tools (tagged `low_level`) hidden unless
`tools.exclude_tags` is changed.

### Search (Solr `/query/solr`)
| Tool | Purpose |
|------|---------|
| `search_datasets` | Datasets by any mix of free text, title, author, keyword, place, organization, project, funding, measured variable, taxon, semantic annotation, license, owner ORCID, bounding box (map view), collection period and upload/publication/modification date; each text filter can be narrowed to one field (e.g. `author_role`, `taxon_rank`). `rows=0` counts only |
| `search_by_variable` | Datasets measuring a variable: ECSO concept annotations plus free text, each result labelled by match type |
| `find_variable_concepts` | Map a term like "soil depth" to ECSO concept PURLs, with dataset counts |
| `search_data_files` | Data files (or metadata records / resource maps via `format_type`) by name, format, size, owner, or parent dataset |
| `search_by_provenance` | PROV relations to a PID |
| `find_dataset_by_identifier` | Resolve a DOI, PID, series ID, or file PID to its dataset |
| `search_missing_metadata` | Datasets lacking attributes, units, keywords, abstract, coverage, funding, annotations or license (EML only by default; most records lack a license), with counts of what else they lack |
| `get_facet_counts` | Top values and counts of any field |
| `list_search_fields` | All index fields and their types |
| `advanced_solr_query` | Raw q/fq/fl/sort/facets, for single-field matches such as `gcmdKeyword` or `genus` |

Search results include `latest_only`: when true (the default), `numFound` counts only the current version of
each dataset, so it is lower than a raw Solr count that includes obsoleted versions.

#### Variable search and ECSO concepts
Variable names in metadata vary, so `search_by_variable` first maps the term to
[ECSO](https://bioportal.bioontology.org/ontologies/ECSO) measurement concepts and searches the `sem_annotation`
index field. For "soil depth" that finds 123 annotated datasets where a free-text attribute search finds 25. The
term-to-concept table is bundled in `src/arcticdata_mcp/data/ecso/concepts.json`; regenerate it from a new
ECSO release with `scripts/export_ecso_terms.py`. Set `ontology.bioportal_api_key` to also search ECSO on
BioPortal. `scripts/benchmark_variable_search.py` compares free-text and concept search for a set of terms
against the live index.

### Project portals
Portals are curated project collections on arcticdata.io (for example
[PerCS-Net](https://arcticdata.io/catalog/portals/PerCS-Net)). The indexer turns each portal's dataset rules into a
Solr `collectionQuery`, and these tools reuse it, so results match the portal's own page.

| Tool | Purpose |
|------|---------|
| `search_portals` | List public portals or match keywords (same fields as the website's portal search), with dataset counts |
| `get_portal` | Description, content sections as markdown, people, awards, logo, dataset rules and collection query |
| `search_portal_datasets` | A portal's datasets, optionally narrowed by text, bounding box (map view) and collection period |
| `find_portals_for_dataset` | Which portals include a dataset |

Dataset counts and reverse lookups run every portal's query as batched `facet.query` requests (a few Solr calls in
total). The portal list and counts are cached for `portals.cache_ttl`. A count of `0` is normal for a new portal. A
`null` count (or an entry in `unchecked_portals`) means Solr rejected that portal's query.

### Datasets and packages
`get_dataset_details`, `list_dataset_files`, `get_metadata_document` (EML outline and sections; see below),
`get_metadata_html` (MNView), `get_resource_map` (OAI-ORE), `get_package_download_info` (BagIt zip),
`get_dataset_citation`, `get_version_history`.

EML documents can be far larger than a model's context, mostly because packages repeat the same attribute list once
per data file. `get_metadata_document(pid)` therefore returns an **outline**: title, creators, abstract, coverage, a
methods preview, dataset annotations and `entity_groups`, where entities with identical attribute lists share one
`schema_id`. Request the rest by `section`: `attributes` (with `schema_id` or `entity`), `codes` (one attribute's code
list), `coverage`, `people`, `project`, `literature` (reference publications, usage citations, literature cited),
`maintenance`, `entities`, `annotations`, a free-text section, or `raw` for the XML. Attributes, entities (all but their
attribute list), people, projects, citations, maintenance, polygons and taxonomic systems are copied whole, shaped like
the EML. Long responses are
paged with `offset=next_offset`. Content is deduplicated, never summarized. Non-EML documents (for example ISO 19115)
come back as paged raw XML. Recent documents are cached (`metadata.cache_max_chars`) and parsed off the event loop.
`get_dataset_details` returns a curated field set without the per-attribute fields; pass `fields="*"` for all of them.

Free-text sections (`abstract`, `methods`, `purpose`, `intellectual_rights`, `additional_info`, and in EML 2.2
`introduction`, `getting_started`, `acknowledgements`) come back as plain text
with headings, numbered and bulleted lists, links and `markdown` / `literalLayout` spacing kept, for example
`get_metadata_document(pid, section="methods")`. Structured elements inside them (protocols, software,
instrumentation, citations, data sources, sampling coverage) are copied whole next to the text, under `protocols`,
`citations`, `data_sources` and so on, and marked in the text by a placeholder such as `[protocol 1]`.
`intellectual_rights` also returns EML 2.2 `<licensed>` elements as `licenses`.

### Objects and files (MNRead / MNAuthorization)
`download_file`, `preview_file`, `profile_file`, `compare_eml_vs_data`, `get_download_url`, `get_system_metadata`.
Hidden by default (`low_level`): `describe_object` (HEAD), `get_checksum`, `list_objects`, `is_authorized`.

### Node and reference
`get_server_config`. Hidden by default (`low_level`): `get_node_info`, `ping`, `list_query_engines`, `list_views`,
`list_object_formats` and `get_object_format` (from the DataONE CN).

### Water timeseries (MCP Apps PoC)
`show_lakes` (lake map) and `get_lake_timeseries` (water-area chart) serve
[water-timeseries-v2](https://github.com/PermafrostDiscoveryGateway/water-timeseries-v2) lake data: a small sample
bundled with the package, or a GeoParquet store queried with DuckDB for the whole layer. See [docs/mcp-apps-poc.md](docs/mcp-apps-poc.md).

### Not exposed
MNStorage (create, update, delete, archive), MNReplication, `/log`, and `/generate` are left out on purpose.
They modify the repository or need a DataONE admin token.

## Development

```bash
uv run pytest            # unit and mocked tests
uv run pytest -m live    # smoke tests against arcticdata.io
uv run pytest -m manual  # on-demand live checks only, such as EML coverage
uv run ruff check .      # lint
uv run ruff format .     # format
```

CI runs the tests and both ruff checks on every pull request. The `live` workflow runs the live tests weekly, except
those marked `manual`; starting it by hand runs them all. See [CONTRIBUTING.md](CONTRIBUTING.md) for the optional
pre-commit hook.

### Keeping EML parsing in sync

`get_metadata_document` reads EML into sections. Two checks catch EML content that no section returns:

- `tests/test_eml_schema.py` (every pull request) builds a document holding every element and attribute of the
  bundled EML 2.1.1 and 2.2.0 schemas (`tests/data/eml-schema`) and fails on any value that reaches no section,
  unless its path is on `IGNORED` (dropped on purpose, with the reason) or `KNOWN_GAPS` (to fix) in `eml.py`.
  When you handle a known gap, the test asks you to remove its entry.
- `tests/test_live_eml.py` (manual) runs the same comparison on the most recently uploaded ADC documents, against
  the baseline in `tests/data/eml-coverage-baseline.txt`. Run it when EML publishes a release or the ADC editor may
  write EML differently.

Documents in an EML namespace other than 2.1.1 or 2.2.0 get a `warning` in their outline, and documents that are
not EML say so and return the raw XML.

Layout: `config.py` (settings), `auth.py` (Keycloak token verification), `client.py` (httpx + XML parsing + DataONE
errors), `solr.py` (query building), `downloads.py` (inline, URL, or server delivery), `profiling.py`, `profiling_raster.py`, `profiling_netcdf.py` and `profiling_parquet.py` (the `profile_file` profilers), `compare.py` (the `compare_eml_vs_data` checks), `ratelimit.py` (per-user and upstream limits), and `tools/`
(`search`, `datasets`, `objects`, `node`, `portals`).

## Deployment (software-dev)

`Dockerfile` builds the image. `.github/workflows/image.yml` builds it on every pull request and pushes it on pushes
to `main` and `v*` tags, to both:

- `hub.ncsa.illinois.edu/pdg/pdg-mcp` (NCSA Harbor, `pdg` project; the chart default). This needs the repository
  secrets `HUB_USERNAME` and `HUB_PASSWORD`, ideally a Harbor robot account with push access to `pdg`. Without them
  the Harbor push is skipped.
- `ghcr.io/permafrostdiscoverygateway/pdg-mcp`.

Tags are `main`/`latest` for `main`, `X.Y.Z` for releases, and `sha-<short>` for every push. The chart pulls
`image.tag`, which defaults to the chart's `appVersion`.

### Releases

The chart deploys the image tagged with its `appVersion`, so a deployment that follows `main` of the chart (as
software-dev and software-prod do with ArgoCD) moves to a new image only when `appVersion` changes. To release, bump
`version` and `appVersion` in `charts/pdg-mcp/Chart.yaml` together (CI fails if they differ) in a pull request and
merge it. The push to `main` then builds and pushes the image as `X.Y.Z` as well, and tags the commit `vX.Y.Z`.

ArgoCD usually sees the new `appVersion` before CI has pushed the image, so the new pod can sit in `ImagePullBackOff`
for a few minutes. It recovers on its own once the image is pushed (or delete the pod to retry at once); the old pod
keeps serving until the new one is ready. Pushing a `vX.Y.Z` tag by hand also builds `X.Y.Z`, but the tag must match
`appVersion`. Releases need the Harbor secrets below; without them nothing is released.
Override `image.repository` to pull from ghcr.io or another registry instead.

The Helm chart is in `charts/pdg-mcp`. It is stateless and needs no secrets besides the image pull secret: all config
is passed as `ARCTICDATA_MCP_*` environment variables, and Keycloak validates tokens through public keys.

software-dev is managed by ArgoCD, with one `Application` per app in `charts/apps/templates/`. Add
`charts/apps/templates/pdg-mcp.yaml` there, following the `open-webui.yaml` pattern but with a git source:

```yaml
spec:
  project: {{ .Values.cluster }}
  destination:
    name: {{ .Values.cluster }}
    namespace: pdg-mcp
  source:
    repoURL: https://github.com/PermafrostDiscoveryGateway/pdg-mcp.git
    path: charts/pdg-mcp
    targetRevision: main
    helm:
      releaseName: pdg-mcp
      values: |
        host: pdg-mcp.software-dev.ncsa.illinois.edu
        imagePullSecrets: [ncsa-hub]
        auth:
          realmUrl: https://keycloak.software-dev.ncsa.illinois.edu/realms/PDG
```

(plus the usual `metadata`, `annotations`, `syncPolicy` and `CreateNamespace=true` block, and a `pdgMcp.enabled`
flag in `values.yaml`). Before the first sync, create the Keycloak realm, client and `mcp-user` role described under
Authentication.

### Image pull secret

The `pdg` Harbor project is private, so the cluster needs a pull secret in the `pdg-mcp` namespace and the chart must
reference it (`imagePullSecrets: [ncsa-hub]`). Use a Harbor robot account with pull access to `pdg`:

```bash
kubectl create secret docker-registry ncsa-hub -n pdg-mcp --dry-run=client -o yaml \
  --docker-server=hub.ncsa.illinois.edu --docker-username='<robot account>' --docker-password='<robot secret>' \
  | kubeseal --format yaml > kubernetes/pdg-mcp.ncsa-hub.sealed.yaml
```

Commit the sealed file to software-dev's `kubernetes/` folder (never the plain Secret).

## License

Licensed under the [Apache License, Version 2.0](LICENSE).

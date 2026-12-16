# SPOKE Knowledge Graph

A Biorouter extension for the SPOKE knowledge graph.

Current version: **0.5.5**. Small queries stay on MCP; long queries and full
exports run as monitored local jobs without tying up an MCP request.

## Install in BioRouter

1. Download **[spokeagent.brxt](https://github.com/BaranziniLab/biorouter-spoke/releases/latest/download/spokeagent.brxt)**
   from [Releases](https://github.com/BaranziniLab/biorouter-spoke/releases/latest).
   The same current bundle is committed under [extensions/](extensions/).
2. In BioRouter, open **Extensions → Add extension**, select the BRXT and install.
   BioRouter creates the Python environment; `uv` and Python 3.11+ are required.
3. Enter credentials in BioRouter's own configuration dialog, never in chat.
4. Enable the extension in your chat. Verify a small query before a larger export.

Terminal installation uses the same installer:

```bash
biorouter extension install ./extensions/spokeagent.brxt
biorouter extension configure spokeagent
```

SPOKEAgent connects through the SPOKE gateway (`spoke-gateway.cgl.ucsf.edu`), which
is read-only on the server side, and verifies the gateway's certificate. It needs a
gateway login: set `KNOWLEDGE_GRAPH_USERNAME` and `KNOWLEDGE_GRAPH_PASSWORD` when
BioRouter asks (ask the Baranzini Lab for one; never commit or post it). For now the
gateway is reachable only from the UCSF network or VPN. Optional: `KNOWLEDGE_GRAPH_URI`
(plus `KNOWLEDGE_GRAPH_DATABASE`, default `neo4j`, and optionally
`KNOWLEDGE_GRAPH_CA_FILE`) for a different Neo4j server.

Since 0.5.3 the package contains no database credentials; `SPOKEAGENT_PASSCODE` is no
longer used and can be removed from your configuration. Since 0.5.5 there is no
built-in fallback account: if either the username or password is missing, the
extension reports a configuration error instead of connecting anonymously or using
a default account.

After configuring, enable the extension in a chat and ask it to run
`RETURN 1 AS ok`. A result of `ok: 1` confirms connectivity. If authentication
fails, check both settings privately; if the server cannot be reached, check your
UCSF network/VPN connection. Reinstalling may preserve saved credentials, so review
the settings rather than assuming they have been cleared.

The Desktop installer discovers bundled `skills/*/SKILL.md`. If using a BioRouter
CLI version that does not copy bundled skills, the MCP server still provides the
job-routing instructions; the skill folders can also be installed separately.

## Long queries, CLI and progress

Use `spoke-submit_query_job` for an export or a query that could exceed the
interactive timeout. It returns a job ID immediately. Poll
`spoke-query_job_status` at its recommended interval; use
`spoke-cancel_query_job` to stop. Only `completed` means the file is complete.
Status includes rows, bytes, elapsed time, phase and an advisory ETA when known.
Set `mode="explain"` to obtain a plan without running the query.

From a source checkout, or BioRouter's installed extension directory:

```bash
uv sync --locked
# Standalone CLI only: configure its OS-keyring profile interactively once.
# BioRouter MCP jobs already receive credentials and do not need this command.
uv run spokeagent auth
uv run spokeagent submit --query-file query.cypher --format jsonl --timeout-seconds 3600
uv run spokeagent watch JOB_ID
```

No-argument `uv run spokeagent` continues to start the MCP server. `status`, `watch`,
`list`, `cancel` and `purge` need no database credentials. Results remain in the
local private job directory and are not sent to chat. Database/server limits can
still fail a query; jobs report those failures instead of silently truncating.

See [architecture, storage, security and release details](docs/QUERY_JOBS.md).
To rebuild the tracked bundle: `uv run python scripts/build_brxt.py`.


A **structure-aware** MCP (Model Context Protocol) server for querying the SPOKE
biomedical knowledge graph for rapid biomedical knowledge inference. Points to the
official release of SPOKE.

The SPOKE Knowledge Graph extension doesn't just expose raw Cypher; it understands SPOKE's structure. It
introspects the live schema (so it tolerates schema changes), resolves entity names /
synonyms / identifiers to canonical nodes via the graph's indexes, profiles a node's
real relationships, finds shortest paths between entities, and guards every query
against the pitfalls of a 43-million-node graph (case-sensitivity, expensive edges,
unbounded scans). See [`docs/CHANGELOG.md`](docs/CHANGELOG.md) and
[`docs/TEST_FINDINGS.md`](docs/TEST_FINDINGS.md) for the design rationale, validated
over 100 natural-language questions through BioRouter.


## Features

- **Compact, cached schema** — a curated node table + `Source-[:REL]->Target` edge
  directory with counts and cost flags, derived live from the database.
- **Entity resolution** — name / synonym / brand / identifier → canonical SPOKE
  node(s), case- and apostrophe-safe, across DOID / Entrez / Ensembl / DrugBank /
  UMLS / UBERON / GO, ranked by connectivity.
- **Node profiling** — a node's real relationship types, directions, and counts.
- **Path finding** — shortest connecting path(s) between two entities.
- **Guarded querying** — read-only Cypher with auto safety-LIMIT, transaction
  timeout, and trimmed output.

## Alternative install (custom extension via `uvx`)

If you prefer not to use the `.brxt` bundle, you can register SPOKE Knowledge Graph as a custom extension command:

1. In BioRouter, go to **Add custom extension**

2. Fill in the extension name and description

3. For the command, use the following:

```bash
uvx --from git+https://github.com/BaranziniLab/biorouter-spoke spokeagent
```

4. Configure both `KNOWLEDGE_GRAPH_USERNAME` and `KNOWLEDGE_GRAPH_PASSWORD`
   in BioRouter's private extension configuration dialog. Ask the Baranzini Lab for
   access; do not enter credentials in chat or include them in commands or files.
   Both settings are required in 0.5.5, including for this installation method.

5. Click **Add extension** — you're ready to go

## Available Tools

The recommended workflow is **schema once → `resolve_entity` → query / describe /
find_path**, passing string literals through `parameters`.

### 1. `get_spoke_schema(refresh=false)`

Returns a compact, cached map of the current graph: `node_labels` (by count), an
`edge_directory` of `{source, rel, target, count, expensive}`, and `usage_notes`
(identifier namespaces, edge properties, `vestige` filtering, performance rules).
Call once near the start of a task.

### 2. `resolve_entity(query, label?, limit?)`

Maps a free-text name, synonym, brand, or identifier to canonical node(s). Handles
case-sensitivity, apostrophes, and cross-vocabulary identifiers (DOID, Entrez,
Ensembl, DrugBank, UMLS CUI, UBERON, GO). Returns ranked candidates
`{label, name, identifier, matched_on, score}` (degree may also be present). Use it **before** querying.

### 3. `describe_node(query, label?)`

Returns a node's real relationship profile `{dir, rel, neighbor_label, count}` — to
pick the right edge. If `truncated=true`, the profile contains only the top 60 groups;
do not conclude that an unlisted edge is absent.

### 4. `find_path(source, target, source_label?, target_label?, max_hops?, max_paths?)`

Resolves both endpoints and returns the shortest connecting path(s) as node +
relationship-type sequences — the right tool for "how are X and Y connected".

### 5. `query_spoke(cypher_query, parameters?)`

Execute a read-only Cypher query. Behaviour built in: writes rejected; a safety
`LIMIT` auto-applied to unbounded non-aggregate queries; a transaction timeout;
trimmed, size-capped output; coaching metadata on empty/limited results.

**Example** (resolve first, then query by the resolved value via `parameters`):

```cypher
MATCH (d:Disease {name: $name})-[:ASSOCIATES_DaG]->(g:Gene)
RETURN g.name AS gene, g.identifier AS entrez
LIMIT 10
```
`parameters = {"name": "Alzheimer's disease"}`. Note `ASSOCIATES_DaG` carries
`diseases_scores`/`gwas_pvalue` (not a `score` property), and drug→gene targets go
`(:Compound)-[:BINDS_CbP]->(:Protein)<-[:ENCODES_GeP]-(:Gene)` — there is no
`TARGETS_CtG` edge.

## Security

A conservative query guard rejects writes and procedure calls in user-supplied
Cypher. Use a database principal with read-only permissions: the guard supplements
server authorization. Entity labels are validated before interpolation, and
resolver steps share a total timeout budget rather than accumulating long waits.

## Provenance and credits

Made by the Baranzini Lab (Wanjun Gu, UCSF).

Original work of the Baranzini Lab.

### Sources

| Source | Version or commit | Licence | Credit and people | Use and what |
| --- | --- | --- | --- | --- |
| [keyring](https://github.com/jaraco/keyring) | version 25.7.0 | MIT | Kang Zhang and Jason R. Coombs | installed as a dependency: Python dependency: the operating system keyring the standalone command line keeps its credential profile in |
| [FastMCP](https://github.com/PrefectHQ/fastmcp) | version 4.0.10 | Apache-2.0 | Prefect | installed as a dependency: Python dependency: the MCP server framework the extension runs on |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | version 2.2.0 | MIT | Anthropic, PBC | installed as a dependency: Python dependency: the MCP types the tools return |
| [Neo4j Python Driver](https://github.com/neo4j/neo4j-python-driver) | version 6.3.1 | Apache-2.0 AND Python-2.0 | Neo4j Sweden AB | installed as a dependency: Python dependency: the Neo4j driver the Cypher queries run through |
| [Pydantic](https://github.com/pydantic/pydantic) | version 2.13.5 | MIT | Pydantic Services Inc. and individual contributors | installed as a dependency: Python dependency: the schemas of the tools' arguments |
| [filelock](https://github.com/tox-dev/py-filelock) | version 3.32.7 | MIT | Bernát Gábor and contributors | installed as a dependency: Python dependency: the file locks of the query jobs |
| [sqlglot](https://github.com/tobymao/sqlglot) | version 28.10.1 | MIT | Toby Mao | installed as a dependency: Python dependency of the query-job code shared with the lab's SQL agents, which checks SQL with it; SPOKE's own queries are Cypher |

### Data and services

| Data or service | Kind | Provider | Terms | How it is used | Citation |
| --- | --- | --- | --- | --- | --- |
| [SPOKE knowledge graph (Neo4j, about 43 million nodes)](https://spoke.rbvi.ucsf.edu) | dataset | Baranzini Lab, UCSF | Access is subject to the provider's authorization. Integrated sources retain their own terms. | read at run time |  |
| [Identifiers it resolves: DOID, Entrez, Ensembl, DrugBank, UMLS CUI, UBERON and GO](https://spoke.rbvi.ucsf.edu) | dataset | the source vocabularies and databases SPOKE integrates | each identifier system keeps its own terms; DrugBank and UMLS are licence-restricted (custom DrugBank terms of use and licensing; terms: https://trust.drugbank.com/drugbank-trust-center/drugbank-terms-of-service (as BioMCP 0.9.3's source inventory records it, reviewed 2026-09-27); custom UMLS Metathesaurus license and terminology-specific appendices; terms: https://www.nlm.nih.gov/databases/umls.html (as BioMCP 0.9.3's source inventory records it, reviewed 2026-09-27)) | read at run time |  |

### Contributors

- Wanjun Gu, Baranzini Lab, UCSF: author
- Gianmarco Bellucci, Baranzini Lab, UCSF: author
- Ilan Ladabaum, Baranzini Lab, UCSF: editor

The copyright lines and licences of the components above are in `NOTICE`.

Curated and organized by Wanjun Gu, Baranzini Lab, UCSF.

## License

Apache-2.0

## Authors

- Wanjun Gu ([wanjun.gu@ucsf.edu](mailto:wanjun.gu@ucsf.edu))

- Gianmarco Bellucci ([gianmarco.bellucci@ucsf.edu](mailto:gianmarco.bellucci@ucsf.edu))

## Editors

- Ilan Ladabaum ([ilan.ladabaum@ucsf.edu](mailto:ilan.ladabaum@ucsf.edu))

## About SPOKE

SPOKE (Scalable Precision medicine Oriented Knowledge Engine) is a large-scale biomedical knowledge graph that integrates data from multiple sources to support precision medicine research.

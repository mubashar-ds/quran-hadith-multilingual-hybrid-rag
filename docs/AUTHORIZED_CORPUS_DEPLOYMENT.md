# Private x86-64 Quran–Hadith corpus deployment

This is a second deployment for specifically authorized assets. It reuses the production Caddy, React, FastAPI, PostgreSQL and Qdrant architecture with new project-scoped volumes. Leave the running fictional v0.1.0 checkout and its Compose project in place. The corpus service binds only `127.0.0.1:19443`, uses separate private HTTPS, publishes neither store nor API ports, and disables hosted generation by default. In that configuration the API and stores have no external network.

## Before transfer

Confirm rights for the exact editions, preprocessed source files, and derived vectors to be stored and processed on this Oracle VM, including backup and operator access. The four Hadith input files are needed for source alignment, including the two normalized artifacts. An authorization to display text or use an API does not establish private cloud transfer rights. Keep the exact notices and edition records with the private inputs. A local permission review and attribution list are in [data provenance](DATA_PROVENANCE.md). Public display and external inference remain separate decisions.

Have the following layout ready in a private directory on a trusted workstation. Use the previously validated, extracted Bukhari batches. Verify their archive or file checksums against the retained trusted research record before packaging. Review the exact files and their sizes, and keep private account files and unrelated assets elsewhere.

```text
quran/3_Al_Quran_Dataset_FINAL.json
quran/Quran_Embeddings_Qdrant.jsonl
bukhari/H_Canonical/Al_Hadith_Dataset_FINAL.json
bukhari/H_Canonical/Sahih_Bukhari_HadithAPI.json
bukhari/H_Preprocessed/Al_Hadith_Dataset_Preprocessed.json
bukhari/H_Preprocessed/Bukhari_Hadith_Preprocessed_FINAL.jsonl
bukhari-batches/manifest.json
bukhari-batches/gpu-run.json
bukhari-batches/checksums.json
bukhari-batches/batch-*.json
SOURCE_NOTICES.txt
```

After review and authorization, run from that directory using Bash with rsync available on both machines. Supply the configured SSH host alias. Set `SOURCE_NOTICES.txt` to the applicable source credits, versions and terms without adding credential or rights-approval correspondence. This generates a transfer checksum ledger. It does not replace trusted source checksums.

```bash
set -e
read -r -p 'Configured Ubuntu SSH host alias: ' OCI_HOST
test -n "$OCI_HOST"
inputs=(
  quran/3_Al_Quran_Dataset_FINAL.json
  quran/Quran_Embeddings_Qdrant.jsonl
  bukhari/H_Canonical/Al_Hadith_Dataset_FINAL.json
  bukhari/H_Canonical/Sahih_Bukhari_HadithAPI.json
  bukhari/H_Preprocessed/Al_Hadith_Dataset_Preprocessed.json
  bukhari/H_Preprocessed/Bukhari_Hadith_Preprocessed_FINAL.jsonl
  bukhari-batches/manifest.json bukhari-batches/gpu-run.json bukhari-batches/checksums.json
  bukhari-batches/batch-*.json SOURCE_NOTICES.txt
)
umask 077
for file in "${inputs[@]}"; do test -f "$file" && test ! -L "$file" || exit 1; done
du -ch "${inputs[@]}" | tail -1
sha256sum -- "${inputs[@]}" > SHA256SUMS
ssh "$OCI_HOST" 'umask 077; mkdir -p "$HOME/authorized-rag-input"; df -h "$HOME"'
rsync -rtR --chmod=D700,F600 -- "${inputs[@]}" SHA256SUMS "$OCI_HOST:authorized-rag-input/"
```

## Build, import and start

Run on the authorized E5 host from a separate source checkout containing the reviewed corpus deployment changes. Keep the existing v0.1.0 checkout and project running. Use your already approved Docker access. Set the model path to the previously verified directory. Prepare a new database password and leave the existing service data and credentials in place.

```bash
set -e
test "$(dpkg --print-architecture)" = amd64
unset POSTGRES_PASSWORD BGE_M3_MODEL_DIR SITE_HOST
ss -ltn '( sport = :19443 )'
nproc
free -h
df -h /
docker system df
input_dir="$HOME/authorized-rag-input"
(cd "$input_dir" && sha256sum --strict --check SHA256SUMS)
du -sh "$input_dir"
model_dir=/srv/models/bge-m3-verified
test -d "$model_dir"
settings_dir="$HOME/.config/rag-authorized-corpus"
umask 077
mkdir -p "$settings_dir"
chmod 700 "$settings_dir"
settings="$settings_dir/compose.env"
if [ ! -e "$settings" ]; then
  {
    printf 'SITE_HOST=https://localhost\nBGE_M3_MODEL_DIR=%s\n' "$model_dir"
    printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)"
  } > "$settings"
fi
chmod 600 "$settings"

corpus() {
  docker compose --project-name rag-authorized-corpus --env-file "$settings" \
    -f dev/production/compose.yml -f dev/production/compose.corpus.yml "$@"
}
corpus config --quiet
corpus build api web
corpus up -d --wait --wait-timeout 150 postgres qdrant
# For a repeat import, pause this project's API and edge before loading.
corpus stop web api
corpus run --rm --no-deps -T --user "$(id -u):$(id -g)" \
  --volume "$input_dir:/inputs:ro" api python -m scripts.python.import_authorized_corpus /inputs
corpus up -d --no-build --wait --wait-timeout 300
corpus ps
corpus cp web:/data/caddy/pki/authorities/local/root.crt "$settings_dir/corpus-local-ca.crt"
curl --cacert "$settings_dir/corpus-local-ca.crt" -fsS https://localhost:19443/ready
curl --cacert "$settings_dir/corpus-local-ca.crt" -fsS https://localhost:19443/dataset
df -h /
docker stats --no-stream $(corpus ps -q)
```

Successful import verifies **6,236 Quran** and **6,963 Bukhari** rows and named vector points, stable IDs and source references, for **13,199** total. The importer checks both inputs before writes and verifies Bukhari export hashes. PostgreSQL and Qdrant have independent transactions. If an import is interrupted, leave the edge stopped, identify the failure and rerun with the same checked inputs. The readiness check requires the loaded model and exact per-corpus counts in both stores. The corpus files are mounted read-only only in the one-shot importer. The running API needs the read-only model and the two private stores.

From the workstation use `ssh -o ExitOnForwardFailure=yes -N -L 19443:127.0.0.1:19443 "$OCI_HOST"`. Use a verified copy of the corpus Caddy public CA certificate with `curl --cacert` or an approved browser trust setup. Keep the Quran and Bukhari display fields and citations canonical. `/answer` returns retrieval-only evidence in this deployment. No Groq key is required for this default configuration.

## Resource and dependency scope

The target has two vCPUs, 8 GB RAM and about 34 GB root disk free before this deployment. The corpus API uses a single model process, two Torch threads and a 5 GiB limit. PostgreSQL, Qdrant and Caddy have limits of 768 MiB, 1 GiB and 128 MiB respectively. Leave the corpus API stopped during import to avoid loading a second encoder alongside the importer. Check host headroom with the existing fictional stack running. If needed, stop only its containers during a maintenance window with owner approval and retain their volumes. Do not prune or remove existing images, data or backups to make this fit.

The 1,024-dimensional FP32 dense values alone occupy approximately 52 MiB for 13,199 points. Input JSON, sparse vectors, index, database WAL, images and backup copies add to that number. Use the measured bundle size and check free disk before transfer, build, import and backups. Reuse the existing model directory. Project log rotation and private named volumes apply to both deployments.

The corpus target updates FastAPI and Starlette for the reviewed request-handling advisories, and uses PostgreSQL 15.20 and Qdrant 1.16.3 on fresh volumes. The fictional release is untouched. Caddy remains at 2.11.9. The encoder dependency lane is unchanged and uses the hash-verified offline model, with remote code disabled and no user-supplied model path or uploads through the API. These are deployment-specific controls. Public exposure and accepting other model artifacts need a separate dependency and permissions decision. [FastAPI releases](https://fastapi.tiangolo.com/release-notes/) | [Starlette advisories](https://github.com/Kludex/starlette/security/advisories) | [PostgreSQL 15 security](https://www.postgresql.org/support/security/15/) | [Qdrant advisories](https://github.com/qdrant/qdrant/security/advisories)

The Qdrant service runs as a single node on an internal network. The local cluster-status check returned disabled. Keep it in this mode. The reviewed distributed-port advisory still applies to the chosen version if clustering is enabled. [Qdrant distributed-mode advisory](https://github.com/qdrant/qdrant/security/advisories/GHSA-frc7-44gm-99qq) | [Qdrant logger advisory](https://github.com/qdrant/qdrant/security/advisories/GHSA-f632-vm87-2m2f)

## Local verification

Two full-count synthetic imports took 33.99 s and 36.09 s. Both returned 13,199 aligned rows and points. After import, API and edge health checks completed in 81.14 s. Local trusted HTTPS verified readiness, library pagination, real CPU query encoding, semantic and hybrid hits, retrieval-only fallback and request limits. The lexical request succeeded with zero hits because the fixture used fixed test weights rather than language-derived sparse vectors. Existing regression tests cover lexical matches with matching weights. One local hybrid request took 686.27 ms. Sampled container memory was 807.5 MiB for the API, 82.68 MiB for Qdrant and 64.09 MiB for PostgreSQL. Synthetic store sizes were about 110 MiB for Qdrant and 67 MiB for PostgreSQL. These are local checks. The actual authorized corpus and combined stacks on Oracle have their own sizing and latency.

## Optional Groq generation after authorization

The default corpus configuration has no provider credential and gives the API only internal networks. Leave it in that mode until you have documented permission to send the actual passages and user questions in the approved scopes to Groq. Review the account's active data controls and billing. Groq documents usage metadata retention and exceptions to default inference-data handling. Keep the project key separate from the fictional deployment and restrict its model permissions to the configured model where available. [Groq data controls](https://console.groq.com/docs/your-data) · [Model permissions](https://console.groq.com/docs/model-permissions) · [Model documentation](https://console.groq.com/docs/model/openai/gpt-oss-120b)

After permission and code review, run on the existing Ubuntu corpus host from the separate corpus source directory containing the reviewed changes. Reuse its current project, volumes, and private `compose.env`. The optional overlay adds outbound networking only to the API. The ingress and store networks remain internal, and Caddy stays loopback-only. The added bridge supplies outbound routing. The application pins the Groq HTTPS endpoint and disallows redirects. The bridge itself supplies general outbound access for that container and does not enforce a domain firewall.

```bash
set -e
cd "$HOME/apps/rag-authorized-corpus"
settings_dir="$HOME/.config/rag-authorized-corpus"
settings="$settings_dir/compose.env"
groq_settings="$settings_dir/groq.env"
key_file="$settings_dir/groq.key"
test -f "$settings"
chmod 700 "$settings_dir"

corpus_base() {
  sudo docker compose -p rag-authorized-corpus --env-file "$settings" \
    -f dev/production/compose.yml -f dev/production/compose.corpus.yml "$@"
}
corpus_groq() {
  sudo docker compose -p rag-authorized-corpus --env-file "$settings" --env-file "$groq_settings" \
    -f dev/production/compose.yml -f dev/production/compose.corpus.yml \
    -f dev/production/compose.corpus-groq.yml "$@"
}

read -r -p 'Authorized corpus scope (quran, hadith, or quran,hadith): ' scope
case "$scope" in
  quran|hadith|quran,hadith|hadith,quran) ;;
  *) printf '%s\n' 'Choose the documented authorized subset.' >&2; exit 1 ;;
esac
read -r -p 'Type FREE after verifying the Groq plan and billing: ' plan
test "$plan" = FREE

# The corpus image uses a non-root API user. This assumes rootful Docker without UID remapping.
api_uid=$(corpus_base exec -T api id -u)
api_gid=$(corpus_base exec -T api id -g)
sudo -v
set +x
read -rsp 'Dedicated Groq API key: ' groq_key
printf '\n'
test -n "$groq_key"
printf '%s\n' "$groq_key" | sudo sh -ec \
  'umask 077; cat > "$1"; chown "$2:$3" "$1"; chmod 0400 "$1"' sh "$key_file" "$api_uid" "$api_gid"
unset groq_key

umask 077
{
  printf 'CORPUS_GROQ_AUTHORIZED=%s\n' "$scope"
  printf 'CORPUS_GROQ_KEY_PATH=%s\n' "$key_file"
  printf 'CORPUS_GROQ_FREE_PLAN_CONFIRMED=1\n'
  printf 'CORPUS_GROQ_DAILY_REQUESTS=25\nCORPUS_GROQ_DAILY_TOKENS=25000\n'
} > "$groq_settings"
chmod 600 "$groq_settings"

corpus_groq config --quiet
corpus_groq build api
corpus_groq up -d --no-deps --force-recreate --wait --wait-timeout 300 api
corpus_groq exec -T api test -r /run/secrets/corpus_groq_key
curl --cacert "$settings_dir/corpus-local-ca.crt" -fsS https://localhost:19443/dataset
```

The metadata check does not send scripture to Groq. Verify `provider_configured` is true and `authorized_corpora` equals the selected list. The secret is mounted read-only only in the API, with its path in Compose and its contents outside process environment, source, logs and images. Keep the directory and file permissions restricted and keep the key out of shell history. Application budgets are per process and reset on restart. They supplement provider limits. Combined questions require permission for both corpora. An unapproved request remains retrieval-only, and successful output still goes through citation validation.

To disable generation and remove API outbound access, use the original two-file composition. This recreates only the corpus API and retains database volumes. Revoke the dedicated key at the provider when it is no longer needed.

```bash
corpus_base up -d --no-deps --force-recreate --wait --wait-timeout 300 api
curl --cacert "$settings_dir/corpus-local-ca.crt" -fsS https://localhost:19443/dataset
```

### Update an already enabled corpus deployment

Use the same three-file Compose project and authorization scope. Leave the fictional deployment running. The following owner-run PowerShell commands package only the runtime changes for a host that already has the working corpus deployment. Use your existing SSH key path and the Ubuntu SSH destination. The key, corpus, model and private settings remain separate.

```powershell
$OciHost = Read-Host 'Ubuntu SSH destination (ubuntu@host)'
$OciKey = Read-Host 'Path to the existing SSH private key'
$package = '.cache/oracle-synthesis-update.tar.gz'
tar.exe -czf $package backend/api/answers.py backend/services/grounding.py `
  backend/services/llm_service.py dev/production/compose.corpus-groq.yml `
  frontend/src/components/SearchResults.js scripts/python/synthetic_gptoss_e2e.py
if ($LASTEXITCODE -ne 0) { throw 'Source packaging failed' }
Get-FileHash -Algorithm SHA256 -LiteralPath $package
scp.exe -i "$OciKey" $package "${OciHost}:oracle-synthesis-update.tar.gz"
if ($LASTEXITCODE -ne 0) { throw 'Source transfer failed' }
```

On Ubuntu, compare `sha256sum ~/oracle-synthesis-update.tar.gz` against the workstation hash before extracting. Review the six entries with `tar -tzf ~/oracle-synthesis-update.tar.gz`, then run `tar -xzf ~/oracle-synthesis-update.tar.gz -C ~/apps/rag-authorized-corpus`. The supervised review profile is GPT-OSS 20B, low reasoning, 1,536 completion tokens, 25 requests and 25,000 estimated tokens per UTC day. The UI defaults to five retrieval hits and the 6,400-byte context ceiling remains. Review the documented multilingual quality failures before promoting this profile to unattended use. To record the profile explicitly, open `nano "$groq_settings"` and set or replace these three entries. Leave the existing key path, permission scope and plan confirmation in place.

```dotenv
CORPUS_GROQ_MODEL=openai/gpt-oss-120b
CORPUS_GROQ_REASONING_EFFORT=low
CORPUS_GROQ_MAX_COMPLETION_TOKENS=1536
```

```bash
set -e
cd "$HOME/apps/rag-authorized-corpus"
settings_dir="$HOME/.config/rag-authorized-corpus"
settings="$settings_dir/compose.env"
groq_settings="$settings_dir/groq.env"
test -r "$settings"
test -r "$groq_settings"
corpus_groq() {
  sudo docker compose -p rag-authorized-corpus --env-file "$settings" --env-file "$groq_settings" \
    -f dev/production/compose.yml -f dev/production/compose.corpus.yml \
    -f dev/production/compose.corpus-groq.yml "$@"
}
df -h /
corpus_groq config --quiet
sudo docker image tag "$(corpus_groq images -q api)" rag-authorized-corpus-api:pre-synthesis
sudo docker image tag "$(corpus_groq images -q web)" rag-authorized-corpus-web:pre-synthesis
corpus_groq build api web
corpus_groq up -d --no-deps --no-build --force-recreate --wait --wait-timeout 300 api web
curl --cacert "$settings_dir/corpus-local-ca.crt" -fsS https://localhost:19443/ready
curl --cacert "$settings_dir/corpus-local-ca.crt" -fsS https://localhost:19443/dataset
corpus_groq logs --since 10m api | grep -F 'Generation budget denied:' || true
```

This rebuilds the API and web images for the new claim labels and multiple citations, reusing the original stores and model. Neither HTTPS check sends evidence to Groq. Local counters restart with the API. An operational rollback for this project restores the two captured images and recreates only these services.

```bash
sudo docker image tag rag-authorized-corpus-api:pre-synthesis rag-authorized-corpus-api:latest
sudo docker image tag rag-authorized-corpus-web:pre-synthesis rag-authorized-corpus-web:latest
corpus_groq up -d --no-deps --no-build --force-recreate --wait --wait-timeout 300 api web
```

### Apply the grounding and RTL correction

This patch changes four runtime files. Keep the existing operator authorization, key mount, volumes and model configuration. Review the fictional evaluation before choosing whether to proceed with supervised checks.

```powershell
$OciHost = Read-Host 'Ubuntu SSH destination (ubuntu@host)'
$OciKey = Read-Host 'Path to the existing SSH private key'
$package = '.cache/oracle-grounding-correction.tar.gz'
tar.exe -czf $package backend/api/answers.py backend/services/grounding.py backend/services/llm_service.py frontend/src/components/SearchResults.js
if ($LASTEXITCODE -ne 0) { throw 'Source packaging failed' }
Get-FileHash -Algorithm SHA256 -LiteralPath $package
scp.exe -i "$OciKey" $package "${OciHost}:oracle-grounding-correction.tar.gz"
if ($LASTEXITCODE -ne 0) { throw 'Source transfer failed' }
```

On Ubuntu, compare `sha256sum ~/oracle-grounding-correction.tar.gz` with the workstation hash and verify the four paths with `tar -tzf ~/oracle-grounding-correction.tar.gz`. Then run the following. The readiness checks do not send passages to Groq.

```bash
set -e
cd "$HOME/apps/rag-authorized-corpus"
tar -xzf "$HOME/oracle-grounding-correction.tar.gz"
settings_dir="$HOME/.config/rag-authorized-corpus"
corpus_groq() {
  sudo docker compose -p rag-authorized-corpus --env-file "$settings_dir/compose.env" --env-file "$settings_dir/groq.env" \
    -f dev/production/compose.yml -f dev/production/compose.corpus.yml -f dev/production/compose.corpus-groq.yml "$@"
}
corpus_groq config --quiet
sudo docker image tag "$(corpus_groq images -q api)" rag-authorized-corpus-api:pre-grounding-fix
sudo docker image tag "$(corpus_groq images -q web)" rag-authorized-corpus-web:pre-grounding-fix
corpus_groq build api web
corpus_groq up -d --no-deps --no-build --force-recreate --wait --wait-timeout 300 api web
curl --cacert "$settings_dir/corpus-local-ca.crt" -fsS https://localhost:19443/ready
curl --cacert "$settings_dir/corpus-local-ca.crt" -fsS https://localhost:19443/dataset
corpus_groq logs --since 15m api | grep -F 'Grounded provider output rejected category=' || true
```

To roll back in the same shell, retag the two saved images and recreate the API and web only.

```bash
sudo docker image tag rag-authorized-corpus-api:pre-grounding-fix rag-authorized-corpus-api:latest
sudo docker image tag rag-authorized-corpus-web:pre-grounding-fix rag-authorized-corpus-web:latest
corpus_groq up -d --no-deps --no-build --force-recreate --wait --wait-timeout 300 api web
```

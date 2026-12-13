# Genuine public corpus deployment

## Production status and coverage

The publisher inputs align to **6,236 Quran verses (114 Surahs)** and **2,220 selected HadeethEnc narrations**, for **8,456 trilingual records**. The owner verified the full index locally and on Oracle. The public deployment serves on loopback port 18080 behind the existing Cloudflare Named Tunnel at [rag.mubashar.tech](https://rag.mubashar.tech). All four containers are healthy. Mobile browsing confirmed canonical text and publisher explanations. The separate historical research deployment remains private. Retired fictional containers were stopped with their volumes retained. Oracle trial hosting is temporary. The HadeethEnc source CSVs contain 3,582 Arabic, 2,328 English and 2,220 Urdu IDs. The three-way intersection excludes 1,362 Arabic and 108 English entries; it includes every Urdu entry. The CSVs have no topic fields. The reader groups the selection under one publisher collection with stable HadeethEnc references. [QuranEnc English](https://quranenc.com/en/browse/english_saheeh) | [QuranEnc Urdu](https://quranenc.com/en/browse/urdu_junagarhi) | [HadeethEnc downloads](https://hadeethenc.com/en/home)

Use the published grants for unchanged application display and retain their publisher attribution, version and in-document notices. Preserve verse footnotes and the publisher's Hadith source fields. Keep the publisher downloads and review records privately. Establish which exact records are released without modifying the selected entries. Keep the site ad-free, record a publisher update and correction process, and share no raw vector exports. Only build a local, private index from the approved unchanged text. The deployment makes no grant for modified text, vector redistribution, or external inference. Hosted generation remains disabled and the edge blocks `/answer`. [Tanzil Arabic terms](https://tanzil.net/docs/Text_License) | [QuranEnc republication terms](https://quranenc.com/en/home/about/terms-of-use) | [HadeethEnc republication terms](https://hadeethenc.com/en/home#terms)

The historical 13,199-point index stays private. The Tanzil terms cover unchanged Arabic with notice but the research search export changed 112 verse strings. Tanzil's translation terms apply only to the supplied noncommercial editions; public rights and lineage for the archived translation copies remain unverified. HadithAPI documents keyed search and chapter endpoints. Its published pages do not supply an edition-specific republication or external inference grant for the archived Arabic, English and Urdu text. Keep the API key, cached content and research volumes private. An identifier match alone does not make the old sparse vectors compatible with new translations. [Tanzil translations](https://tanzil.net/trans/) | [HadithAPI home](https://hadithapi.com/) | [HadithAPI endpoints](https://hadithapi.com/docs/hadiths)

## Rebuild from publisher originals when required

Use the original CSV downloads, including their leading publisher notices. The importer checks UTF-8, schemas, edition versions and verse or publisher identifiers.

| Input | Verified edition |
| --- | --- |
| Original numbered Tanzil export | Simple Clean Arabic; original copyright notice retained |
| english_saheeh_v1.1.2-csv.1.csv | QuranEnc English, ID english_saheeh, v1.1.2. The file credits QuranEnc and does not identify a translator. The download and its attribution are distinct from the live catalogue title. |
| urdu_junagarhi_v1.1.3-csv.1.csv | QuranEnc Urdu, Muhammad Junagarhi, v1.1.3 |
| HadeethEnc.com_ar-v1.8.0.csv | HadeethEnc Arabic, v1.8.0 |
| HadeethEnc.com_en-v1.25.0.csv | HadeethEnc English, v1.25.0 |
| HadeethEnc.com_ur-v1.36.0.csv | HadeethEnc Urdu, v1.36.0 |

Keep the input checksum ledger and alignment-audit.json private. The latter contains the unmatched IDs and counts of differences between the Arabic edition and Arabic text embedded alongside translations. The public reader retains differing publisher fields alongside the edition-specific notes.

The Quran alignment uses the approved verse/surah identifier and descriptive metadata fields from the retained canonical JSON and replaces all three public text fields with publisher inputs. It checks all 6,236 verse keys across all inputs. HadeethEnc is an intersection by publisher ID. It reports per-language coverage and the intersection. Keep edition originals, read the preflight counts, check the structured references and review a sample against the official pages before encoding.

```powershell
$Sources = 'E:\@_AI_Engineering\public-corpus-sources'
$Bundle = Join-Path (Resolve-Path '.cache') 'public-genuine-v1'
$Tanzil = Read-Host 'Absolute path to the original numbered Tanzil text export'
$Metadata = Read-Host 'Absolute path to the retained Quran canonical metadata JSON'
$Model = Read-Host 'Absolute path to the verified local BGE-M3 directory'
$Python = '.\.venv\Scripts\python.exe'
& $Python -B -m scripts.python.prepare_public_inputs $Bundle --sources $Sources --tanzil $Tanzil --surah-metadata $Metadata
if ($LASTEXITCODE -ne 0) { throw 'Publisher alignment failed' }
& $Python -B -m scripts.python.import_public_corpus encode $Bundle --model $Model
if ($LASTEXITCODE -ne 0) { throw 'Public encoding failed' }
& $Python -B -m scripts.python.import_public_corpus verify $Bundle
if ($LASTEXITCODE -ne 0) { throw 'Bundle verification failed' }
Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $Bundle 'manifest.json')
```

If a publisher encode is already running, wait for it before starting any rebuild or transfer. The replacement edition requires one private encoding pass because its text differs. The original research embeddings are untouched. The encoder reuses a verified bundle or resumes validated checkpoints, pins the model revision, and aborts on over-context text. The original publisher files stay outside the source archive. Keep the encoder running locally until both vector files and the final manifest pass verification. On the small VM, prepare the index off-server. Bring only the reviewed manifest, two canonical files and two index files. Transfer the source-only archive separately.

```powershell
$Base = @(git ls-files)
# The reviewed list below adds only sources that are not yet tracked.
$Add = @(
  'backend/services/public_corpus.py', 'backend/services/generation_quota.py', 'dev/production/Caddyfile.funnel',
  'dev/production/compose.funnel.yml', 'dev/production/compose.public-corpus.yml',
  'dev/production/requirements-public.txt', 'docs/PUBLIC_CORPUS_DEPLOYMENT.md',
  'frontend/src/components/SourceNotes.js', 'scripts/python/import_public_corpus.py',
  'scripts/python/prepare_public_inputs.py', 'scripts/python/evaluate_public_generation.py',
  'scripts/python/verify_funnel_demo.py',
  'scripts/python/verify_public_corpus.py', 'tests/test_public_corpus.py'
)
$Base + $Add | Sort-Object -Unique | Set-Content -Encoding ascii .cache/public-corpus-source-files.txt
tar.exe -czf .cache/public-corpus-source.tar.gz -T .cache/public-corpus-source-files.txt
if ($LASTEXITCODE -ne 0) { throw 'Source packaging failed' }
$Sha = (Get-FileHash -Algorithm SHA256 .cache/public-corpus-source.tar.gz).Hash.ToLowerInvariant()
[IO.File]::WriteAllText((Join-Path (Resolve-Path '.cache') 'public-corpus-source.sha256'), "$Sha  public-corpus-source.tar.gz" + [char]10, [Text.Encoding]::ASCII)

```

## Verify and transfer the accepted archives from Windows

Use the completed source and private data archives with their separate checksum sidecars. Compare the digests again on Ubuntu. The data archive contains exactly five files, with no publisher originals or checkpoints.

```powershell
$Bundle = Join-Path (Resolve-Path '.cache') 'public-genuine-v1'
$Python = '.\.venv\Scripts\python.exe'
if (!(Test-Path (Join-Path $Bundle 'manifest.json'))) { throw 'Wait for active encoding to finish' }
if (!(Test-Path '.cache/public-genuine-accepted-sha256.json')) { throw 'Full local acceptance is required' }
& $Python -B -m scripts.python.import_public_corpus verify $Bundle
if ($LASTEXITCODE -ne 0) { throw 'Publisher bundle verification failed' }
$OciHost = Read-Host 'Ubuntu SSH destination (ubuntu@host)'
$OciKey = Read-Host 'Existing SSH key path'
foreach ($Label in @('source','data')) {
  $Archive = ".cache/public-corpus-$Label.tar.gz"
  $Ledger = ".cache/public-corpus-$Label.sha256"
  $Expected = ((Get-Content -LiteralPath $Ledger -Raw).Trim() -split '\s+')[0]
  if ((Get-FileHash -Algorithm SHA256 -LiteralPath $Archive).Hash -ne $Expected) {
    throw "Checksum mismatch: $Archive"
  }
  Write-Output "$Label SHA-256 $Expected"
}
scp.exe -i "$OciKey" .cache/public-corpus-source.tar.gz .cache/public-corpus-source.sha256 "${OciHost}:"
if ($LASTEXITCODE -ne 0) { throw 'Source transfer failed' }
# Run only after approval for private cloud transfer of these five generated assets.
scp.exe -i "$OciKey" .cache/public-corpus-data.tar.gz .cache/public-corpus-data.sha256 "${OciHost}:"
if ($LASTEXITCODE -ne 0) { throw 'Corpus transfer failed' }
ssh.exe -i "$OciKey" $OciHost
```

## Stage on Oracle with the existing live origin untouched

Compare both archive digests and the transferred SHA-256 sidecars to the workstation ledger. Review the archive file list before extracting. Start the candidate at loopback port 18081. Use the existing checkpoint and separate volumes. Confirm that RAM and disk can fit a temporary third stack. If they cannot, schedule maintenance and stop the fictional app while retaining every volume. Never stop the private corpus project for this migration.

```bash
set -euo pipefail
set +x
umask 077
cd "$HOME"
sha256sum -c public-corpus-source.sha256 public-corpus-data.sha256
tar -tzf public-corpus-source.tar.gz
diff -u <(printf '%s\n' hadith-vectors.jsonl hadith.json manifest.json quran-vectors.jsonl quran.json) \
  <(tar -tzf public-corpus-data.tar.gz | LC_ALL=C sort)
target="$HOME/apps/rag-public-corpus"
settings_dir="$HOME/.config/rag-public-corpus"
bundle="$HOME/public-corpus-input"
df -h /
free -h
test -d /srv/models/bge-m3-verified
mkdir -p "$target" "$settings_dir" "$bundle"
tar -xzf "$HOME/public-corpus-data.tar.gz" -C "$bundle" --no-same-owner --no-same-permissions
tar -xzf "$HOME/public-corpus-source.tar.gz" -C "$target"
cd "$target"
chmod 700 "$bundle" "$settings_dir"
# The API user needs to read the mounted, non-secret public corpus files.
chmod 644 "$bundle"/manifest.json "$bundle"/*.jsonl "$bundle"/quran.json "$bundle"/hadith.json
settings="$settings_dir/compose.env"
if [ ! -e "$settings" ]; then
  {
    printf 'SITE_HOST=http://localhost\nBGE_M3_MODEL_DIR=/srv/models/bge-m3-verified\n'
    printf 'RAG_PUBLIC_RELEASE=%s/manifest.json\n' "$bundle"
    printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)"
  } > "$settings"
fi
export PUBLIC_ORIGIN_PORT=18081
public_stack() {
  sudo env PUBLIC_ORIGIN_PORT="$PUBLIC_ORIGIN_PORT" docker compose -p rag-public-corpus \
    --env-file "$settings" -f dev/production/compose.yml -f dev/production/compose.funnel.yml \
    -f dev/production/compose.public-corpus.yml "$@"
}
public_stack config --quiet
public_stack build api web qdrant
public_stack up -d --wait --wait-timeout 120 postgres qdrant
public_stack run --rm --no-deps --user "$(id -u):$(id -g)" --volume "$bundle:/inputs:ro" api \
  python -m scripts.python.import_public_corpus import /inputs
public_stack up -d --no-build --wait --wait-timeout 300
python3 -B -m scripts.python.verify_public_corpus "$bundle/manifest.json"
public_stack ps
ss -ltn '( sport = :18081 )'
```

The importer reads back every PostgreSQL record and its Qdrant point before the ready marker. The acceptance script covers all 27 language, mode and corpus combinations plus exact references, publisher notes, reading routes, pagination, blocked routes, body limits and disabled generation. Do not switch if any check fails.

For browser acceptance before cutover, open a second PowerShell window and keep the SSH forward open. In your browser, visit `http://127.0.0.1:18081`. Check the six publisher credits, Quran by Surah, the HadeethEnc collection, notes, and Arabic and Urdu RTL. Search for `Quran 2:255` and `HadeethEnc 1751`.

```powershell
$OciHost = Read-Host 'Ubuntu SSH destination (ubuntu@host)'
$OciKey = Read-Host 'Existing SSH key path'
ssh.exe -i "$OciKey" -N -L 127.0.0.1:18081:127.0.0.1:18081 $OciHost
```

## Recorded cutover and recovery procedure

Confirm in Cloudflare that the existing named tunnel keeps the hostname mapped to `http://127.0.0.1:18080`. Keep its current security and challenge rules. The switch changes only which local Caddy container listens on 18080. The production cutover to 18080 is complete. The following records the migration from the prior fictional project. Use it only for that migration or a verified equivalent recovery rehearsal.

```bash
read -rp 'Approved prior Compose project: ' APPROVED_PRIOR_PROJECT
mapfile -t old_webs < <(sudo docker ps --filter publish=18080 \
  --filter label=com.docker.compose.service=web --format '{{.ID}}')
test "${#old_webs[@]}" -eq 1
old_web="${old_webs[0]}"
old_project=$(sudo docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}}' "$old_web")
test "$old_project" = "$APPROVED_PRIOR_PROJECT"
mapfile -t old_ids < <(sudo docker ps --filter "label=com.docker.compose.project=$old_project" --format '{{.ID}}')
sleep 61  # Let the previous loopback acceptance request window expire.
sudo docker stop "$old_web"
export PUBLIC_ORIGIN_PORT=18080
if ! public_stack up -d --no-build --no-deps --force-recreate --wait --wait-timeout 90 web ||
   ! python3 -B -m scripts.python.verify_public_corpus "$bundle/manifest.json" --origin http://127.0.0.1:18080; then
  public_stack stop web
  sudo docker start "$old_web"
  exit 1
fi
```

From a separate browser, open **https://rag.mubashar.tech** through the normal Cloudflare flow. Confirm browser-trusted HTTPS, publisher credits, real source references and trilingual reading. Check that `/docs` and `/openapi.json` are unavailable. Do not bypass a challenge. After verification, stop the remaining fictional project containers to free resources. The stored old IDs are from the expected project only.

```bash
sudo docker stop "${old_ids[@]}"
```

Rollback keeps the same Cloudflare route and restores the saved fictional project. In the same shell:

```bash
public_stack stop
sudo docker start "${old_ids[@]}"
curl -fsS http://127.0.0.1:18080/dataset
```

Leave both projects' volumes intact. Oracle trial credits remain temporary. Preserve the source, separate publisher originals and approved checksums for migration.

## Frontend-only production updates

Transfer the reviewed source revision to the existing deployment checkout using the same approved source-only workflow. Use the exact published revision or its byte-verified archive. Run these commands on Oracle from that checkout. The existing environment file selects the genuine public corpus. The build targets the React/Caddy image and the restart touches only the web service.

```bash
set -euo pipefail
cd "$HOME/apps/rag-public-corpus"
export PUBLIC_ORIGIN_PORT=18080
web_stack() {
  sudo env PUBLIC_ORIGIN_PORT="$PUBLIC_ORIGIN_PORT" docker compose -p rag-public-corpus \
    --env-file "$HOME/.config/rag-public-corpus/compose.env" \
    -f dev/production/compose.yml -f dev/production/compose.funnel.yml \
    -f dev/production/compose.public-corpus.yml "$@"
}
web_stack build web
web_stack up -d --no-deps --wait --wait-timeout 90 web
curl -fsS -o /dev/null http://127.0.0.1:18080/
curl -fsS http://127.0.0.1:18080/dataset
```

Verify the new hashed CSS asset and open the publisher attribution and a Hadith with a long publisher URL on a narrow mobile viewport. Check for horizontal overflow. Cloudflare and the API, model, ingestion and database containers stay out of this operation.

## Windows PowerShell 5.1 acceptance runner

Docker Compose writes progress to stderr even when it succeeds. In Windows PowerShell 5.1, merging native stderr into the success pipeline with `2>&1 | Tee-Object` can turn progress into a terminating `NativeCommandError` when `$ErrorActionPreference` is `Stop`. Run Compose directly and check `$LASTEXITCODE` immediately. Use a transcript when a private console record is needed. Run this only for the isolated local acceptance stack and save the log outside the source archive.

```powershell
Start-Transcript -Path '.cache/genuine-acceptance-transcript.log'
try {
  & '.\.cache\run-genuine-local-acceptance.ps1'
  if ($LASTEXITCODE -ne 0) { throw 'Local acceptance failed' }
} finally {
  Stop-Transcript
}
```

## Local verification results

All 8,456 canonical records and corresponding points passed readback. The owner confirmed all 27 language, mode and corpus combinations passed locally and on Oracle. Automated release checks cover 85 backend tests, 18 React tests, five offline fictional smoke cases, the strict React build and static Compose validation. The loopback and mobile checks are functional acceptance, with relevance evaluation reported separately. [Evaluation](EVALUATION.md#public-publisher-profile-acceptance)

## Optional generation and quota

Three conditions apply before enabling GPT-OSS 120B for a publisher corpus.

- Publisher scope. Document a basis per deployed edition for sending retrieved passages to Groq and displaying the resulting commentary. The published reading and republication terms establish a separate basis for verbatim display. Apply the authorization filter before context construction, including on combined searches, and keep ineligible sources retrieval-only.
- Answer quality. Review Arabic, Urdu and English responses for claim-level support, source attribution, language quality and abstention. The fictional comparison does not establish scripture answer quality. Keep exact excerpt and citation validation, evidence separation and retrieval-only fallback.
- Runtime and privacy. Verify the Groq project's active model, Free-only billing, available quota after private usage and data controls. Review user-query privacy, per-client abuse controls, and bounded concurrency. The public edge currently blocks the answer route, FastAPI disables the provider at startup and the API network is internal. A reviewed opt-in would need a bounded answer route, API-only egress, a scoped secret and persistent quota accounting. The two-vCPU host also needs spare capacity for concurrent local retrieval. [Groq Data Controls](https://console.groq.com/docs/your-data)

The private overlay keeps 25 attempts and 25,000 tokens per UTC day. Its SQLite ledger stores aggregate counters and cooldown timestamps across restarts. The client reserves tokens before submission and reconciles against reported usage. HTTP 429 triggers cooldown and retrieval-only fallback, with no automatic retry. The owner verified Free billing and 30 RPM, 1,000 RPD, 8,000 TPM and 200,000 TPD per evaluated model. Actual 429 responses still occurred with Qwen. If hosted processing is later cleared, bound minute-level use and add an edge per-client limit. A possible public allocation ceiling is 750 RPD and 160,000 TPD, leaving 225 attempts and 15,000 daily tokens after the private app's caps. These are planning figures. [Fictional evaluation](EVALUATION.md#fixed-fictional-museum-generation-comparison)

## GitHub publication after owner approval

GitHub Actions validates source on pull requests, main and version tags. It runs tests, an offline smoke check, the strict frontend build and Compose rendering. Deployment stays manual. Keep runtime material outside the Git index. The verified site is linked in the README. Preserve earlier GitHub commits and tags when publishing a source release.

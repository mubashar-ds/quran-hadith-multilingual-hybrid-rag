# Publication checklist

1. Review the exact proposed file list and staged bytes in the fresh repository. Include source, synthetic fixtures, empty environment templates and sanitized research notebooks. Keep actual environment files, SSH keys, cloud configuration, Terraform state and variables, dataset payloads, embeddings, database dumps, checkpoints, caches, recovery artifacts and private handover files out of Git.
2. Scan candidate and staged content for secrets. Review notebook source, metadata, attachments and outputs. Review the clean source export and the outgoing commit tree.
3. Confirm ownership of released code, preserve third-party notices and document corpus attribution. A public repository can be shared under its platform terms. For permission to reuse the original project source, MIT is a reasonable option after the copyright holder approves it. Dependencies, upstream data, translations, embeddings and weights retain their own terms. [MIT license](https://choosealicense.com/licenses/mit/) | [GitHub licensing guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)
4. Run backend and frontend tests and the strict build. Confirm that the demo serves only original fictional records and that the build and clean export contain only approved material. Compare the working release tree with the approved manifest and obtain owner approval before committing, tagging or pushing. Preserve the prior release and history.
5. Enable GitHub secret scanning and push protection where available. Publish only the reviewed branch and tag. Verify repository visibility and the published tree after the push.

## Internet-facing deployment gates

A source-only release and a public running service have separate acceptance checks. The loopback demo uses a private FastAPI container behind Caddy, JSON search and answer routes, and a verified offline model. Only the edge publishes ports. Keep the CRA development server off the public network.

- The production proxy uses Caddy 2.11.9. The API rate limiter uses the ASGI routing path to avoid its dependency on Starlette URL reconstruction. The original private/demo target still needs its own review before any exposure. The Funnel target uses the patched FastAPI and Starlette pins and accepts JSON only. The published form-parsing issue concerns form handling, and Windows StaticFiles is outside the configured Caddy/Linux static-serving path. [Caddy release](https://github.com/caddyserver/caddy/releases/tag/v2.11.9) | [Starlette URL reconstruction advisory](https://osv.dev/vulnerability/PYSEC-2026-161) | [Form parser advisory](https://osv.dev/vulnerability/PYSEC-2026-249) | [Windows StaticFiles advisory](https://osv.dev/vulnerability/PYSEC-2026-2281)
- The existing Transformers, sentence-transformers and PyTorch findings need a compatible upgrade and vector-parity check before widening model inputs or enabling public deployment. The current app checks the eight pinned model files, runs offline, disables remote model code and does not expose model uploads. These safeguards narrow exposure. [Transformers security policy](https://github.com/huggingface/transformers/blob/main/SECURITY.md) | [PyTorch PT2 advisory](https://osv.dev/vulnerability/PYSEC-2026-139)
- The earlier npm review recorded a critical finding in the CRA development-tool chain. The production image serves static build output. Review remaining build and browser dependency findings before publishing a running service. Check current container advisories and verify the configuration on the target host architecture.
- Use fresh credentials for the fictional service. Historical Hugging Face revocation was owner-reported. Historical HadithAPI and PostgreSQL credential rotations remain unverified and must be handled before affected systems are reused. [Hugging Face token guidance](https://huggingface.co/docs/hub/security-tokens) | [HadithAPI documentation](https://www.hadithapi.com/docs/hadiths) | [PostgreSQL password command](https://www.postgresql.org/docs/15/app-psql.html)

## Public demo decision

The [genuine Quran and Hadith public deployment](PUBLIC_CORPUS_DEPLOYMENT.md) is the current candidate. The following fictional demo options document the earlier stage and remain available as rollback guidance.

**Keep a recorded demonstration as a fallback for temporary hosting.** The live publisher deployment and manual publication procedure are documented separately in the [public corpus runbook](PUBLIC_CORPUS_DEPLOYMENT.md). The private actual-corpus stack uses Oracle E5 trial capacity. Check the promotion end date and remaining credits in the account console. Treat VM-based links as temporary until replacement capacity is verified. A public hostname does not keep the VM running. Preserve private backups and the pinned source release for migration. [Oracle trial expiration](https://docs.oracle.com/en-us/iaas/Content/GSG/Tasks/signingup_topic-What_Happens_When_the_Promotion_Expires.htm)

| Option | Assessment |
| --- | --- |
| Vercel Hobby | A stable HTTPS frontend hostname is possible for eligible personal/noncommercial use. It does not supply an origin for this private Compose deployment. A rewrite still requires a reachable, trusted origin. Browser-direct requests would additionally require exact-origin CORS. The frontend host alone is not a usable live demo. |
| Cloudflare Quick Tunnel | No domain purchase is required. The hostname changes on restart and has no uptime guarantee. Suitable for an approved scheduled test on fictional evidence, for short-lived use. |
| Named Cloudflare Tunnel | Preferred for a stable live demo if an existing domain or delegated Cloudflare zone is already available. Browser-trusted HTTPS at the edge and outbound-only connection to Caddy are compatible with a private backend. Domain control and sustainable compute are unresolved. |
| Tailscale Funnel | No purchased domain. A beta option with a provider-managed hostname and bandwidth limits. It requires another account/client and does not solve the Oracle trial lifetime. |

[Vercel domains](https://vercel.com/docs/domains/working-with-domains) | [Hobby terms](https://vercel.com/docs/plans/hobby) | [External rewrites](https://vercel.com/docs/routing/rewrites) | [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) | [Named tunnel prerequisites](https://developers.cloudflare.com/tunnel/get-started/) | [Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel)

### Owner actions after separate approval

1. Confirm the recording or public display rights for the exact material. Use the fictional fixture unless both source and translation display rights are established. Cloud processing, recording, public display and external inference are separate permissions. Record the fictional fixture while the private deployment is available.
2. If pursuing a stable live demo, confirm sustainable compute and a Cloudflare-managed hostname already under your control. Otherwise publish the video alone. For an approved one-off preview use a temporary tunnel only during the session.
3. Use the separate fictional Compose project with hosted generation disabled and an empty corpus authorization list. Reuse Caddy and same-origin React. Bind the origin to loopback, keep API and database ports unpublished, and publish only the deliberate public routes. Deny generation and canonical-library access at the public edge. Set bounded request, concurrency and rate controls. Revalidate the documented deployment-relevant dependencies before exposure.
4. In Cloudflare, create a named tunnel only after the gates pass. Configure its public hostname against the private fictional Caddy origin. If the origin uses its private CA, configure connector trust with that CA and the correct origin server name, or use a dedicated loopback HTTP origin with no public listener. Do not bypass certificate verification. Tunnel egress requires no public inbound rule. From an unauthenticated browser and independent network, check trusted HTTPS, the three fictional notes, blocked routes, expected 413/429 behavior, and absence of direct API/store access.
5. State what queries are processed and retained. Avoid storing query bodies or passage text in access logs and avoid using sensitive examples. Keep Groq off in the public demo. Local budgets reset per worker and do not replace Groq organization-level Free limits or abuse controls. Verify effective account limits before any separately approved private generation. Remove the live link if compute or TLS fails, and keep the recording and runbook as the permanent alternative. [Groq rate limits](https://console.groq.com/docs/rate-limits) | [Groq data controls](https://console.groq.com/docs/your-data)

## Tailscale Funnel fictional demo

The retired fictional Funnel overlay used its own Compose project with new PostgreSQL and Qdrant volumes. It serves only the existing fictional transit seed. The API and stores use internal networks, and the API has no outbound route. Caddy binds the sole host port, `127.0.0.1:18080`, and accepts only the React page and its static assets, JSON `POST /search`, and `GET /dataset`. Caddy admin is disabled. The API keeps its 30 searches per minute and two in-flight searches per worker. Caddy caps bodies at 8 KiB and bounds header, body and upstream wait times. The application access log is disabled. Do not enter private queries in the public demo.

The public Linux API image has a separate dependency lane. It uses FastAPI 0.162.1 and Starlette 1.10.0, the versions already checked for the private corpus runtime. It updates the public encoder packages separately from the historical environment. The runtime still mounts only the read-only, hash-verified BGE-M3 checkpoint, forces weights-only loading, runs offline, and exposes no training, compilation, model upload or tokenizer-save path. CRA and the development server stay in the build environment. Only static assets are deployed, and the edge excludes source maps. This is a targeted review of the documented gates. Validate the upgraded encoder and the HTTP isolation checks before enabling Funnel.

Public encoder pins are FlagEmbedding 1.4.2, Transformers 5.10.0, sentence-transformers 5.6.0, PEFT 0.22.0 and CPU PyTorch 2.13.0. The Transformers and sentence-transformers pins meet the fixes in the cited save and model-loading advisories. CPU PyTorch is outside the documented PT2 advisory's affected range, and no PT2 or model upload route is exposed. Qdrant 1.16.3 runs single-node with clustering disabled. PostgreSQL remains on major 15, using 15.20 in this overlay. [Transformers advisory](https://osv.dev/vulnerability/PYSEC-2026-3929) | [sentence-transformers advisory](https://osv.dev/vulnerability/PYSEC-2026-4164) | [PyTorch advisory](https://osv.dev/vulnerability/PYSEC-2026-139)

Local Linux x86-64 containers passed the loopback smoke check. The only new host listener was 127.0.0.1:18080. The three fictional records were consistent, Groq was off, all three search modes returned the expected fixture, restricted routes and source maps returned 404, and an oversized POST returned 413. An eight-request burst returned two successful searches and six 429 responses. The API had no default IPv4 route. The patches passed 75 backend tests, 17 React tests, the strict public image build, pip check and Caddy validation. Across three fictional query vectors, dense cosine rounded to 1.000000000 and every sparse index matched, with maximum absolute weight change of 1.64e-7. No Tailscale or Oracle runtime verification was performed.

### Local verification

Use Node.js 22 and Python 3.11. Run the existing unit and React suites and the strict build. Render, build and start the overlay on local Docker using the existing validated BGE-M3 directory and a fresh private Compose environment. Keep the project name separate from other work.

```powershell
$env:CI = 'true'
.\.venv\Scripts\python.exe -B -m pytest -q
Push-Location frontend
npm.cmd test -- --watchAll=false --runInBand
$env:REACT_APP_FICTIONAL_DEMO = '1'
$env:REACT_APP_RETRIEVAL_ONLY = '1'
npm.cmd run build
Pop-Location

docker compose -p rag-funnel-localcheck --env-file .cache/funnel-local.env -f dev/production/compose.yml -f dev/production/compose.funnel.yml config --quiet
docker compose -p rag-funnel-localcheck --env-file .cache/funnel-local.env -f dev/production/compose.yml -f dev/production/compose.funnel.yml up -d --build --wait --wait-timeout 300
.\.venv\Scripts\python.exe -B -m scripts.python.verify_funnel_demo --rate-limit
docker compose -p rag-funnel-localcheck --env-file .cache/funnel-local.env -f dev/production/compose.yml -f dev/production/compose.funnel.yml stop
```

Set only `SITE_HOST=http://localhost`, `BGE_M3_MODEL_DIR` (absolute local checkpoint path), and a fresh `POSTGRES_PASSWORD` in the ignored local env file. There is no Groq configuration. The smoke test uses fictional questions only.

### Owner deployment from Windows

Use the source-only repository root. Review the tracked files and the four explicitly listed additions. The archive reads reviewed working-tree files and includes the new public configuration. No corpus transfer is needed.

```powershell
$OciHost = Read-Host 'Ubuntu SSH destination (ubuntu@host)'
$OciKey = Read-Host 'Path to the existing SSH private key'
$paths = @(git ls-files) + @(
  'dev/production/Caddyfile.funnel',
  'dev/production/compose.funnel.yml',
  'dev/production/requirements-public.txt',
  'scripts/python/verify_funnel_demo.py'
)
$paths | Sort-Object -Unique | Set-Content -Encoding ascii .cache/funnel-source-files.txt
tar.exe -czf .cache/oracle-funnel-source.tar.gz -T .cache/funnel-source-files.txt
if ($LASTEXITCODE -ne 0) { throw 'Source packaging failed' }
Get-FileHash -Algorithm SHA256 .cache/oracle-funnel-source.tar.gz
scp.exe -i "$OciKey" .cache/oracle-funnel-source.tar.gz "${OciHost}:oracle-funnel-source.tar.gz"
if ($LASTEXITCODE -ne 0) { throw 'Source transfer failed' }
```

Compare the Ubuntu `sha256sum ~/oracle-funnel-source.tar.gz` with the workstation digest and review `tar -tzf ~/oracle-funnel-source.tar.gz` before extracting. On Ubuntu:

```bash
set -e
set +x
umask 077
read -rp 'Existing fictional Compose project name: ' demo_project
target="$HOME/apps/$demo_project"
settings_dir="$HOME/.config/$demo_project"
mkdir -p "$target" "$settings_dir"
tar -xzf "$HOME/oracle-funnel-source.tar.gz" -C "$target"
cd "$target"
test -d /srv/models/bge-m3-verified
df -h /
free -h
settings="$settings_dir/compose.env"
if [ ! -e "$settings" ]; then
  {
    printf 'SITE_HOST=http://localhost\nBGE_M3_MODEL_DIR=/srv/models/bge-m3-verified\n'
    printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)"
  } > "$settings"
fi
funnel_stack() {
  sudo docker compose -p "$demo_project" --env-file "$settings" \
    -f dev/production/compose.yml -f dev/production/compose.funnel.yml "$@"
}
funnel_stack config --quiet
funnel_stack up -d --build --wait --wait-timeout 300
funnel_stack ps
python3 -B -m scripts.python.verify_funnel_demo --rate-limit
ss -ltn '( sport = :18080 )'
```

Expect only `127.0.0.1:18080` for the new listener, three fictional records, and no API or store bindings. Check memory and disk during model initialization. Keep both existing projects and volumes intact. Run the local smoke again after any restart or dependency change.

### Activation and shutdown

Proceed only after the dependency and loopback verification gates pass. Confirm MagicDNS, HTTPS certificates, the node's Funnel policy permission, and no existing port-443 Tailscale service on the node. Use a neutral node name since the issued public certificate can be visible in certificate transparency. Funnel is publicly accessible and uses the node's provider-managed hostname. It remains dependent on the VM, account and trial capacity. [Funnel requirements](https://tailscale.com/docs/features/tailscale-funnel) | [Funnel CLI](https://tailscale.com/docs/reference/tailscale-cli/funnel)

```bash
sudo tailscale funnel status
sudo tailscale funnel --bg --https=443 http://127.0.0.1:18080
sudo tailscale funnel status
```

Copy the HTTPS URL shown by Tailscale. Verify the trusted certificate and repeat the smoke test from an independent client with `python3 -B -m scripts.python.verify_funnel_demo --origin "$FUNNEL_URL"`. Do not bypass certificate checks. If any check fails, shut down the exposure first.

```bash
sudo tailscale funnel --bg --https=443 http://127.0.0.1:18080 off
sudo tailscale funnel status
funnel_stack stop
```

Stopping this project preserves its volumes. No changes are needed on the private corpus stack or its tunnel.

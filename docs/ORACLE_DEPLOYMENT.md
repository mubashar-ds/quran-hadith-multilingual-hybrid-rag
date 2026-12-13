# Oracle Cloud deployment

The owner verified separate fictional and actual-corpus stacks on a private Dubai VM.Standard.E5.Flex host with Ubuntu 24.04 x86-64, two vCPUs, 8 GB nominal RAM and a 50 GB boot volume. Access uses Caddy HTTPS through an SSH tunnel. Temporary Oracle trial credits fund the current host. The private corpus stack and verification commands are described in the [authorized corpus runbook](AUTHORIZED_CORPUS_DEPLOYMENT.md). Public access remains gated by the [publication checklist](PUBLICATION.md#internet-facing-deployment-gates).

## Historical ARM64 template

The following ARM64 instructions document the original alternative design. The A1 instance was not provisioned or runtime-tested. The public DNS and ingress instructions below apply only to a separately approved fictional demonstration.

## Host

Use an Always Free-eligible **Ubuntu 24.04 LTS AArch64** image, **VM.Standard.A1.Flex**, **2 OCPUs**, **12 GB RAM** and a **50 GB boot volume**. Use the prepared VCN, public subnet and internet gateway in the tenancy home region. The owner reports that Dubai returns out-of-capacity even for smaller A1 shapes. Wait for Always Free capacity and check tenancy quotas before creating an instance. [OCI Always Free limits](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) | [OCI platform images](https://docs.oracle.com/en-us/iaas/Content/Compute/References/images.htm)

Once authorized, assign a public IP, point the DNS A record to it, and publish an AAAA record only if the IPv6 endpoint is reachable. Permit TCP 80 and 443 through the OCI network and host firewalls. Restrict TCP 22 to the operator's address. Leave 5432, 6333, 6334 and 8000 without public ingress. Caddy obtains and renews certificates and redirects HTTP. [Caddy automatic HTTPS](https://caddyserver.com/docs/automatic-https)

## Install on the approved host

Sign in as the authorized operator. In the following commands, use the reviewed source-only project directory as the working directory. The source transfer must exclude all private configuration, handover files, model files and historical corpus assets.

```bash
test "$(dpkg --print-architecture)" = arm64
. /etc/os-release
test "$VERSION_CODENAME" = noble
df -h /
free -h

sudo apt-get update
sudo apt-get install -y ca-certificates curl openssl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<'EOF'
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: noble
Components: stable
Architectures: arm64
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker compose version
```

These commands assume a fresh Ubuntu host without conflicting Docker packages. [Docker Engine installation](https://docs.docker.com/engine/install/ubuntu/)

Download the eight pinned public BGE-M3 files directly on the host. The runner verifies their hashes and refuses unexpected alternate weights. [Pinned BGE-M3 checkpoint](https://huggingface.co/BAAI/bge-m3/tree/5617a9f61b028005a4858fdac845db406aefb181)

```bash
set -e
model_dir=/srv/models/bge-m3-verified
revision=5617a9f61b028005a4858fdac845db406aefb181
sudo install -d -m 0755 "$model_dir"
for file in colbert_linear.pt config.json pytorch_model.bin sentencepiece.bpe.model sparse_linear.pt special_tokens_map.json tokenizer.json tokenizer_config.json; do
  sudo curl --fail --silent --show-error --location --retry 3 \
    "https://huggingface.co/BAAI/bge-m3/resolve/$revision/$file" -o "$model_dir/$file"
  sudo chmod 0644 "$model_dir/$file"
done
read -r -p 'Public DNS hostname: ' site_host
test -n "$site_host"
umask 077
if [ ! -e dev/production/.env ]; then
  {
    printf 'SITE_HOST=%s\nBGE_M3_MODEL_DIR=%s\n' "$site_host" "$model_dir"
    printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)"
    printf 'LLM_FREE_PLAN_CONFIRMED=0\nLLM_API_KEY=\n'
  } > dev/production/.env
fi
site_host=$(sed -n 's/^SITE_HOST=//p' dev/production/.env)
test -n "$site_host"
compose() {
  sudo docker compose -p rag-oracle --env-file dev/production/.env -f dev/production/compose.yml "$@"
}
compose config --quiet
compose build
compose up -d --wait --wait-timeout 300
compose ps
curl -fsS "https://$site_host/health"
curl -fsS "https://$site_host/dataset"
curl -fsS -H 'Content-Type: application/json' \
  --data '{"text":"Which platform does the blue shuttle depart from?","mode":"hybrid","corpus":"hadith","top_k":3}' \
  "https://$site_host/search"
df -h /
sudo docker system df
```

Confirm three fictional notes, consistent counts, generation off and a result for fictional note 1. Check DNS, publicly trusted HTTPS, private ports, image sizes, cold start and memory on the actual host. Preserve the project-scoped volumes and keep private backups before replacing the instance. `compose stop` stops without deleting volumes. Log rotation bounds each service to three 10 MB files.

## Local production-topology check

Use the same primary Compose file with [the x86-64 loopback override](../dev/production/compose.local.yml), an independent project name and the existing verified checkpoint mounted read-only. Set `SITE_HOST=https://localhost` and use an ignored environment file with a fresh local-only password. The override forces Groq off. The local commands require Compose 2.24.4 or later for the port replacement. After startup, obtain the local Caddy CA so the smoke check verifies TLS without bypassing validation.

```bash
local_compose() {
  docker compose -p rag-prod-localcheck --env-file dev/production/.env.local \
    -f dev/production/compose.yml -f dev/production/compose.local.yml "$@"
}
local_compose up -d --build --wait --wait-timeout 300
mkdir -p .cache
local_compose cp web:/data/caddy/pki/authorities/local/root.crt .cache/rag-local-ca.crt
curl --cacert .cache/rag-local-ca.crt -fsS https://localhost:18443/dataset
```

The Linux x86-64 production-topology smoke test passed locally on Docker Desktop. It used the same production images built for the local architecture, a two-CPU API quota and a loopback-only port. The HTTPS client verified the local Caddy CA, loaded the React assets, and exercised live model inference, PostgreSQL hydration, Qdrant ranking and retrieval-only fallback. The three fictional records survived API and database container restarts. The API and both stores had no published ports. Oversized requests returned 413 and the shared request limit returned 429.

## Operating limits and gates

One FP32 worker uses two Torch threads. The API admits up to two simultaneous search or answer requests and 30 per rolling minute. Caddy caps those bodies at 8 KiB. If Groq is enabled after explicit Free-plan confirmation, the defaults are 25 requests and 25,000 estimated tokens per UTC day, subject to provider caps. These counters are in memory and reset on restart. Only the fixed fictional questions and evidence are eligible for external inference.

Before public access, review the outstanding production dependency advisories and validate native CPU inference, public certificate issuance and the no-public-databases configuration. Keep historical corpus uploads, public display and hosted generation blocked pending the operation-specific source permissions in [data provenance](DATA_PROVENANCE.md).

# syntax=docker/dockerfile:1
# agent-base — the homelab agent platform's harness image (ADR-077/078, docs/agents/).
#
# Bundles the *harnesses* (goose + opencode + claude-code + codex, homelab FU-066 / agent-runtime#146) plus the *common* project toolchain that recurs across
# the agent-target repos (python/uv/kubectl/gitleaks) on a devbox/nix base. The cloned repo's own
# devbox.json stays AUTHORITATIVE and still runs at startup (boot-from-git) — baking here is purely a
# /nix-store cache-warm: it realises the shared closure at build time so the runtime `devbox install`
# only has to fetch the project-specific delta (k3d/helm/ansible/… stay out of this image). Versions
# track the projects' specifiers so the store paths line up; on drift the worst case is a runtime
# re-fetch, never a wrong toolchain.
#
# One image, two launch modes (see agents/agent-session.sh):
#   • non-interactive — the coordinator runs a recipe headless           → branch + PR
#   • interactive     — you `exec` a shell and drive goose/opencode by hand → branch + PR
# Same scope/secrets/lifecycle either way; only the command differs.
#
# Base = the upstream devbox image (nix + devbox preinstalled, real Debian userland so `exec`
# gives a shell). Version tag, not `latest` (homelab FU-240): the image's devbox is the CLI every
# agent pod runs against the stacks' devbox.lock files, and it must equal the homelab runner image's
# `ARG DEVBOX_VERSION` — homelab's Renovate moves both as the `devbox CLI` group.
FROM jetpackio/devbox:0.23.1

USER root
# procps: `ps`, which Claude Code's process-tree kill needs (the nix package used to carry its own).
RUN mkdir -p /opt/agent /work && chown -R devbox:devbox /opt/agent /work \
    && apt-get update && apt-get install -y --no-install-recommends procps && rm -rf /var/lib/apt/lists/*

# Materialize the harness layer from the committed lock → deterministic goose/opencode versions.
# This layer is TWO things, not just a cache-warm: (1) the PLATFORM interpreter/toolchain that the
# base scripts run on — `agent-finalize` runs on THIS python 3.15, `agent-git-token`/`gh` on THIS
# gh, etc. — outside any project `devbox run`, so it's decoupled from whatever a stack pins; and
# (2) a warm /nix store, so a project's runtime `devbox install` is cache-hits for the shared
# closure (a project pinning a DIFFERENT python just fetches that delta; it never changes what the
# base scripts use). Bump python here = a platform decision; a stack's python lives in ITS devbox.json.
# python rides a commit-pinned nixpkgs flake ref (`…#python315`) because devbox's search index still
# resolves python@3.15 to 3.15.0rc2 (homelab#2610); swap back to `python@3.15` once
# `devbox search python@3.15` resolves a final. The weekly devbox-update never moves it (@latest only).
WORKDIR /opt/agent
COPY --chown=devbox:devbox agent-base/devbox.json agent-base/devbox.lock ./
USER devbox
RUN devbox install

# devbox's glibc-patch BUILDER, baked. A project that lists a search-index python (`python@3.15`;
# devbox's PatchAuto patches every package named `python`) gets a generated glibc-patch flake whose
# derivation's builder is `github:jetify-com/devbox/<THIS devbox's version>#default` — devbox
# built FROM SOURCE, never in cache.nixos.org, so a ride must compile it, and its go-modules
# fixed-output fetch dials proxy.golang.org, which the ride egress policy denies: `devbox install`
# then dies with "Cannot build …-nix-shell-env.drv" after ~4 min of retries (homelab platform retro
# r14, 2026-11-30: 1298 POLICY_DENIED drops to proxy.golang.org from openrouter-operator). Until
# #196 this layer's own `python@3.11` built the builder as a side effect; the flake-ref python does
# not, so it is built here on purpose. Same flake ref, same store path the runtime flake resolves.
RUN set -eu; \
    export PATH="$PATH:/home/devbox/.nix-profile/bin:/nix/var/nix/profiles/default/bin"; \
    v="$(devbox version)"; \
    nix --extra-experimental-features 'nix-command flakes' build --no-link --print-out-paths \
      "github:jetify-com/devbox/${v}#packages.x86_64-linux.default" > /tmp/patch-builder; \
    test -x "$(cat /tmp/patch-builder)/bin/devbox"; \
    "$(cat /tmp/patch-builder)/bin/devbox" version | grep -qxF "$v"; \
    echo "glibc-patch builder: $(cat /tmp/patch-builder)"

# Put the harness profile on PATH for every shell/exec (interactive + headless). This is why the
# base scripts always resolve THIS python/gh, never the cloned project's — a project's profile is
# only on PATH inside `devbox run`.
ENV PATH=/opt/agent/.devbox/nix/profile/default/bin:$PATH

# VERSION SETS (homelab#2014 shape (a), operator ruling 2026-10-10). claude-code and kubectl are
# members of sets that must agree across the worker (this image), the coordinator/reviewer
# (agent-coordinator) and the seat — and kubectl must stay bounded to the fleet's Kubernetes minor,
# which this repo's `kubectl@latest` is not. Both therefore come from ONE homelab file,
# `version-sets/devbox.lock` (the stamp, written by homelab's weekly devbox-update), and land in a
# version-set bin dir that SHADOWS the harness profile. The build passes CLAUDE_CODE_VERSION /
# KUBECTL_VERSION as ARGs (build-image.yaml sparse-fetches the stamp); the installed binaries must
# report them. An EMPTY ARG is filled from the same stamp (the ADD), so ci.yaml and a bare build are
# pinned too.
#   • kubectl — the stamp's exact nixpkgs flake ref, built and required to land on the stamp's store
#     path (no re-resolution — the devbox search index is not consulted).
#   • claude-code — Anthropic's own release binary (homelab ADR-179), NOT nixpkgs: the nix package
#     only re-fetched this same file, behind a channel that can sit a week. The binary is checked
#     against the sha256 the stamp records, and a stamp that records one for a DIFFERENT version
#     than the one being built FAILS the build (a stale copy of the stamp, or a version override
#     without its sum) — never a silent fall back to an unpinned sum. A one-off override names
#     both: CLAUDE_CODE_VERSION + CLAUDE_CODE_SHA256. Only a stamp that records no sha256 at all
#     (the nix-shaped entry, until homelab's first re-stamp) takes the sum from that release's
#     own manifest. It runs behind a two-line wrapper that turns the self-updater
#     and the install-location checks off — an image never updates itself (the nix wrapper did the
#     same). It uses its built-in ripgrep; `ps` (its process-tree kill) is the procps in the image.
ARG CLAUDE_CODE_VERSION=""
ARG KUBECTL_VERSION=""
ARG CLAUDE_CODE_SHA256=""
ADD --chown=devbox:devbox https://raw.githubusercontent.com/teststuffstash/homelab/master/version-sets/devbox.lock /opt/agent/version-sets.lock
RUN set -eu; \
    export PATH="$PATH:/home/devbox/.nix-profile/bin:/nix/var/nix/profiles/default/bin"; \
    mkdir -p /opt/agent/version-set/bin /opt/agent/version-set/libexec; \
    stamp() { jq -er --arg t "$1" --arg f "$2" '.packages | to_entries[] | select(.key | startswith($t + "@")) | .value | if $f == "ref" then .resolved elif $f == "path" then .systems["x86_64-linux"].store_path elif $f == "sha256" then (.systems["x86_64-linux"].sha256 // "") else .version end' /opt/agent/version-sets.lock; }; \
    out="$(stamp kubectl path)"; \
    nix --extra-experimental-features 'nix-command flakes' build --no-link --print-out-paths "$(stamp kubectl ref)" > /tmp/vs-out; \
    grep -qxF "$out" /tmp/vs-out; \
    for b in "$out"/bin/*; do ln -sf "$b" /opt/agent/version-set/bin/; done; \
    cc="${CLAUDE_CODE_VERSION:-$(stamp claude-code version)}"; kc="${KUBECTL_VERSION:-$(stamp kubectl version)}"; \
    printf '%s\n' "$cc" | grep -qxE '[0-9]+\.[0-9]+\.[0-9]+'; \
    rel="https://downloads.claude.ai/claude-code-releases/$cc"; \
    sum="$CLAUDE_CODE_SHA256"; sumsrc="the CLAUDE_CODE_SHA256 build arg"; ssum="$(stamp claude-code sha256)"; \
    if [ -z "$sum" ] && [ -n "$ssum" ]; then \
      sumsrc="the stamp"; \
      if [ "$(stamp claude-code version)" != "$cc" ]; then \
        echo "claude-code $cc is not the version the stamp pins a sha256 for ($(stamp claude-code version)) — a stale stamp copy, or an override without CLAUDE_CODE_SHA256" >&2; exit 1; \
      fi; \
      sum="$ssum"; \
    fi; \
    if [ -z "$sum" ]; then \
      sumsrc="the release manifest (the stamp records no sha256)"; \
      curl -fsSL --retry 3 -o /tmp/claude-manifest.json "$rel/manifest.json"; \
      test "$(jq -r .version /tmp/claude-manifest.json)" = "$cc"; \
      sum="$(jq -er '.platforms["linux-x64"].checksum' /tmp/claude-manifest.json)"; \
    fi; \
    printf '%s\n' "$sum" | grep -qxE '[0-9a-f]{64}'; \
    curl -fsSL --retry 3 -o /opt/agent/version-set/libexec/claude "$rel/linux-x64/claude"; \
    echo "$sum  /opt/agent/version-set/libexec/claude" | sha256sum -c -; \
    chmod 755 /opt/agent/version-set/libexec/claude; \
    printf '%s\n' '#!/bin/sh' '# The version-set claude (Dockerfile §VERSION SETS): the image is the pin, so no self-update.' \
      'export DISABLE_AUTOUPDATER=1 DISABLE_INSTALLATION_CHECKS=1' \
      'exec /opt/agent/version-set/libexec/claude "$@"' > /opt/agent/version-set/bin/claude; \
    chmod 755 /opt/agent/version-set/bin/claude; \
    rm -f /tmp/claude-manifest.json /tmp/vs-out; \
    command -v ps >/dev/null; \
    /opt/agent/version-set/bin/claude --version | grep -qF "$cc"; \
    /opt/agent/version-set/bin/kubectl version --client | grep -qF "v${kc#v}"; \
    echo "version set: claude-code $cc (sha256 from $sumsrc), kubectl ${kc#v}"
ENV PATH=/opt/agent/version-set/bin:$PATH

USER root
COPY agent-base/entrypoint.sh /usr/local/bin/agent-entrypoint
COPY agent-base/agent-finalize /usr/local/bin/agent-finalize
COPY agent-base/agent-storm-watchdog /usr/local/bin/agent-storm-watchdog
COPY agent-base/agent-codex /usr/local/bin/agent-codex
RUN chmod +x /usr/local/bin/agent-entrypoint /usr/local/bin/agent-finalize /usr/local/bin/agent-storm-watchdog /usr/local/bin/agent-codex
# Login shells (bash -l) re-read /etc/profile and would drop the harness bin from PATH; re-add it so
# interactive sessions and recipes find goose/opencode regardless of shell type.
RUN printf 'export PATH=/opt/agent/version-set/bin:/opt/agent/.devbox/nix/profile/default/bin:$PATH\n' > /etc/profile.d/agent-path.sh

# Pre-seed the claude harness (homelab FU-066): a headless `claude -p` in a fresh pod would otherwise
# stop on the onboarding wizard, the /work/repo trust dialog, or the bypass-permissions warning — the
# same three prompts the agent-coordinator image seeds (keep the two in sync). Auth is deliberately
# NOT here: the pod carries only ANTHROPIC_BASE_URL + an opaque `ref:` token; the egress proxy
# injects the real subscription credential (ADR-087 leg A).
RUN mkdir -p /home/devbox/.claude \
    && printf '%s\n' '{"hasCompletedOnboarding":true,"projects":{"/work/repo":{"hasTrustDialogAccepted":true}}}' \
        > /home/devbox/.claude.json \
    && printf '%s\n' '{"permissions":{"allow":["Bash(*)","Read(*)","Edit(*)","Write(*)","WebSearch(*)","WebFetch(*)"]},"skipDangerousModePermissionPrompt":true}' \
        > /home/devbox/.claude/settings.json \
    && chown -R devbox:devbox /home/devbox/.claude /home/devbox/.claude.json

# Run as a NUMERIC non-root uid so Kubernetes `runAsNonRoot` can verify it without a per-pod
# runAsUser (the 'devbox' user is uid 1000 in the base image).
USER 1000:1000
WORKDIR /work
# entrypoint preps the repo (clone + branch + project `devbox install`), then exec's CMD:
# a recipe for headless, or `bash -l` for interactive. Override CMD per launch.
ENTRYPOINT ["/usr/local/bin/agent-entrypoint"]
CMD ["bash", "-l"]

# PDG Chat: architecture, auth and deployment

## Overview

PDG Chat is a LibreChat instance with the `pdg-mcp` server preinstalled. Users sign in once with the PDG Keycloak realm, pick a model, and get the Arctic Data Center tools and their interactive map views in the chat. It runs as two Helm releases in the `pdg` namespace on software-dev: `pdg-chat` (LibreChat) and `pdg-mcp`. The same stack runs locally with Docker Compose from `deploy/compose`.

| Component | Role | software-dev | Local compose |
| --- | --- | --- | --- |
| LibreChat v0.8.9 | Chat UI and API; calls models and MCP tools on the user's behalf | `pdg-chat.software-dev.ncsa.illinois.edu` | `chat.localhost` |
| MCP App sandbox | Same LibreChat, second hostname; serves the frame that interactive views run in | `pdg-chat-sandbox.software-dev.ncsa.illinois.edu` | `sandbox.chat.localhost` |
| pdg-mcp (FastMCP) | Arctic Data Center tools and the map / time series views | `pdg-mcp.software-dev.ncsa.illinois.edu` | `pdg-mcp.localhost` |
| Keycloak, PDG realm | Sign-in and the `mcp-user` approval role | `keycloak.software-dev.ncsa.illinois.edu` | `keycloak.localhost` (optional) |
| MongoDB | Users, chats, saved model keys (encrypted) | Bitnami subchart | `mongodb` container |
| Meilisearch | Conversation search; rebuilt from MongoDB | subchart, no volume | `meilisearch` container |
| Edge proxy and TLS | Routes hostnames to services | Traefik with Let's Encrypt | Caddy with its local CA |
| Models | Lumen (shared key) plus user-keyed OpenAI, Anthropic, Google and any OpenAI-compatible API | external | external |

```mermaid
flowchart LR
  browser["User's browser<br/>chat page + view frame"]
  sandbox["Sandbox host<br/>2nd hostname, same LibreChat;<br/>runs the interactive views"]
  librechat["LibreChat<br/>PDG Assistant + models<br/>forwards the user's token"]
  mongo["MongoDB + Meilisearch<br/>users, chats, saved keys"]
  keycloak["Keycloak, PDG realm<br/>client librechat, mcp-user"]
  mcp["pdg-mcp<br/>tools + ui:// views<br/>checks JWKS, issuer, role"]
  models["Models<br/>Lumen (shared key)<br/>OpenAI, Anthropic, Google<br/>or OpenAI-compatible"]

  browser -- chat --> librechat
  browser -- view frame --> sandbox
  sandbox -. same server .- librechat
  librechat -- OIDC login --> keycloak
  librechat -- user token --> mcp
  mcp -- JWKS --> keycloak
  librechat -- model calls --> models
  librechat --> mongo
```

The browser talks only to LibreChat and to the sandbox host. LibreChat signs the user in with Keycloak and forwards that user's token to pdg-mcp, which checks it against the same realm.

## Auth: one sign-in for chat and tools

One Keycloak sign-in covers both LibreChat and pdg-mcp. The token LibreChat gets at login is forwarded to pdg-mcp on every tool call, so users never see a second login.

1. The user clicks **Sign in with PDG**. LibreChat runs the OIDC authorization-code flow against the PDG realm with the confidential client `librechat`.
2. LibreChat checks the access token for the realm role `mcp-user` (`OPENID_REQUIRED_ROLE`, read from `realm_access.roles`). Users without it can't sign in. Self-registered users get no role until an admin grants it in Keycloak, and that grant is the approval step.
3. `OPENID_REUSE_TOKENS=true` makes LibreChat keep the Keycloak tokens in the user's session and refresh them, instead of issuing only its own session token.
4. When a chat calls a PDG tool, LibreChat sends the request to pdg-mcp with `Authorization: Bearer {{LIBRECHAT_OPENID_ACCESS_TOKEN}}`, the user's current Keycloak access token. `requiresOAuth: false` stops LibreChat starting a separate OAuth login for the MCP server.
5. pdg-mcp validates the token as it would for any MCP client: signature against the realm's JWKS, issuer equal to the realm URL, expiry, and the `mcp-user` role. Audience checking is off (`auth.audience: ""`), which is what lets a token issued to the `librechat` client be used here.
6. pdg-mcp's per-user rate limits apply to chat users exactly as they do to direct MCP clients.

The realm has two clients. `librechat` (confidential) is for the chat. `pdg-mcp` (public) is for MCP clients that connect to pdg-mcp directly, such as Claude, using pdg-mcp's own OAuth discovery. Both produce tokens pdg-mcp accepts, and both are gated by the same `mcp-user` role.

If audience checking is ever turned on, the `librechat` client needs an audience mapper that adds pdg-mcp's audience to its tokens. Otherwise every tool call from the chat will be rejected.

## Models

New chats open in the **PDG Assistant** preset: Lumen with the PDG tools already on and a system prompt telling the model to use them and not invent datasets. Every other model is a normal LibreChat endpoint. The picker currently shows only PDG Assistant and Lumen; the rest are configured but hidden. Every switch is listed in [`librechat-ui-options.md`](librechat-ui-options.md).

| Endpoint | Key | Notes |
| --- | --- | --- |
| PDG Assistant (model spec) | Lumen shared key | Default for new chats; PDG tools on; carries the PDG system prompt |
| Lumen | Shared server key, `LUMEN_API_KEY` | All usage billed to that key |
| OpenAI, Anthropic, Google | Each user's own key | Built-in endpoints, `*_API_KEY=user_provided` |
| Your own (OpenAI-compatible) | User's own key and base URL | OpenRouter, vLLM, Ollama and similar; must be a public address reachable from the server |

Because `modelSpecs` is set, LibreChat hides every endpoint not listed in `modelSpecs.addedEndpoints`. That list (now `["Lumen"]`) names each endpoint that appears in the model picker.

Outside PDG Assistant, users turn the tools on per chat: tick **PDG Arctic Data Center** in the MCP dropdown under the message box. The model must support tool calling. The PDG system prompt only comes with the preset.

Agents, skills, prompts, memories, code runner, web search, the ⊕ model comparison and other LibreChat features are switched off under `interface:`. See [`librechat-ui-options.md`](librechat-ui-options.md).

## Interactive views and the sandbox host

Interactive views only work if LibreChat has a sandbox page on a different hostname from the chat. Without one, every view shows "Interactive view could not be loaded."

**How a view renders.** Four pdg-mcp tools are linked to a view: `search_datasets` and `search_portal_datasets` to the search map, `show_lakes` to the lake map, and `get_lake_timeseries` to the time series chart. Each view is an HTML page pdg-mcp serves as a `ui://` resource, declaring the outside hosts it loads from (`cdn.jsdelivr.net` for Leaflet and the MCP Apps library, plus the map tile servers). LibreChat embeds a sandbox page in the chat, the sandbox loads the view inside its own frame, and the tool result is passed in over `postMessage`. The view never touches the chat's cookies or session.

**Why the separate hostname.** The sandbox frame runs scripts with `allow-same-origin`. On the chat's own origin, a view's scripts could reach the LibreChat session. LibreChat v0.8.9 therefore refuses to build the frame when `mcpAppSandbox.url` is empty or on the chat's origin, and marks the view failed without making a request. That was the original symptom: no errors in any server log, and no network request from the browser.

**The fix.**

- A second hostname that proxies to the same LibreChat: `sandbox.chat.localhost` (Caddy) and `pdg-chat-sandbox.software-dev.ncsa.illinois.edu` (a second ingress host).
- `mcpAppSandbox.url` in `librechat.yaml` points at `https://<sandbox host>/api/mcp/sandbox`. That route needs no login.
- `MCP_SANDBOX_FRAME_ANCESTORS` is set to the chat's URL, so only the chat can embed the sandbox page.

**The blank-map fix.** With the sandbox working, the lake map still showed no imagery and no lakes. LibreChat lays the frame out hidden while it loads, so Leaflet measured a 0×0 map. `fitBounds` then zoomed to the maximum level, which shows Esri's "Map data not yet available" tiles and leaves the lakes off screen. Both maps now call `invalidateSize()` on every resize and just before fitting, and cap the fit at zoom 14. Any new map view needs the same treatment.

## Configuration reference

The compose files and the chart carry the same LibreChat config. `deploy/compose/librechat.yaml` must be kept in sync with `configYamlContent` in `charts/pdg-chat/values.yaml`. Only the hostnames and the pdg-mcp URL differ.

| File | Holds |
| --- | --- |
| `deploy/compose/librechat.yaml` | LibreChat config for local: endpoints, PDG Assistant spec, `addedEndpoints`, `mcpServers.pdg`, `mcpSettings`, `mcpAppSandbox` |
| `deploy/compose/docker-compose.yml` | Services; LibreChat env (`DOMAIN_*`, `MONGO_URI`, `MCP_SANDBOX_FRAME_ANCESTORS`); Caddy network aliases so containers resolve the public hostnames |
| `deploy/compose/Caddyfile` | Hostname → service routes, TLS from Caddy's local CA |
| `deploy/compose/.env` | Local secrets and OpenID settings; generated by `init-env.sh`, never committed |
| `charts/pdg-chat/values.yaml` | `configEnv` (OpenID, provider keys, sandbox ancestors), `configYamlContent` (same as compose `librechat.yaml`), ingress hosts, storage |
| `charts/pdg-mcp/values.yaml` | pdg-mcp host, Keycloak realm, `mcp-user` role, audience (empty) |
| Secret `librechat-credentials-env` | `CREDS_KEY`, `CREDS_IV`, `JWT_SECRET`, `JWT_REFRESH_SECRET`, `MEILI_MASTER_KEY`, `OPENID_SESSION_SECRET`, `OPENID_CLIENT_SECRET`, `LUMEN_API_KEY`, `mongodb-root-password` |

Key settings:

| Setting | Where | Value and why |
| --- | --- | --- |
| `OPENID_REQUIRED_ROLE` | LibreChat env | `mcp-user`: approval gate for the chat |
| `OPENID_REUSE_TOKENS` | LibreChat env | `true`: keeps the Keycloak token so it can be forwarded |
| `mcpServers.pdg.headers.Authorization` | librechat.yaml | `Bearer {{LIBRECHAT_OPENID_ACCESS_TOKEN}}` |
| `mcpServers.pdg.requiresOAuth` | librechat.yaml | `false`: no second login |
| `mcpServers.pdg.url` | librechat.yaml | Compose: `http://pdg-mcp:8000/mcp` plus `mcpSettings.allowedAddresses`. Chart: the public URL, because LibreChat blocks private addresses |
| `mcpSettings.apps` | librechat.yaml | `true`: render interactive views |
| `mcpAppSandbox.url` | librechat.yaml | `https://<sandbox host>/api/mcp/sandbox` |
| `MCP_SANDBOX_FRAME_ANCESTORS` | LibreChat env | The chat's URL |
| `modelSpecs.addedEndpoints` | librechat.yaml | Endpoints to show next to PDG Assistant; currently `["Lumen"]` |
| `interface.*` | librechat.yaml | Feature switches; see [`librechat-ui-options.md`](librechat-ui-options.md) |
| `ARCTICDATA_MCP_AUTH_*` | pdg-mcp env | `REALM_URL`, `BASE_URL`, `REQUIRED_ROLE=mcp-user`, `AUDIENCE` empty |

`CREDS_KEY` and `CREDS_IV` encrypt the model keys users save. Changing either makes every user re-enter their keys.

## Deployment notes

**Local (Docker Compose), from `deploy/compose`:**

1. `./init-env.sh` writes `.env` with generated secrets.
2. `docker compose --profile keycloak up -d --build` starts everything, including a local Keycloak. Drop `--profile keycloak` to use an external realm.
3. Open `https://chat.localhost` in Chrome or Firefox. Trust Caddy's root CA to skip the certificate warnings, and visit `sandbox.chat.localhost` once if the browser hasn't trusted it yet.
4. After a `librechat.yaml` or `.env` change: `docker compose up -d --force-recreate librechat`. After a pdg-mcp code or view change: `docker compose up -d --build pdg-mcp`.
5. Run `docker compose` from `deploy/compose`, or pass `-f`. From the repo root it picks up another project's compose file. The LibreChat service is `librechat`, not `api`: `docker compose exec librechat npm run list-users`.

**software-dev (Helm), one time:**

- [ ] Keycloak `librechat` client: confidential, standard flow, redirect `https://pdg-chat.software-dev.ncsa.illinois.edu/oauth/openid/callback`, `roles` as a default scope.
- [ ] Secret `librechat-credentials-env` in `pdg` (keys under Configuration reference).
- [ ] DNS record for `pdg-chat-sandbox.software-dev.ncsa.illinois.edu` pointing at the same Traefik as `pdg-chat`. Let's Encrypt issues its certificate on the first request.

**software-dev, each release:**

1. Publish a new pdg-mcp image (CI) and roll it out with the `pdg-mcp` chart; this carries view changes such as the map fix.
2. `helm dependency build charts/pdg-chat`
3. `helm --kube-context software-dev -n pdg upgrade --install pdg-chat charts/pdg-chat`
4. Check: the model picker lists PDG Assistant and Lumen, `show_lakes` draws imagery and lakes, and a user without `mcp-user` can't sign in.

**Gotchas:**

- LibreChat upgrades: bump the chart dependency and `librechat.image.tag` together, commit `Chart.lock`, and read the release notes for `librechat.yaml` changes. MCP Apps settings such as `mcpAppSandbox` are new and still moving.
- A view that fails with no server error is usually the sandbox. Open the browser console and look for whether an iframe to the sandbox host was created at all.
- Keep the compose `librechat.yaml` and the chart's `configYamlContent` in step; drift between them is the most likely cause of "works locally, broken on software-dev".
- Users need a model that supports tool calling, or the PDG tools are silently ignored.

Full install steps and troubleshooting: [`docs/admin-guide.md`](admin-guide.md) (Hosted chat) and [`deploy/compose/README.md`](../deploy/compose/README.md).

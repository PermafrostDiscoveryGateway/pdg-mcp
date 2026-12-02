# Local LibreChat + pdg-mcp stack

A local copy of the hosted chat (`charts/pdg-chat`), for trying it out and testing changes before deploying to software-dev.

| URL | Service |
| --- | --- |
| https://chat.localhost | LibreChat v0.8.9 |
| https://keycloak.localhost | Keycloak with a `PDG` realm (optional, `--profile keycloak`) |
| https://pdg-mcp.localhost/mcp | pdg-mcp, built from this checkout |

Also in the stack: MongoDB, Meilisearch (conversation search), and Caddy, which serves everything over HTTPS. LibreChat only accepts an HTTPS OpenID issuer, so TLS is needed even locally. Caddy issues the certificates from its own local CA, and LibreChat and pdg-mcp are set up to trust it.

## Start

```bash
./init-env.sh
```

This writes `.env` with random secrets. Then set `LUMEN_BASE_URL` (ending in `/v1`), `LUMEN_DEFAULT_MODEL` and `LUMEN_API_KEY` in `.env`.

With a local Keycloak:

```bash
docker compose --profile keycloak up -d --build
```

Or against an existing Keycloak, such as the software-dev PDG realm: set `OPENID_ISSUER` and `OPENID_CLIENT_SECRET` in `.env`, add `https://chat.localhost/oauth/openid/callback` to that client's redirect URIs, then:

```bash
docker compose up -d --build
```

## Use

1. Open https://chat.localhost in Chrome or Firefox. Safari may not resolve `*.localhost` names. The browser warns about the certificate the first time you visit each host; to avoid that, trust Caddy's CA (see below).
2. Click **Sign in with PDG**, then **Register** on the Keycloak page and create an account. You're sent back to the chat's login page with an error: new accounts can't sign in until an admin approves them.
3. Approve the account, the same way as on software-dev (see the admin guide):
   1. Open https://keycloak.localhost/admin and sign in as `admin` with `KEYCLOAK_ADMIN_PASSWORD` from `.env`.
   2. Switch to the **PDG** realm, open **Users**, and pick the account.
   3. **Role mapping → Assign role**, filter by realm roles, and assign `mcp-user`.
4. Sign in again. New chats start in the **PDG Assistant** preset: Lumen, using `LUMEN_API_KEY` from `.env`, with the PDG tools already on. Ask, for example, "Find Arctic Data Center datasets about thermokarst lakes." Other models in the menu ask for your own key.

### Trust Caddy's CA (optional)

```bash
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./caddy-root.crt
```

```bash
sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain ./caddy-root.crt
```

Remove it later from **Keychain Access → System** ("Caddy Local Authority").

## Common tasks

| Task | Command |
| --- | --- |
| Rebuild pdg-mcp after code changes | `docker compose up -d --build pdg-mcp` |
| Apply `librechat.yaml` or `.env` changes | `docker compose up -d --force-recreate librechat` |
| Logs | `docker compose logs -f librechat pdg-mcp` |
| Stop | `docker compose --profile keycloak down` |
| Stop and delete all data | `docker compose --profile keycloak down -v` |

Keycloak keeps registered accounts and role grants in the `keycloak-data` volume, so they survive restarts. The realm settings and clients come from `keycloak/PDG-realm.json`, which is imported only while that volume is empty. After editing the file, reset Keycloak, which deletes every account in it, and then restart LibreChat and pdg-mcp so they pick up its new signing keys:

```bash
docker compose --profile keycloak rm -sf keycloak && docker volume rm pdg-chat_keycloak-data && docker compose --profile keycloak up -d keycloak && docker compose restart librechat pdg-mcp
```

LibreChat keeps sessions in memory, so everyone has to sign in again after LibreChat restarts.

## Differences from the Helm chart

- `librechat.yaml` here mirrors `configYamlContent` in `charts/pdg-chat/values.yaml`, but points at the `pdg-mcp` container and lists it in `mcpSettings.allowedAddresses`. On software-dev, LibreChat uses pdg-mcp's public URL. Keep the two in sync.
- MongoDB is the official `mongo` image here and `bitnamilegacy/mongodb` in the chart.
- There is no separate login proxy (for example oauth2-proxy) in front of LibreChat. LibreChat signs users in with Keycloak itself and needs their token to call pdg-mcp, so a proxy would only add a second login.

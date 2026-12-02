# PDG Chat: UI and model options

PDG Chat runs a trimmed-down LibreChat: the model picker shows only **PDG Assistant** and **Lumen**, and most LibreChat features are switched off. Everything here is config. To turn something back on, change one value and restart LibreChat; no code changes are needed.

Edit both copies of the LibreChat config. Keeping them in sync is manual:

- Local: `deploy/compose/librechat.yaml`
- software-dev: `configYamlContent` in `charts/pdg-chat/values.yaml`

Options were checked against the schema in LibreChat **v0.8.9**. Check them again after a LibreChat upgrade.

## Feature switches (`interface:`)

### Features

| Key | What it controls | LibreChat default | PDG Chat |
| --- | --- | --- | --- |
| `agents` | Agent Builder and the agent picker. Also takes `{use, create, share, public}` | on | **off** |
| `skills` | Skills panel. Also takes `{use, create, share, public}` | on | **off** |
| `prompts` | Saved prompt library. Also takes `{use, create, share, public}` | on | **off** |
| `memories` | Per-user memory across chats | on | **off** |
| `runCode` | Code interpreter button | on | **off** |
| `webSearch` | Web search toggle | on | **off** |
| `fileSearch` | Search over uploaded files (RAG) | on | **off** |
| `fileCitations` | Citations from file search | on | **off** |
| `schedules` | Scheduled and recurring chats. Use `{use: false, create: false}`: a bare `false` stops the scheduler but leaves the UI permission on | on | **off** |
| `remoteAgents.use` | Remote agents | — | **off** |
| `marketplace.use` | Agent marketplace | — | **off** |
| `mcpServers` | MCP tools dropdown under the message box | — | `use: true`; users can't add, share or publish servers |

### Chat window

| Key | What it controls | LibreChat default | PDG Chat |
| --- | --- | --- | --- |
| `modelSelect` | Model picker in the header | on | **on** (PDG Assistant and Lumen) |
| `parameters` | Temperature and other model settings in the side panel | on | **off** |
| `presets` | Saved presets | on | **off** |
| `multiConvo` | ⊕ side-by-side comparison of two models | on | **off** |
| `contextUsage` / `contextCost` | Token and cost meter | on | **off** |
| `mascot` | Welcome-screen mascot | — | **off** |
| `bookmarks` | Conversation bookmarks | on | on (default) |
| `temporaryChat` | Temporary (incognito) chats | on | on (default) |
| `sharedLinks` | Share-a-conversation links | on | on (default) |
| `feedback` | Thumbs up/down on responses | — | default |

Branding options, all unset: `customWelcome`, `landingFooter`, `privacyPolicy`, `termsOfService`.

## Models

Two layers decide which models users see.

| Layer | Where | Current value | Effect |
| --- | --- | --- | --- |
| Model picker | `modelSpecs.addedEndpoints` in librechat.yaml | `["Lumen"]` | Picker shows PDG Assistant (from `modelSpecs.list`) and Lumen. Other endpoints are hidden but still configured |
| Server endpoints | `.env` (compose) or `librechat.librechat.configEnv` (chart) | `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_KEY` = `user_provided` | Turns the built-in providers on, each with the user's own key |
| Server endpoints, hard off | `ENDPOINTS` env var | not set (commented out in `.env.example`) | `ENDPOINTS=custom` keeps only the custom endpoints (Lumen, Your own). Others are turned off on the server, not just hidden |

The endpoints you can list in `addedEndpoints`:

| Endpoint name | Key | Notes |
| --- | --- | --- |
| `Lumen` | Shared server key (`LUMEN_API_KEY`) | **Shown** |
| `openAI` | User's own key | Hidden |
| `anthropic` | User's own key | Hidden |
| `google` | User's own key | Hidden |
| `Your own (OpenAI-compatible)` | User's own key and base URL | Hidden |

To bring back every model, set:

```yaml
addedEndpoints: ["Lumen", "openAI", "anthropic", "google", "Your own (OpenAI-compatible)"]
```

`addedEndpoints` can't read environment variables; LibreChat substitutes `${VAR}` only in fields such as `apiKey` and `baseURL`. Changing the picker therefore means editing librechat.yaml, not `.env`.

## Applying a change

- Local, from `deploy/compose`: `docker compose up -d --force-recreate librechat`
- software-dev: `helm --kube-context software-dev -n pdg upgrade --install pdg-chat charts/pdg-chat`

LibreChat writes the `agents`, `prompts`, `memories` and similar switches into its role permissions at startup. If a feature still shows after a change, check that LibreChat restarted and then reload the browser.

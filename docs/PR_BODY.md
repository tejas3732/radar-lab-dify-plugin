# Plugin Submission

## Plugin information

- **Author**: radar-lab
- **Plugin name**: radar_lab
- **Version**: 0.1.0
- **Source repository**: https://github.com/tejas3732/radar-lab-dify-plugin
- **Contact**: hello@getradarlab.com

## Submission type

- [x] New plugin
- [ ] Version update

## What changed

New tool plugin for [Radar Lab](https://getradarlab.com), newsletter sponsorship intelligence: which brands sponsor which newsletters, and how that changes over time.

- **Tools:** 16 Dify tools. 4 work on Radar Lab's free plan; the others need Radar Lab Pro, and 5 of those also need a business connected in Radar Lab.
- **How it calls Radar Lab:** each tool calls Radar Lab's existing MCP endpoint (`https://app.getradarlab.com/api/mcp/radar`, `tools/call`) with the authorization's OAuth access token. Radar Lab enforces plans, limits and account isolation on every call.
- **Read-only:** the plugin only reads data. It never writes, pays, sends messages or fetches user-supplied URLs.
- **Outputs:** each tool returns a text table, the full JSON, and `status` / `plan` / `message` variables for IF/ELSE branches.
- **Plan-aware:** a tool the user's plan lacks returns `status: plan_required` with an upgrade link, without calling Radar Lab.

## Risk level

- [ ] Low risk
- [x] Medium risk
- [ ] High risk

It sends user tool inputs to an external service (Radar Lab) and uses OAuth 2.0 user credentials.

## Required checks

- [x] I have read and followed the [Marketplace submission requirements](https://github.com/langgenius/dify-plugins/blob/main/docs/plugin-submission-requirements.md).
- [x] I have read and comply with the [Plugin Development Guidelines](https://docs.dify.ai/en/develop-plugin/publishing/standards/contributor-covenant-code-of-conduct).
- [x] I tested this plugin on Dify Community Edition and Dify Cloud, or documented any limitation below.
- [x] The package contains only files needed at runtime.
- [x] The package does not contain secrets, local credentials, `.env` files, `.git` directories, virtual environments, caches, logs, or IDE files.
- [x] The package does not contain executables or bundled binaries, or I explained why they are required below.
- [x] The plugin README includes setup steps, usage instructions, required APIs or credentials, connection requirements, and the source repository link.
- [x] The plugin includes `PRIVACY.md` or a hosted privacy policy, and `manifest.yaml` references it.
- [x] All user-facing text is primarily in English, with any localized README files following the [i18n guidance](https://docs.dify.ai/en/develop-plugin/features-and-specs/plugin-types/multilingual-readme).

## Security and privacy notes

- **Sensitive capabilities:** none from the list (no command or code execution, SQL, SSH, browser automation, file operations, arbitrary URL fetching or proxying, and no health, financial, biometric or children's data).
- **Network:**
  - The plugin reaches one fixed host, `app.getradarlab.com`, declared in `manifest.yaml` `network.domains`. No user input ever forms a URL.
  - `getradarlab.com` appears only as an upgrade link in messages.
  - Every request has redirects off and TLS verification on.

**Sign-in (OAuth 2.0 authorization code + PKCE S256 + dynamic client registration):**

- **Why the design is stateless.** Dify keeps no plugin storage between building the authorization URL and the callback. So nothing is stored; everything is signed, or derived from a key the admin sets once:
  - `connection_key` is a random value of 43 or more characters (`openssl rand -base64 32`). The workspace admin saves it in the OAuth client settings, and Dify stores it encrypted. The plugin refuses short or low-variety keys before contacting Radar Lab.
  - `state = base64url(payload) "." base64url(HMAC-SHA256(connection_key, "state|" + payload))[:16 bytes]`.
  - The payload holds a random nonce, the issue time, a hash of the callback URL and the client id registered for this sign-in. It is **signed, not encrypted**, and contains no secret.
  - **The PKCE verifier is derived, never transmitted or stored:** `verifier = base64url(HMAC-SHA256(connection_key, "pkce|" + payload))`. Only its S256 challenge goes into the authorization URL. Without the key, nobody who sees the URL can work out the verifier.
- **On callback, before any token request,** the plugin:
  - checks the signature in constant time;
  - checks the age (at most 600 s, with 60 s clock skew);
  - checks that the callback-URL hash and the client id match.

  Then it exchanges the code with the derived verifier.
- **Each sign-in registers a public client** through Radar Lab's dynamic client registration, using Dify's exact callback URL. So it works on Dify Cloud and on any self-hosted address, with no client secret.
- **Refresh tokens rotate on every renewal.** The plugin rejects a renewal that does not rotate, and never retries a refresh.

**Callback binding and login CSRF (reviewed against Dify's code):**

- **What Dify already does.** Before the plugin sees the callback, Dify (`ToolOAuthCallback`) requires the `context_id` cookie:
  - It is set on the admin's browser when the admin starts authorization. It is `HttpOnly` and `SameSite=Lax`, and lasts 5 minutes.
  - It is stored in Redis, bound to that admin's user id, tenant and plugin, and consumed once (`getdel`).
  - So a callback link opened by anyone who did not start a sign-in in the last 5 minutes is refused by Dify.
- **What the plugin adds.** The plugin's own `state` binds the callback to the workspace's connection key, the callback URL and the client id. A `state` made in another workspace fails the signature check.
- **Residual risk (low, disclosed):**
  - The plugin's `state` is not tied to a specific Dify user. The SDK gives the plugin no user id when it builds the URL.
  - So someone who knows the same workspace's connection key could, in theory, get a fellow admin who is mid-sign-in to open a crafted callback link within those 5 minutes. The admin's Dify would then connect the attacker's Radar Lab account.
  - This needs admin access to the same workspace's OAuth settings, and it exposes no Radar Lab data to the attacker beyond the tool queries that would follow.
- **Logging:**
  - The plugin never logs codes, verifiers, keys or tokens. Error messages are generic, and network errors drop exception details.
  - The plugin also filters the two SDK debug log lines that print raw incoming payloads.
- **Data:**
  - Tool inputs go to Radar Lab only. Dify stores the tokens.
  - There is no caching or shared state between authorizations, so a Free authorization can never see a Pro answer. Radar Lab also enforces plans on every call.
- **Privacy policy:** `PRIVACY.md`.

## Local validation

```
python3 validator/validate-difypkg.py radar_lab-0.1.0.difypkg   # dify-marketplace-toolkit, 14 Dec 2026
```

**Result: 0 blocking failures. 4 warning categories, each explained:**

- `python_safety`, credential-like return values (`radar_oauth.py`, `provider/radar_lab.py`). These are the OAuth results the SDK requires `_oauth_get_credentials` / `_oauth_refresh_credentials` to return *to Dify*. They are never logged or sent elsewhere.
- `prohibited_financial_activity`. A false positive on the PRIVACY.md sentence saying the plugin *cannot* see billing or payment details. There are no payments or transfers.
- `access_domains`. Calls go to `app.getradarlab.com` only, as declared. `getradarlab.com` is a link in messages, not a call.
- `dependency_vulnerabilities`. Pinned `dify_plugin==0.11.1`, `requests==2.34.2` and `werkzeug==3.1.9`, with no known vulnerabilities.

**Other checks:**

- **Unit tests:** `pytest`, 57 passed. They cover:
  - sign-in and token rotation;
  - tampered, foreign, expired and mismatched `state`;
  - weak keys;
  - secret-free errors and logs;
  - per-plan tool and input filtering;
  - every HTTP error class, including redirects not followed.
- **Package contents:** 48 runtime files, about 40 KB. No tests, docs, `.env`, `.git` or virtual environment.

## Reviewer notes

**Tested live against Radar Lab Production (14 Dec 2026):**

| Environment | What was tested | Result |
|---|---|---|
| Dify Cloud (Sandbox), remote debug | Free and Pro sign-ins in one workspace; all 16 tools in workflows; an AI agent (gpt-5); an unattended scheduled run; automatic token renewal with rotation for both accounts | Pass |
| Dify Cloud, the packaged `.difypkg` installed as a local plugin | Installed; 16 tools listed; scheduled workflow with a Free and a Pro tool | Pass. One Pro call took over 60 s on the first run after install; the retry passed in 5.9 s |
| Dify Community Edition 1.21.0 (Docker), packaged `.difypkg` | Installed via the console upload with `FORCE_VERIFYING_SIGNATURE=false`; 16 tools listed; OAuth sign-in with an `http://localhost:8088` callback (dynamic registration accepted it); a Pro tool run in a workflow | Pass (sign-in complete; tool success in 14.3 s on first call) |

**Known limitations:**

- **Pro without a business:** not tested live, because no such account was available. It is covered by unit tests against Radar Lab's published tool list.
- **Disconnecting in Radar Lab** removes all of that user's AI app connections. The user then authorizes again in Dify.
- **Self-hosted installs of a local package** need `FORCE_VERIFYING_SIGNATURE=false` or a trusted key (standard Dify behaviour). Marketplace installs are signed by Dify.
- **New Radar Lab tools** need a new plugin version.

**Screenshots:** `docs/screenshots/` in the source repository.

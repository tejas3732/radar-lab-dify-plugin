## Local DIFYPKG Validation Summary

- Report directory: (local report folder)
- Blocking failures: 0
- Warning categories: 4
- Environment/check execution failures: 0

| Check | Type | Status | Findings |
|---|---|---|---|
| `package_contents` | blocking | PASS | No findings. |
| `package_secrets` | blocking | PASS | No findings. |
| `package_binaries` | blocking | PASS | No findings. |
| `manifest_metadata` | blocking | PASS | No findings. |
| `readme_metadata` | blocking | PASS | No findings. |
| `package_dependencies` | blocking | PASS | No findings. |
| `python_compile` | blocking | PASS | No findings. |
| `python_safety` | warning | PASS | radar_oauth.py:187: return value may expose credential-like values: return tokens |
| `prohibited_financial_activity` | warning | PASS | strong manual review required: official Dify Marketplace guidelines prohibit financial transactions, including payments, asset transfers, and token transfers |
| `access_domains` | warning | PASS | detected 2 outbound domain(s) by static scan: |
| `dependency_vulnerabilities` | warning | PASS | dependency source: requirements.txt (3 pinned, 0 unpinned) |

### Skipped checks
- sensitive capability disclosure blocking check requires --pr-body-file
- PR title/body language and template checks require GitHub PR metadata
- Marketplace duplicate-version check requires Marketplace/PR workflow context
- plugin install and upload-package tests are not run by this local validator

### Warnings for review
- python_safety:
  - radar_oauth.py:187: return value may expose credential-like values: return tokens
  - provider/radar_lab.py:25: return value may expose credential-like values: return tool_catalog.plan_from_tool_names(radar_client.list_tool_names(access_token))
  - provider/radar_lab.py:31: return value may expose credential-like values: return ToolOAuthCredentials( credentials={**{k: tokens[k] for k in ("access_token", "refresh_token", "client_id")}, "plan": plan}, expires_at=int(time.time()) + tokens["expires_in"
  - provider/radar_lab.py:60: return value may expose credential-like values: return _credentials(tokens, plan)
  - provider/radar_lab.py:72: return value may expose credential-like values: return _credentials(tokens, plan)
- prohibited_financial_activity:
  - strong manual review required: official Dify Marketplace guidelines prohibit financial transactions, including payments, asset transfers, and token transfers
  - payment processing: PRIVACY.md:23: - It cannot change anything in your Radar Lab account, see billing or payment details, or contact anyone.
- access_domains:
  - detected 2 outbound domain(s) by static scan:
  -   app.getradarlab.com [domain] (radar_oauth.py:30)
  -   getradarlab.com [domain] (tool_catalog.py:21)
  - 2 of 2 outbound call site(s) build their address at runtime; those hosts cannot be extracted statically
  - domains reached by this plugin are missing from manifest.yaml network.domains: getradarlab.com
- dependency_vulnerabilities:
  - dependency source: requirements.txt (3 pinned, 0 unpinned)
  - no known vulnerabilities in the pinned dependency set


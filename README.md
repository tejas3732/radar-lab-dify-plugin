# Radar Lab for Dify

**Author:** radar-lab · **Version:** 0.1.0 · **Type:** tool plugin
**Source:** https://github.com/tejas3732/radar-lab-dify-plugin

Newsletter sponsorship intelligence from [Radar Lab](https://getradarlab.com). Radar Lab reads thousands of newsletters and records which brands sponsor which newsletters. This plugin brings that data into Dify workflows and agents: see where any company advertises, find newsletters to sponsor, and (with Radar Lab Pro) track competitors, brand events, mentions and company news.

## Tools

| Tool | Free | Pro | Pro + business |
|---|:-:|:-:|:-:|
| Brand sponsorships: which newsletters a company sponsored, with dates, repeats and proof | ✓ | ✓ | ✓ |
| Search newsletters: by keyword, market or similarity, optionally only ones that take sponsors | ✓ | ✓ | ✓ |
| Newsletter details: sponsors, frequency, trend, and (Pro) prices and contacts | ✓ | ✓ | ✓ |
| Market snapshot: how many brands advertise in a market, the most active and newest | ✓ | | |
| Brands in a market | | ✓ | ✓ |
| Brand events: first seen, bursts, went quiet, came back | | ✓ | ✓ |
| Brand mentions: newsletters that wrote about a brand in articles, not ads | | ✓ | ✓ |
| Company news: funding, acquisitions and launches newsletters reported | | ✓ | ✓ |
| Compare brands: 2 to 4 brands side by side | | ✓ | ✓ |
| Company intelligence: identity, sponsorship, signals, editorial and evidence | | ✓ | ✓ |
| Related advertisers: brands that sponsor the same newsletters | | ✓ | ✓ |
| Best newsletters to sponsor, picked for your business | | | ✓ |
| Newsletters your competitors use and you don't | | | ✓ |
| What's new for your business | | | ✓ |
| Fresh finds: newly found newsletters that fit you | | | ✓ |
| Check-in: a weekly briefing for your business | | | ✓ |

All 16 tools appear in Dify. A tool your plan does not include returns `status: plan_required` with a plain explanation and never calls Radar Lab, so no data outside your plan is fetched.

## Setup

You need a Radar Lab account (free at https://app.getradarlab.com). Radar Lab Pro unlocks the Pro tools.

1. Install **Radar Lab** from the Dify Marketplace.
2. Open **Integrations → Tools → Radar Lab** and click **Setup OAuth Client**. A workspace admin does this once.
3. In **Connection key**, paste a random value of at least 43 characters, for example the output of `openssl rand -base64 32`. Dify stores it encrypted, and the plugin uses it to protect each sign-in. Use a different value in each Dify workspace. There is no client ID or secret to copy: Radar Lab registers Dify automatically.
4. Click **Save and Authorize**, sign in to Radar Lab, and click **Allow** on the consent page. If you have Radar Lab Pro, pick the business to connect, or none to get Pro without a business.

Tip: sign in at https://app.getradarlab.com in the same browser first. Dify's sign-in window expires after a few minutes, so a slow email-code sign-in can end with "context_id not found". If that happens, just click Authorize again.

### Free and Pro in one workspace

Each authorization is fixed to the plan you chose when you allowed it. You can add several (for example a Free one and a Pro one) and pick which one each node or agent uses. The plugin reads the plan at sign-in and at each renewal, and labels its answers with it.

## Outputs

Every tool returns:

- `text`: a ready-made Markdown table when the answer has one, otherwise a one-line summary or the explanation.
- `json`: Radar Lab's full answer, plus `plan` and `ignored_inputs` (inputs your plan does not accept, dropped rather than sent).
- Variables `status`, `plan` and `message` for IF/ELSE branches. Common statuses: `found`, `available`, `ready`, `ok`, `not_found`, `choose_company`, `limit_reached`, `plan_required`, `invalid`.

Facts are what Radar Lab observed in newsletters, not spend or results. A missing sighting does not mean a brand did not advertise.

## Limits and errors

- Free has daily and monthly limits, shown in each answer's `usage`. A repeat lookup of the same company is free.
- When Radar Lab is busy or rate-limited, the tool raises an error that says when to retry, so Dify's retry and error branches apply.
- Sign-in tokens renew automatically (each renewal token works once). If a connection is removed in Radar Lab, the tool asks you to authorize again.

## Privacy and security

See [PRIVACY.md](PRIVACY.md). In short: the plugin sends your tool inputs to Radar Lab (app.getradarlab.com) and nothing else anywhere. Dify stores the sign-in tokens and connection key encrypted. The plugin never logs codes, keys or tokens.

## Support

hello@getradarlab.com · https://getradarlab.com/mcp

## Licence

The code in this repository (the Dify plugin only) is released under the [MIT licence](LICENSE). The licence does not cover Radar Lab's service, backend, data or intelligence, which this plugin reaches through Radar Lab's public MCP endpoint under Radar Lab's own terms.

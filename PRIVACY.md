# Privacy policy: Radar Lab plugin for Dify

Last updated: 14 December 2026

This plugin connects a Dify workspace to Radar Lab, a newsletter sponsorship intelligence service run by Radar Lab (https://getradarlab.com).

## What the plugin sends, and where

- **Tool inputs** you or your agent provide (for example a company name, a market, a newsletter name, a number of results) are sent to Radar Lab at `app.getradarlab.com` over HTTPS, to answer the request.
- **Sign-in requests** go to Radar Lab's sign-in endpoints at `app.getradarlab.com` when a workspace admin authorizes the plugin and when the sign-in renews.
- The plugin sends data to no other service.

## What is stored

- The plugin itself stores nothing between requests.
- **Dify** stores, encrypted, the workspace's connection key and each authorization's access token, renewal token, client ID and Radar Lab plan. Removing an authorization in Dify deletes them there.
- **Radar Lab** keeps the account and usage records described in its privacy policy, including which AI app made a request (this plugin identifies itself as "Dify (Radar Lab plugin)").

## What the plugin does not do

- It does not log sign-in codes, code verifiers, connection keys or tokens.
- It does not read or send personal data from your Dify workspace other than the tool inputs above.
- It cannot change anything in your Radar Lab account, see billing or payment details, or contact anyone.

## Your choices

- Remove an authorization in Dify (**Integrations → Tools → Radar Lab**) to stop the plugin using it.
- Disconnect AI apps in Radar Lab (**Settings**) to revoke access from Radar Lab's side.

Radar Lab's full privacy policy: https://getradarlab.com/privacy
Contact: hello@getradarlab.com

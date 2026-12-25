# PSS Vimm download gateway

This Cloudflare Worker submits the exact hidden form that Vimm publishes on an individual PS3 title page.

It does not guess download URLs, generate tokens, solve Turnstile, or scrape a mirror. It:

1. Checks Vimm's public homepage for a Vault-wide outage notice.
2. Fetches only `https://vimm.net/vault/{numeric-id}`.
3. Finds the official `form#dl-form`, requires `method=POST`, and validates that its action is exactly `https://dl3.vimm.net/`.
4. Copies the hidden form fields as published, including the current `mediaId` and `token`.
5. Sends the same URL-encoded POST to Vimm.
6. Redirects to a Vimm download response or streams the upstream response body without buffering it in Worker memory.

If Vimm is offline, a title has no active form, the form changes, or Vimm returns a human-verification page, the Worker stops and links back to the official item page. It does not try an alternate endpoint.

## Deploy

Requires Node.js 20+ and a Cloudflare account with Workers enabled.

```powershell
cd worker
npm install
npx wrangler login
npm test
npm run deploy
```

Wrangler prints a URL similar to:

```text
https://pss-vimm-download.<your-workers-subdomain>.workers.dev
```

Open that URL with `/health` to confirm the Worker is running.

## Connect PSS

Edit `data/download-config.json` in the repository and set `vimm_download_gateway` to the Worker base URL (without a trailing slash):

```json
{
  "schema": "pss.download-config.v1",
  "vimm_download_gateway": "https://pss-vimm-download.<your-workers-subdomain>.workers.dev"
}
```

Commit the change to `main`. PSS will link the download action to `/download/{vimm-id}` only when the Vimm status JSON says downloads are not offline and a gateway URL is configured. Otherwise it continues to link to the official Vimm item page.

## Important

Vimm's homepage now says: “The Vault has been scrubbed and all files are back online.” The page also retains the older outage paragraph; the Worker explicitly lets that newer restoration update override the historical notice. Individual PS3 title pages can still be unavailable, so the gateway checks each live form before posting.

Vimm pages may also return Cloudflare human verification. The Worker stops when it detects a challenge; complete any required verification on Vimm's own page instead.

Large files are streamed through Cloudflare Workers; they are not written to GitHub or retained by PSS. Cloudflare documents response streaming and no enforced Worker response-body size limit, but actual transfer behavior still depends on Cloudflare's service limits and the upstream connection.

## Local tests

```powershell
npm test
```

The tests exercise form parsing, exact action-host validation, outage detection, and challenge rejection. They do not submit a live Vimm download.

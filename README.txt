PERSONAL ASSISTANT — PHASE TWO: GITHUB PAGES PUBLISHING FOUNDATION

This package builds on the Phase One navigation-fixed project. It adds a
Website Publishing page and a separate secure Cloudflare Worker for the first
automatic publishing provider: GitHub Pages.

FILES
- app.py: adds Website Publishing and connects it to the Website Creator output.
- publishing_service.py: Streamlit-to-Worker API client.
- publishing_worker.js: separate Cloudflare Worker for GitHub App authorization,
  encrypted token storage and GitHub Pages deployment. The Worker also tracks
  repositories it created so it will not overwrite an unrelated existing repo.
- publishing_worker_schema.sql: D1 database tables used by the Worker.
- firebase_service.py, helpers.py, ai_engine.py, daily_quota.py: existing modules.
- requirements.txt: existing Python dependencies; no extra package is required.

IMPORTANT SAFETY DESIGN
- Do NOT replace or modify the existing five-request quota Worker. The publishing
  Worker is a separate Worker with its own D1 database.
- GitHub access tokens are encrypted with AES-GCM and stored in the publishing
  Worker D1 database. They are not written to Firebase or exposed to the browser.
- The Worker validates every app request against Firebase Authentication.
- OAuth state is single-use and expires after ten minutes. PKCE is enabled.
- The first release creates/updates PUBLIC repositories and public GitHub Pages
  websites. A GitHub Pages site is publicly available on the internet.
- Only publish content that is intended to be public. Do not publish secrets,
  passwords, private notes, customer information or private files.
- The current Worker is a first implementation and must be deployed/configured
  and tested before the app's publishing button can work.

SETUP — DO NOT START THIS UNTIL THE CODE FILES HAVE BEEN UPLOADED

A. Create a separate Cloudflare Worker
1. In Cloudflare, create a NEW Worker named personal-assistant-publishing.
2. Open its editor and replace the starter code with publishing_worker.js.
3. Deploy the Worker. Do not edit the existing quota Worker.
4. Create a NEW D1 database named personal-assistant-publishing-db.
5. Open the D1 database Console and run all SQL in publishing_worker_schema.sql.
6. In the new Worker settings, add a D1 database binding:
   Variable name: DB
   Database: personal-assistant-publishing-db
7. Add these Worker variables:
   APP_URL = https://personal-assistant-aroma.streamlit.app
   FIREBASE_API_KEY = the existing Firebase Web API key (this is a public
                      Firebase client key, not a service-account private key)
   GITHUB_CLIENT_ID = the GitHub App Client ID
   GITHUB_APP_SLUG = the GitHub App URL slug
8. Add these Worker secrets (never put them in GitHub or chat):
   GITHUB_CLIENT_SECRET = GitHub App client secret
   TOKEN_ENCRYPTION_KEY = base64 encoding of exactly 32 cryptographically random bytes
9. Deploy the Worker again after the variables, secrets and D1 binding are set.

B. Register a GitHub App for Personal Assistant
1. On GitHub, open Settings > Developer settings > GitHub Apps > New GitHub App.
2. App name: Personal Assistant Website Publisher (or another available name).
3. Homepage URL: https://personal-assistant-aroma.streamlit.app
4. Callback URL: https://YOUR-PUBLISHING-WORKER.workers.dev/oauth/github/callback
   Replace YOUR-PUBLISHING-WORKER with the exact deployed Worker hostname.
5. Under repository permissions, request only the permissions needed for the
   publishing flow:
   - Contents: Read and write
   - Pages: Read and write
   - Administration: Write
   - Repository creation: Write (if offered in the permission list)
6. Keep expiring user access tokens enabled. Do not select the option that
   automatically requests user authorization during installation: Personal
   Assistant starts the full web authorization flow itself after installation,
   using a one-time state value and PKCE.
7. Webhooks are not needed for this first release; disable webhook activation
   if GitHub allows it for this app setup.
8. Save/register the app. Install it on the GitHub account that will own the
   websites, granting only the permissions shown by GitHub. For automatic
   creation of new repositories, choose All repositories during installation.
   This means the app can access all repositories in that account, but only
   with the specific permissions above. If you prefer not to grant account-wide
   repository access, the publishing workflow must be changed to use a
   preselected repository instead of creating repositories automatically.
9. Copy the App Client ID and generate a Client Secret. Put them into the
   Cloudflare Worker variables/secrets described above.
10. Generate TOKEN_ENCRYPTION_KEY as base64 of 32 random bytes. For example,
    in a trusted local Python environment run:
    python -c "import secrets,base64; print(base64.b64encode(secrets.token_bytes(32)).decode())"
    Put the result directly into the Cloudflare Worker secret. Do not send it
    to ChatGPT, put it in GitHub, or reuse it for another service.

C. Configure Streamlit Cloud
1. Open the existing Personal Assistant app's Settings > Secrets.
2. Add this section without deleting or changing any existing sections:

[publishing]
worker_url = "https://YOUR-PUBLISHING-WORKER.workers.dev"

3. Replace the example hostname with the actual Worker URL and save.
4. Let Streamlit Cloud redeploy.

D. Test the connection and publishing
1. Sign in to Personal Assistant.
2. Create and approve a test website in Website Creator.
3. Open Website Publishing.
4. Install the GitHub App if prompted, then select Connect GitHub.
5. Authorize the app on GitHub and return to Personal Assistant.
6. Reopen Website Publishing and confirm the GitHub account is shown as connected.
7. Publish a simple test site. The repository and Pages URL should be shown.
8. GitHub Pages can take several minutes to publish after the first deployment.

CREDENTIALS AND TOKENS
Never paste GitHub Client Secrets, encryption keys, Firebase service-account
keys, or access tokens into chat or commit them to GitHub. The Firebase Web API
key is a client key already used by the app; it is not a service-account secret.

CURRENT SCOPE
- Implemented in code: GitHub App authorization flow, encrypted token storage,
  Firebase identity verification, repository/file publishing and Pages setup.
- Not yet implemented: Cloudflare Pages direct deployment, Netlify, custom
  domain purchase/connection, deletion/revocation UI, or publishing audit log.
- GitHub Pages is for static sites. Websites needing server-side databases,
  account systems, payments or private APIs require additional backend services.

VALIDATION NOTE
Python syntax and JavaScript syntax can be checked locally, but live GitHub OAuth,
Cloudflare D1 and GitHub Pages deployment cannot be confirmed until the Worker
and GitHub App have been configured with real account credentials.

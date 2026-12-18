PERSONAL ASSISTANT PUBLISHING — RAILWAY STARTER

Files in this package:
- server.js: Node.js HTTP server and PostgreSQL adapter for the existing Worker-style code.
- package.json: Node.js package settings and pg dependency.
- schema.sql: PostgreSQL tables.

IMPORTANT:
1. Keep your existing publishing_worker.js in the SAME repository root as server.js.
2. In publishing_worker.js, inside startGithubConnect(), add this line after setting client_id:
   authorize.searchParams.set("scope", "public_repo");
   This grants the OAuth app permission to create/update public repositories for GitHub Pages.
3. The old publishing_worker.js uses env.DB.prepare(...).bind(...).first()/run(). server.js provides a PostgreSQL adapter for those calls.
4. The Railway service must have a PostgreSQL database and DATABASE_URL set.
5. Register this exact callback URL in your GitHub OAuth App after Railway gives you a public domain:
   https://YOUR-RAILWAY-DOMAIN/oauth/github/callback
6. APP_URL must be your Streamlit app URL, without a trailing slash:
   https://personal-assistant-aroma.streamlit.app

Required Railway variables:
APP_URL
GITHUB_CLIENT_ID
GITHUB_CLIENT_SECRET
FIREBASE_API_KEY
TOKEN_ENCRYPTION_KEY
DATABASE_URL (normally supplied by Railway PostgreSQL)

Optional:
GITHUB_APP_SLUG
PGSSLMODE (set to require only if your database provider requires SSL)

TOKEN_ENCRYPTION_KEY must be base64 encoding of exactly 32 cryptographically random bytes.
Do not share it in chat or put it in GitHub.

The service exposes GET /health for a basic health check.
Free Railway services can sleep when idle and have a monthly usage allowance; they are not guaranteed to stay awake forever.

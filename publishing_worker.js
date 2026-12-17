/**
 * Personal Assistant Publishing Worker — Phase Two, GitHub Pages provider.
 *
 * Required Worker variables:
 *   APP_URL, GITHUB_CLIENT_ID, GITHUB_APP_SLUG, FIREBASE_API_KEY
 * Required Worker secrets:
 *   GITHUB_CLIENT_SECRET, TOKEN_ENCRYPTION_KEY (base64-encoded 32 random bytes)
 * Required D1 binding:
 *   DB
 *
 * This Worker is separate from the existing five-request quota Worker.
 */

const GITHUB_API = "https://api.github.com";
const GITHUB_API_VERSION = "2022-11-28";

function json(data, status = 200, origin = "*") {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Access-Control-Allow-Origin": origin,
      "Access-Control-Allow-Headers": "Authorization, Content-Type",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Vary": "Origin",
      "Cache-Control": "no-store",
    },
  });
}

function redirect(url) {
  return Response.redirect(url, 302);
}

function base64ToBytes(value) {
  const binary = atob(value);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

function bytesToBase64(bytes) {
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) binary += String.fromCharCode(bytes[i]);
  return btoa(binary);
}

async function digestHex(value) {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return [...new Uint8Array(digest)].map((x) => x.toString(16).padStart(2, "0")).join("");
}

async function encryptionKey(env) {
  const raw = base64ToBytes(env.TOKEN_ENCRYPTION_KEY || "");
  if (raw.length !== 32) throw new Error("TOKEN_ENCRYPTION_KEY must be base64 for exactly 32 random bytes.");
  return crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["encrypt", "decrypt"]);
}

async function encryptText(env, text) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const encrypted = await crypto.subtle.encrypt(
    { name: "AES-GCM", iv }, await encryptionKey(env), new TextEncoder().encode(text)
  );
  return { value: bytesToBase64(new Uint8Array(encrypted)), iv: bytesToBase64(iv) };
}

async function decryptText(env, value, iv) {
  const decrypted = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: base64ToBytes(iv) },
    await encryptionKey(env),
    base64ToBytes(value)
  );
  return new TextDecoder().decode(decrypted);
}

function allowedOrigin(request, env) {
  const origin = request.headers.get("Origin") || "";
  return origin === env.APP_URL ? origin : env.APP_URL;
}

async function firebaseUser(request, env) {
  const authorization = request.headers.get("Authorization") || "";
  const idToken = authorization.startsWith("Bearer ") ? authorization.slice(7) : "";
  if (!idToken) throw new Error("Sign in to Personal Assistant before connecting a publishing account.");
  const response = await fetch(
    `https://identitytoolkit.googleapis.com/v1/accounts:lookup?key=${encodeURIComponent(env.FIREBASE_API_KEY)}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ idToken }),
    }
  );
  const result = await response.json();
  if (!response.ok || !result.users || !result.users[0] || !result.users[0].localId) {
    throw new Error("Your Personal Assistant sign-in has expired. Please sign in again.");
  }
  return { uid: result.users[0].localId, email: result.users[0].email || "" };
}

async function githubRequest(token, path, method = "GET", body = undefined) {
  const response = await fetch(`${GITHUB_API}${path}`, {
    method,
    headers: {
      "Authorization": `Bearer ${token}`,
      "Accept": "application/vnd.github+json",
      "X-GitHub-Api-Version": GITHUB_API_VERSION,
      "User-Agent": "Personal-Assistant-Website-Publisher",
      ...(body === undefined ? {} : { "Content-Type": "application/json" }),
    },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  let data = {};
  try { data = await response.json(); } catch (_) { /* non-JSON response */ }
  if (!response.ok) {
    const message = data.message || `GitHub returned HTTP ${response.status}.`;
    throw new Error(message);
  }
  return data;
}

async function storeConnection(env, uid, login, tokenData, scope) {
  const access = await encryptText(env, tokenData.access_token);
  const refresh = tokenData.refresh_token ? await encryptText(env, tokenData.refresh_token) : null;
  const now = Math.floor(Date.now() / 1000);
  const accessExpiry = tokenData.expires_in ? now + Number(tokenData.expires_in) : null;
  const refreshExpiry = tokenData.refresh_token_expires_in ? now + Number(tokenData.refresh_token_expires_in) : null;
  await env.DB.prepare(`
    INSERT INTO github_connections (
      firebase_uid, github_login, encrypted_access_token, access_token_iv,
      encrypted_refresh_token, refresh_token_iv, access_token_expires_at,
      refresh_token_expires_at, granted_scope, updated_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(firebase_uid) DO UPDATE SET
      github_login=excluded.github_login,
      encrypted_access_token=excluded.encrypted_access_token,
      access_token_iv=excluded.access_token_iv,
      encrypted_refresh_token=excluded.encrypted_refresh_token,
      refresh_token_iv=excluded.refresh_token_iv,
      access_token_expires_at=excluded.access_token_expires_at,
      refresh_token_expires_at=excluded.refresh_token_expires_at,
      granted_scope=excluded.granted_scope,
      updated_at=excluded.updated_at
  `).bind(
    uid, login, access.value, access.iv,
    refresh?.value || null, refresh?.iv || null,
    accessExpiry, refreshExpiry, scope || "", now
  ).run();
}

async function getFreshConnection(env, uid) {
  const row = await env.DB.prepare(
    "SELECT * FROM github_connections WHERE firebase_uid = ?"
  ).bind(uid).first();
  if (!row) return null;

  const now = Math.floor(Date.now() / 1000);
  if (row.access_token_expires_at && row.access_token_expires_at < now + 120) {
    if (!row.encrypted_refresh_token || (row.refresh_token_expires_at && row.refresh_token_expires_at < now + 120)) {
      throw new Error("Your GitHub App authorization has expired. Please reconnect GitHub.");
    }
    const refreshToken = await decryptText(env, row.encrypted_refresh_token, row.refresh_token_iv);
    const refreshed = await fetch("https://github.com/login/oauth/access_token", {
      method: "POST",
      headers: { "Accept": "application/json", "Content-Type": "application/json" },
      body: JSON.stringify({
        client_id: env.GITHUB_CLIENT_ID,
        client_secret: env.GITHUB_CLIENT_SECRET,
        grant_type: "refresh_token",
        refresh_token: refreshToken,
      }),
    });
    const refreshedData = await refreshed.json();
    if (!refreshed.ok || !refreshedData.access_token) {
      throw new Error("GitHub App authorization could not be refreshed. Please reconnect GitHub.");
    }
    await storeConnection(env, uid, row.github_login, refreshedData, row.granted_scope);
    return getFreshConnection(env, uid);
  }

  return {
    login: row.github_login,
    token: await decryptText(env, row.encrypted_access_token, row.access_token_iv),
  };
}

function slugify(value) {
  const slug = String(value || "website")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9-]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .replace(/-+/g, "-")
    .slice(0, 80);
  return slug || "my-website";
}

function utf8Base64(value) {
  const bytes = new TextEncoder().encode(value);
  return bytesToBase64(bytes);
}

async function githubCallback(request, env) {
  const url = new URL(request.url);
  const code = url.searchParams.get("code");
  const state = url.searchParams.get("state");
  const denied = url.searchParams.get("error");
  if (denied) return redirect(`${env.APP_URL}?publishing=github_denied`);
  if (!code || !state) return redirect(`${env.APP_URL}?publishing=github_error`);

  const stateHash = await digestHex(state);
  const saved = await env.DB.prepare(
    "SELECT firebase_uid, code_verifier FROM github_oauth_states WHERE state_hash = ? AND expires_at > ?"
  ).bind(stateHash, Math.floor(Date.now() / 1000)).first();
  await env.DB.prepare("DELETE FROM github_oauth_states WHERE state_hash = ?").bind(stateHash).run();
  if (!saved) return redirect(`${env.APP_URL}?publishing=github_state_error`);

  const tokenResponse = await fetch("https://github.com/login/oauth/access_token", {
    method: "POST",
    headers: { "Accept": "application/json", "Content-Type": "application/json" },
    body: JSON.stringify({
      client_id: env.GITHUB_CLIENT_ID,
      client_secret: env.GITHUB_CLIENT_SECRET,
      code,
      code_verifier: saved.code_verifier,
      redirect_uri: `${url.origin}/oauth/github/callback`,
    }),
  });
  const tokenData = await tokenResponse.json();
  if (!tokenResponse.ok || !tokenData.access_token) {
    return redirect(`${env.APP_URL}?publishing=github_error`);
  }

  const profile = await githubRequest(tokenData.access_token, "/user");
  await storeConnection(env, saved.firebase_uid, profile.login, tokenData, tokenData.scope);
  return redirect(`${env.APP_URL}?publishing=github_connected`);
}

async function startGithubConnect(request, env, origin) {
  const user = await firebaseUser(request, env);
  const state = crypto.randomUUID() + crypto.randomUUID();
  const verifierBytes = crypto.getRandomValues(new Uint8Array(32));
  const verifier = bytesToBase64(verifierBytes).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
  const challengeDigest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
  const challenge = bytesToBase64(new Uint8Array(challengeDigest)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
  await env.DB.prepare(
    "INSERT INTO github_oauth_states (state_hash, firebase_uid, code_verifier, expires_at) VALUES (?, ?, ?, ?)"
  ).bind(await digestHex(state), user.uid, verifier, Math.floor(Date.now() / 1000) + 600).run();

  const authorize = new URL("https://github.com/login/oauth/authorize");
  authorize.searchParams.set("client_id", env.GITHUB_CLIENT_ID);
  authorize.searchParams.set("redirect_uri", `${new URL(request.url).origin}/oauth/github/callback`);
  authorize.searchParams.set("state", state);
  authorize.searchParams.set("code_challenge", challenge);
  authorize.searchParams.set("code_challenge_method", "S256");
  return json({ success: true, authorization_url: authorize.toString() }, 200, origin);
}

async function publishGithubPages(request, env, origin) {
  const user = await firebaseUser(request, env);
  const connection = await getFreshConnection(env, user.uid);
  if (!connection) throw new Error("Connect your GitHub account before publishing.");

  const payload = await request.json();
  const html = typeof payload.html === "string" ? payload.html : "";
  if (!html.trim()) throw new Error("The approved website HTML is empty.");
  if (new TextEncoder().encode(html).length > 900000) throw new Error("The website is too large for this first publishing release.");

  const repoName = slugify(payload.site_name);
  let repo;
  let alreadyManaged = false;
  try {
    repo = await githubRequest(connection.token, "/user/repos", "POST", {
      name: repoName,
      description: String(payload.description || "Website published with Personal Assistant").slice(0, 300),
      private: false,
      auto_init: true,
    });
  } catch (createError) {
    try {
      repo = await githubRequest(connection.token, `/repos/${connection.login}/${repoName}`);
    } catch (_) {
      throw createError;
    }
    if (repo.owner?.login?.toLowerCase() !== connection.login.toLowerCase()) throw createError;
    if (repo.private) throw new Error("The selected repository is private. This first release publishes public GitHub Pages sites; choose a new public repository name.");
    const knownSite = await env.DB.prepare(
      "SELECT repository_id FROM github_published_sites WHERE firebase_uid = ? AND repository_name = ?"
    ).bind(user.uid, repo.name).first();
    if (!knownSite || Number(knownSite.repository_id) !== Number(repo.id)) {
      throw new Error("That GitHub repository already exists and is not managed by Personal Assistant. Choose a different name so we do not overwrite existing files.");
    }
    alreadyManaged = true;
  }

  const owner = repo.owner.login;
  const fullName = `${owner}/${repo.name}`;
  if (!alreadyManaged) {
    await env.DB.prepare(`
      INSERT INTO github_published_sites (firebase_uid, repository_id, repository_name, repository_url, live_url, updated_at)
      VALUES (?, ?, ?, ?, ?, ?)
      ON CONFLICT(firebase_uid, repository_name) DO UPDATE SET
        repository_id=excluded.repository_id,
        repository_url=excluded.repository_url,
        updated_at=excluded.updated_at
    `).bind(user.uid, repo.id, repo.name, repo.html_url, null, Math.floor(Date.now() / 1000)).run();
  }
  let existingFile = null;
  try {
    existingFile = await githubRequest(connection.token, `/repos/${owner}/${repo.name}/contents/index.html`);
  } catch (_) { /* first publication */ }
  await githubRequest(connection.token, `/repos/${owner}/${repo.name}/contents/index.html`, "PUT", {
    message: "Publish website with Personal Assistant",
    content: utf8Base64(html),
    ...(existingFile?.sha ? { sha: existingFile.sha } : {}),
  });

  let pages;
  try {
    pages = await githubRequest(connection.token, `/repos/${owner}/${repo.name}/pages`);
  } catch (_) {
    try {
      pages = await githubRequest(connection.token, `/repos/${owner}/${repo.name}/pages`, "POST", {
        source: { branch: repo.default_branch || "main", path: "/" },
      });
    } catch (pagesError) {
      try {
        pages = await githubRequest(connection.token, `/repos/${owner}/${repo.name}/pages`);
      } catch (_) {
        throw new Error(`The website files were saved to GitHub, but GitHub Pages could not be enabled automatically: ${pagesError.message}`);
      }
    }
  }

  const liveUrl = pages.html_url || `https://${owner}.github.io/${repo.name}/`;
  await env.DB.prepare(
    "UPDATE github_published_sites SET live_url = ?, updated_at = ? WHERE firebase_uid = ? AND repository_name = ?"
  ).bind(liveUrl, Math.floor(Date.now() / 1000), user.uid, repo.name).run();
  return json({
    success: true,
    provider: "GitHub Pages",
    repository: fullName,
    repository_url: repo.html_url,
    live_url: liveUrl,
    status: pages.status || "deployment_started",
    message: "Your website files have been published to GitHub Pages. The live website may take a few minutes to become available.",
  }, 200, origin);
}

export default {
  async fetch(request, env) {
    const origin = allowedOrigin(request, env);
    if (request.method === "OPTIONS") {
      return new Response(null, {
        status: 204,
        headers: {
          "Access-Control-Allow-Origin": origin,
          "Access-Control-Allow-Headers": "Authorization, Content-Type",
          "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
          "Vary": "Origin",
        },
      });
    }

    const url = new URL(request.url);
    try {
      if (url.pathname === "/oauth/github/callback" && request.method === "GET") {
        return await githubCallback(request, env);
      }
      if (url.pathname === "/api/github/connect" && request.method === "POST") {
        return await startGithubConnect(request, env, origin);
      }
      if (url.pathname === "/api/github/status" && request.method === "GET") {
        const user = await firebaseUser(request, env);
        const row = await env.DB.prepare(
          "SELECT github_login, updated_at FROM github_connections WHERE firebase_uid = ?"
        ).bind(user.uid).first();
        return json({
          success: true,
          connected: Boolean(row),
          github_login: row?.github_login || null,
          install_url: env.GITHUB_APP_SLUG ? `https://github.com/apps/${env.GITHUB_APP_SLUG}/installations/new` : null,
        }, 200, origin);
      }
      if (url.pathname === "/api/github/publish" && request.method === "POST") {
        return await publishGithubPages(request, env, origin);
      }
      return json({ success: false, error: "Publishing endpoint not found." }, 404, origin);
    } catch (error) {
      return json({ success: false, error: error.message || "Publishing request failed." }, 400, origin);
    }
  },
};

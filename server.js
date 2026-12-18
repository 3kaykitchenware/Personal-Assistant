import http from "node:http";
import worker from "./publishing_worker.js";
import pg from "pg";

const { Pool } = pg;

const required = ["APP_URL", "GITHUB_CLIENT_ID", "GITHUB_CLIENT_SECRET", "FIREBASE_API_KEY", "TOKEN_ENCRYPTION_KEY", "DATABASE_URL"];
const missing = required.filter((name) => !process.env[name]);
if (missing.length) {
  console.error(`Missing required environment variables: ${missing.join(", ")}`);
  process.exit(1);
}

const appUrl = process.env.APP_URL.replace(/\/+$/, "");
const pool = new Pool({
  connectionString: process.env.DATABASE_URL,
  max: 5,
  idleTimeoutMillis: 30000,
  connectionTimeoutMillis: 10000,
  ...(process.env.PGSSLMODE === "require"
    ? { ssl: { rejectUnauthorized: false } }
    : {}),
});

// Small compatibility layer: it lets the existing Cloudflare-style publishing
// code keep using env.DB.prepare(...).bind(...).first()/run(), while PostgreSQL
// executes the queries on Railway.
const database = {
  prepare(sql) {
    return {
      bind(...values) {
        let index = 0;
        const postgresSql = sql.replace(/\?/g, () => `$${++index}`);
        return {
          async first() {
            const result = await pool.query(postgresSql, values);
            return result.rows[0] ?? null;
          },
          async run() {
            const result = await pool.query(postgresSql, values);
            return {
              success: true,
              meta: { changes: result.rowCount ?? 0 },
              rowCount: result.rowCount ?? 0
            };
          }
        };
      }
    };
  }
};

const env = {
  APP_URL: appUrl,
  GITHUB_CLIENT_ID: process.env.GITHUB_CLIENT_ID,
  GITHUB_CLIENT_SECRET: process.env.GITHUB_CLIENT_SECRET,
  GITHUB_APP_SLUG: process.env.GITHUB_APP_SLUG || "",
  FIREBASE_API_KEY: process.env.FIREBASE_API_KEY,
  TOKEN_ENCRYPTION_KEY: process.env.TOKEN_ENCRYPTION_KEY,
  DB: database
};

async function readBody(req, limit = 2 * 1024 * 1024) {
  const chunks = [];
  let size = 0;
  for await (const chunk of req) {
    size += chunk.length;
    if (size > limit) throw new Error("Request body is too large.");
    chunks.push(chunk);
  }
  return Buffer.concat(chunks);
}

const server = http.createServer(async (req, res) => {
  try {
    if (req.url === "/health" && req.method === "GET") {
      await pool.query("SELECT 1");
      res.writeHead(200, { "Content-Type": "application/json", "Cache-Control": "no-store" });
      res.end(JSON.stringify({ success: true, service: "Personal Assistant Publishing" }));
      return;
    }

    const protocol = String(req.headers["x-forwarded-proto"] || "http").split(",")[0].trim();
    const host = req.headers.host;
    if (!host) {
      res.writeHead(400);
      res.end("Missing Host header.");
      return;
    }

    const headers = new Headers();
    for (const [name, value] of Object.entries(req.headers)) {
      if (Array.isArray(value)) {
        for (const item of value) headers.append(name, item);
      } else if (value !== undefined) {
        headers.set(name, String(value));
      }
    }

    const bodyBuffer = ["GET", "HEAD"].includes(req.method) ? null : await readBody(req);
    const request = new Request(`${protocol}://${host}${req.url}`, {
      method: req.method,
      headers,
      ...(bodyBuffer && bodyBuffer.length
        ? { body: bodyBuffer, duplex: "half" }
        : {})
    });

    const response = await worker.fetch(request, env);
    res.writeHead(response.status, Object.fromEntries(response.headers.entries()));
    if (!response.body) {
      res.end();
      return;
    }
    const responseBuffer = Buffer.from(await response.arrayBuffer());
    res.end(responseBuffer);
  } catch (error) {
    console.error("Publishing server error:", error);
    if (!res.headersSent) {
      res.writeHead(500, {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": "no-store"
      });
    }
    res.end(JSON.stringify({ success: false, error: "The publishing service encountered a server error." }));
  }
});

const port = Number(process.env.PORT || 3000);
server.listen(port, "0.0.0.0", () => {
  console.log(`Personal Assistant Publishing listening on port ${port}`);
});

async function shutdown() {
  server.close();
  await pool.end();
  process.exit(0);
}
process.on("SIGTERM", shutdown);
process.on("SIGINT", shutdown);

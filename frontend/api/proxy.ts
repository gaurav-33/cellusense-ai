/**
 * Server-side Vercel API proxy.
 * Receives /api/<path> via vercel.json rewrite and forwards it to process.env.BACKEND_URL
 * without ever exposing the backend URL to the browser.
 */
export const config = {
  api: {
    bodyParser: false,
  },
};

export default async function handler(req: any, res: any) {
  const backendUrl = process.env.BACKEND_URL?.replace(/\/+$/, "");
  if (!backendUrl) {
    res.status(500).json({ error: { code: "proxy_not_configured", message: "Backend proxy is not configured." } });
    return;
  }

  const parsed = new URL(req.url || "/api/proxy", "http://localhost");
  const subPath = (parsed.searchParams.get("__path") || "").replace(/^\/+/, "");
  parsed.searchParams.delete("__path");
  const qs = parsed.searchParams.toString();
  const targetUrl = `${backendUrl}/api/${subPath}${qs ? `?${qs}` : ""}`;

  const headers: Record<string, string> = {};
  for (const [key, value] of Object.entries(req.headers || {})) {
    const lower = key.toLowerCase();
    if (["host", "connection", "content-length", "x-forwarded-host", "x-forwarded-for", "x-forwarded-proto"].includes(lower)) {
      continue;
    }
    if (typeof value === "string") headers[key] = value;
  }

  const chunks: Buffer[] = [];
  if (req.method !== "GET" && req.method !== "HEAD") {
    for await (const chunk of req) {
      chunks.push(typeof chunk === "string" ? Buffer.from(chunk) : chunk);
    }
  }
  const body = chunks.length > 0 ? Buffer.concat(chunks) : undefined;

  try {
    const upstream = await fetch(targetUrl, {
      method: req.method,
      headers,
      body,
    });

    res.status(upstream.status);
    const contentType = upstream.headers.get("content-type");
    if (contentType) res.setHeader("Content-Type", contentType);
    const disposition = upstream.headers.get("content-disposition");
    if (disposition) res.setHeader("Content-Disposition", disposition);

    const buf = Buffer.from(await upstream.arrayBuffer());
    res.send(buf);
  } catch {
    res.status(502).json({ error: { code: "upstream_unreachable", message: "Backend service is temporarily unavailable." } });
  }
}

import { cookies } from "next/headers";
import type { NextRequest } from "next/server";
import { csrfOk, forwardWithSession, proxyAllowed, relay } from "@/lib/server/bff";

// Proxy from the browser to the FastAPI backend: /api/mg/<path> -> /api/v1/<path>.
async function handle(req: NextRequest, ctx: RouteContext<"/api/mg/[...path]">) {
  const { path } = await ctx.params;
  if (!proxyAllowed(path)) {
    return Response.json({ detail: "Not found" }, { status: 404 });
  }
  if (!csrfOk(req)) {
    return Response.json({ detail: "Missing or invalid CSRF header" }, { status: 403 });
  }
  const hasBody = !["GET", "HEAD", "DELETE"].includes(req.method);
  const jar = await cookies();
  try {
    const res = await forwardWithSession(jar, {
      method: req.method,
      path: `/${path.map(encodeURIComponent).join("/")}`,
      search: req.nextUrl.search,
      body: hasBody ? await req.text() : undefined,
      acceptLanguage: req.headers.get("accept-language"),
    });
    return relay(res);
  } catch {
    return Response.json({ detail: "The MediGuide API is unreachable" }, { status: 502 });
  }
}

export { handle as GET, handle as POST, handle as PATCH, handle as PUT, handle as DELETE };

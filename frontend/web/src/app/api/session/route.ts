import { cookies } from "next/headers";
import {
  apiBase,
  clearTokens,
  csrfOk,
  forwardWithSession,
  storeTokens,
  type Tokens,
} from "@/lib/server/bff";

// Sign in, register, read and end the browser session. Tokens go into httpOnly cookies.

export async function GET() {
  const jar = await cookies();
  if (!jar.get("mg_rt") && !jar.get("mg_at")) return Response.json({ user: null });
  try {
    const res = await forwardWithSession(jar, { method: "GET", path: "/me" });
    if (!res.ok) return Response.json({ user: null });
    return Response.json({ user: await res.json() });
  } catch {
    return Response.json({ user: null, detail: "The MediGuide API is unreachable" }, { status: 502 });
  }
}

interface SignInBody {
  action?: "login" | "register";
  email?: string;
  password?: string;
  full_name?: string;
  locale?: string;
}

export async function POST(req: Request) {
  if (!csrfOk(req)) return Response.json({ detail: "Missing CSRF header" }, { status: 403 });
  const body = (await req.json().catch(() => ({}))) as SignInBody;
  const register = body.action === "register";
  const payload = register
    ? {
        email: body.email,
        password: body.password,
        full_name: body.full_name || null,
        locale: body.locale === "km" ? "km" : "en",
      }
    : { email: body.email, password: body.password };
  let res: Response;
  try {
    res = await fetch(`${apiBase()}/auth/${register ? "register" : "login"}`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
  } catch {
    return Response.json({ detail: "The MediGuide API is unreachable" }, { status: 502 });
  }
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: "Sign-in failed" }));
    return Response.json(detail, { status: res.status });
  }
  const tokens = (await res.json()) as Tokens;
  const jar = await cookies();
  storeTokens(jar, tokens);
  const me = await fetch(`${apiBase()}/me`, {
    headers: { authorization: `Bearer ${tokens.access_token}` },
    cache: "no-store",
  });
  return Response.json({ user: me.ok ? await me.json() : null });
}

export async function DELETE(req: Request) {
  if (!csrfOk(req)) return Response.json({ detail: "Missing CSRF header" }, { status: 403 });
  clearTokens(await cookies());
  return new Response(null, { status: 204 });
}

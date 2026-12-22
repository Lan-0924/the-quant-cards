import { NextResponse } from "next/server";

import { auth } from "@/auth";
import { gateAllows, isPrivatePath } from "@/lib/routes";

/**
 * Next.js 16 `proxy` (formerly middleware): redirects anonymous visitors away from private
 * pages and, when STUDIO_MAINTENANCE_GATE="user:password" is set, puts the whole site behind
 * basic auth (soft launch). API authorization is enforced by the backend, not here.
 */
export const proxy = auth((request) => {
  const gate = process.env.STUDIO_MAINTENANCE_GATE;
  if (gate && !gateAllows(request.headers.get("authorization"), gate)) {
    return new NextResponse("Authentication required", {
      status: 401,
      headers: { "WWW-Authenticate": 'Basic realm="QuantCard Alpha Research Studio"' },
    });
  }
  const { pathname, search } = request.nextUrl;
  if (isPrivatePath(pathname) && !request.auth?.user?.studioSub) {
    const url = request.nextUrl.clone();
    url.pathname = "/signin";
    url.search = `?callbackUrl=${encodeURIComponent(pathname + search)}`;
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
});

export const config = {
  matcher: ["/((?!api/auth|_next/static|_next/image|favicon.ico|.*\\.(?:png|svg|ico|txt)$).*)"],
};

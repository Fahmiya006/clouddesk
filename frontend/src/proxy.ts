import { NextResponse, type NextRequest } from "next/server";

const USE_API = process.env.NEXT_PUBLIC_USE_API === "true";
const PUBLIC = ["/login", "/register", "/refresh"];
// Public only as an exact match: "/" must not make every page public.
const PUBLIC_EXACT = ["/"];

// Runs before every page. It:
// 1. tells server components which URL is being rendered (x-pathname header);
// 2. in API mode, sends visitors without a login cookie to sign in.
export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const isPublic =
    PUBLIC_EXACT.includes(pathname) || PUBLIC.some((p) => pathname === p || pathname.startsWith(p + "/"));

  if (USE_API && !isPublic && !request.cookies.has("access_token")) {
    const url = request.nextUrl.clone();
    url.pathname = "/refresh"; // tries the refresh cookie first, then goes to /login
    url.search = `?next=${encodeURIComponent(pathname + search)}`;
    return NextResponse.redirect(url);
  }

  const headers = new Headers(request.headers);
  headers.set("x-pathname", pathname + search);
  return NextResponse.next({ request: { headers } });
}

export const config = {
  // Skip API calls, Next.js files and static files.
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|ico|woff2?)$).*)"],
};

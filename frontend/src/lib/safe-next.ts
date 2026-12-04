// Only allow redirects to our own pages ("/dashboard"), never to other sites ("//evil.com").
export function safeNext(value: string | null | undefined, fallback = "/dashboard") {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) return fallback;
  return value;
}

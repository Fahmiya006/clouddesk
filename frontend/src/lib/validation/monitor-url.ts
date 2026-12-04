// Quick checks on an application URL before it is sent to the backend.
// This mirrors backend/app/modules/monitors/url_safety.py so users get instant feedback.
// The BACKEND is the real protection against SSRF: it re-checks the URL and the resolved
// IP address before every request. Never rely on this file alone.

const ALLOWED_PORTS = new Set(["", "80", "443", "8080", "8443"]);
const BLOCKED_SUFFIXES = [".localhost", ".local", ".internal", ".lan", ".home.arpa"];

function isPrivateIPv4(host: string) {
  const m = host.match(/^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/);
  if (!m) return false;
  const [a, b] = [Number(m[1]), Number(m[2])];
  return (
    a === 0 || a === 10 || a === 127 || a >= 224 ||
    (a === 100 && b >= 64 && b <= 127) || // carrier-grade NAT
    (a === 169 && b === 254) || // link-local, cloud metadata
    (a === 172 && b >= 16 && b <= 31) ||
    (a === 192 && b === 168) ||
    (a === 192 && b === 0) ||
    (a === 198 && (b === 18 || b === 19))
  );
}

/** Returns an error message, or null if the URL looks safe to submit. */
export function checkMonitorUrl(raw: string): string | null {
  const value = raw.trim();
  if (!value) return "Enter a URL.";
  if (value.length > 2048) return "URL is too long (max 2048 characters).";

  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return "That doesn't look like a valid URL. Include https://";
  }

  if (url.protocol !== "http:" && url.protocol !== "https:") return "URL must start with http:// or https://.";
  if (url.username || url.password) return "URLs with a username or password are not allowed.";
  if (!ALLOWED_PORTS.has(url.port)) return "Only ports 80, 443, 8080 and 8443 are allowed.";

  const host = url.hostname.replace(/\.$/, "").toLowerCase();
  if (!host) return "URL must include a host name.";
  if (host === "localhost" || BLOCKED_SUFFIXES.some((s) => host.endsWith(s))) return "Internal host names are not allowed.";
  if (host.startsWith("[")) return "IPv6 addresses aren't supported yet. Use a host name.";
  if (isPrivateIPv4(host)) return "Private, loopback and reserved IP addresses are not allowed.";
  if (!/^\d+\.\d+\.\d+\.\d+$/.test(host) && !host.includes(".")) return "Use a full public host name, e.g. example.com.";

  return null;
}

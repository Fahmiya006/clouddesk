// Removes secrets and personal data from log records before they are shown.
// The backend must ALSO redact at ingestion (logs should never store secrets);
// this is a second safety net in the UI.

const SECRET_KEYS = /pass(word)?|secret|token|api[_-]?key|authori[sz]ation|cookie|session|credit|card|cvv|ssn|private[_-]?key/i;

const PATTERNS: [RegExp, string][] = [
  [/\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}/g, "$1 [REDACTED]"],
  [/\bcd_(agent|live|test)_[A-Za-z0-9]{6,}\b/g, "cd_$1_[REDACTED]"], // CloudDesk keys
  [/\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b/g, "[REDACTED_JWT]"],
  [/\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g, "[REDACTED_EMAIL]"],
  [/\b(?:\d[ -]?){13,16}\b/g, "[REDACTED_CARD]"],
  [/([?&](?:token|key|password|secret|code)=)[^&\s]+/gi, "$1[REDACTED]"],
];

export function redactText(text: string) {
  return PATTERNS.reduce((t, [re, sub]) => t.replace(re, sub), text);
}

export function redactAttributes<T extends Record<string, string | number | boolean | null>>(attrs: T): T {
  const out: Record<string, string | number | boolean | null> = {};
  for (const [k, v] of Object.entries(attrs)) {
    if (SECRET_KEYS.test(k)) out[k] = "[REDACTED]";
    else out[k] = typeof v === "string" ? redactText(v) : v;
  }
  return out as T;
}

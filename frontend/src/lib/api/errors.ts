// The backend's error shape: {"error": {code, message, details: [{field, issue}], request_id}}
export type ApiErrorBody = {
  error?: { code?: string; message?: string; details?: { field?: string; issue?: string }[]; request_id?: string };
  detail?: unknown;
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public code?: string,
    public fields: Record<string, string> = {},
  ) {
    super(message);
  }
}

export async function toApiError(res: Response): Promise<ApiError> {
  let body: ApiErrorBody = {};
  try {
    body = await res.json();
  } catch {
    /* not JSON */
  }
  const fields: Record<string, string> = {};
  for (const d of body.error?.details ?? []) {
    if (d.field && d.issue) fields[d.field.split(".").pop()!] = d.issue;
  }
  const fallback =
    res.status === 403 ? "You don't have permission to do that." :
    res.status === 404 ? "Not found." :
    res.status === 429 ? "Too many attempts. Please wait a minute and try again." :
    res.status >= 500 ? "The server had a problem. Please try again." :
    "Something went wrong.";
  return new ApiError(res.status, body.error?.message ?? fallback, body.error?.code, fields);
}

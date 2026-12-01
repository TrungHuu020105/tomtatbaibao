const baseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  readonly status: number;

  constructor(action: string, status: number) {
    super(`Không thể ${action} (HTTP ${status}). Vui lòng thử lại.`);
    this.status = status;
  }
}

export async function apiPost<T>(
  path: string,
  body: unknown,
  signal: AbortSignal | undefined,
  action = "tạo tóm tắt",
): Promise<T> {
  const response = await fetch(`${baseUrl}/api${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok) throw new ApiError(action, response.status);
  return response.json();
}
export async function apiGet<T>(path: string, signal: AbortSignal, action = "tải tin"): Promise<T> {
  const response = await fetch(`${baseUrl}/api${path}`, { signal });
  if (!response.ok) throw new ApiError(action, response.status);
  return response.json();
}

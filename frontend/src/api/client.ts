const baseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");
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
  if (!response.ok) throw new Error(`Không thể ${action} (HTTP ${response.status}). Vui lòng thử lại.`);
  return response.json();
}
export async function apiGet<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(`${baseUrl}/api${path}`, { signal });
  if (!response.ok) throw new Error(`Không thể tải tin (HTTP ${response.status}). Vui lòng thử lại.`);
  return response.json();
}

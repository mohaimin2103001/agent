export const API = {
  auth: process.env.NEXT_PUBLIC_AUTH_URL ?? "http://localhost:8081",
  agent: process.env.NEXT_PUBLIC_AGENT_URL ?? "http://localhost:8082",
  chat: process.env.NEXT_PUBLIC_CHAT_URL ?? "http://localhost:8083",
};

export type ApiResponse<T> = {
  data: T;
};

export type ApiError = {
  error: string;
};

export async function requestJson<T>(url: string, options?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 15000);

  try {
    const res = await fetch(url, {
      ...options,
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        ...(options?.headers ?? {}),
      },
    });

    const raw = await res.text();
    const payload = raw ? (JSON.parse(raw) as ApiResponse<T> | ApiError) : ({} as ApiResponse<T>);

    if (!res.ok || (payload && typeof payload === "object" && "error" in payload)) {
      throw new Error(
        payload && typeof payload === "object" && "error" in payload
          ? payload.error
          : `Request failed (${res.status})`,
      );
    }

    return payload.data;
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new Error("Request timed out. Please try again.");
    }
    throw error;
  } finally {
    clearTimeout(timeoutId);
  }
}

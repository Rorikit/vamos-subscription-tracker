import { getAuthToken } from "./authToken";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getAuthToken();
  const response = await fetch(`${API_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
    ...options,
  });

  if (!response.ok) {
    if (response.status === 401 && path !== "/auth/login") {
      throw new Error("Сессия истекла. Войдите заново и повторите действие. Данные не сохранены.");
    }
    const error = await response.json().catch(() => ({ detail: "Ошибка API" }));
    const detail = error.detail;
    throw new Error(typeof detail === "string" ? detail : Array.isArray(detail) ? detail.map((item: { msg?: string }) => item.msg ?? "Некорректное поле").join("; ") : "Не удалось выполнить запрос. Попробуйте ещё раз.");
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

export const toCurrency = (value: string | number) =>
  new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB", minimumFractionDigits: 0, maximumFractionDigits: 2 }).format(Number(value));

export const toDate = (value?: string | null) => (value ? new Intl.DateTimeFormat("ru-RU").format(new Date(value)) : "—");

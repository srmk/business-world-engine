const ACCESS_TOKEN_KEY = "bwe.access_token";
let inMemoryAccessToken: string | null = null;

function getStorage(type: "localStorage" | "sessionStorage"): Storage | null {
  if (typeof window === "undefined") {
    return null;
  }
  try {
    return window[type] ?? null;
  } catch {
    return null;
  }
}

export function getAccessToken(): string | null {
  return (
    getStorage("localStorage")?.getItem(ACCESS_TOKEN_KEY) ??
    getStorage("sessionStorage")?.getItem(ACCESS_TOKEN_KEY) ??
    inMemoryAccessToken
  );
}

export function storeAccessToken(token: string, rememberMe: boolean): void {
  const localStorage = getStorage("localStorage");
  const sessionStorage = getStorage("sessionStorage");
  localStorage?.removeItem(ACCESS_TOKEN_KEY);
  sessionStorage?.removeItem(ACCESS_TOKEN_KEY);
  const targetStorage = rememberMe ? localStorage : sessionStorage;
  if (targetStorage) {
    targetStorage.setItem(ACCESS_TOKEN_KEY, token);
    inMemoryAccessToken = null;
  } else {
    inMemoryAccessToken = token;
  }
}

export function clearAccessToken(): void {
  getStorage("localStorage")?.removeItem(ACCESS_TOKEN_KEY);
  getStorage("sessionStorage")?.removeItem(ACCESS_TOKEN_KEY);
  inMemoryAccessToken = null;
}

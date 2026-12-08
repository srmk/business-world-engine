import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import { ApiError } from "@/services/apiClient";
import { authService, type AuthSession, type AuthUser } from "@/services/authService";
import { clearAccessToken, getAccessToken, storeAccessToken } from "@/services/authStorage";

type AuthStatus = "loading" | "authenticated" | "anonymous" | "error";

interface AuthContextValue {
  user: AuthUser | null;
  status: AuthStatus;
  error: string | null;
  login: (email: string, password: string, rememberMe: boolean) => Promise<AuthSession>;
  register: (input: {
    full_name: string;
    email: string;
    company_name: string;
    password: string;
    accepted_terms: boolean;
  }) => Promise<AuthSession>;
  enterDemo: () => Promise<AuthSession>;
  refreshUser: () => Promise<AuthUser>;
  logout: () => Promise<void>;
  retrySession: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [error, setError] = useState<string | null>(null);
  const [restoreVersion, setRestoreVersion] = useState(0);

  useEffect(() => {
    let active = true;
    const restore = async () => {
      setError(null);
      const token = getAccessToken();
      if (!token) {
        setUser(null);
        setStatus("anonymous");
        return;
      }

      setStatus("loading");
      try {
        const currentUser = await authService.getCurrentUser();
        if (active) {
          setUser(currentUser);
          setStatus("authenticated");
        }
      } catch (reason) {
        if (!active) {
          return;
        }
        if (reason instanceof ApiError && (reason.status === 401 || reason.status === 403)) {
          clearAccessToken();
          setUser(null);
          setStatus("anonymous");
          return;
        }
        setError(reason instanceof Error ? reason.message : "Unable to validate your session.");
        setStatus("error");
      }
    };

    void restore();
    return () => {
      active = false;
    };
  }, [restoreVersion]);

  const acceptSession = useCallback((session: AuthSession, rememberMe: boolean) => {
    storeAccessToken(session.access_token, rememberMe);
    setUser(session.user);
    setError(null);
    setStatus("authenticated");
  }, []);

  const login = useCallback(
    async (email: string, password: string, rememberMe: boolean) => {
      const session = await authService.login(email, password, rememberMe);
      acceptSession(session, rememberMe);
      return session;
    },
    [acceptSession]
  );

  const register = useCallback(
    async (input: {
      full_name: string;
      email: string;
      company_name: string;
      password: string;
      accepted_terms: boolean;
    }) => {
      const session = await authService.register(input);
      acceptSession(session, false);
      return session;
    },
    [acceptSession]
  );

  const enterDemo = useCallback(async () => {
    const session = await authService.enterDemo();
    acceptSession(session, true);
    return session;
  }, [acceptSession]);

  const refreshUser = useCallback(async () => {
    const currentUser = await authService.getCurrentUser();
    setUser(currentUser);
    setStatus("authenticated");
    setError(null);
    return currentUser;
  }, []);

  const logout = useCallback(async () => {
    try {
      if (getAccessToken()) {
        await authService.logout();
      }
    } finally {
      clearAccessToken();
      setUser(null);
      setError(null);
      setStatus("anonymous");
    }
  }, []);

  const retrySession = useCallback(() => setRestoreVersion((version) => version + 1), []);

  const value = useMemo(
    () => ({ user, status, error, login, register, enterDemo, refreshUser, logout, retrySession }),
    [user, status, error, login, register, enterDemo, refreshUser, logout, retrySession]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within AuthProvider.");
  }
  return context;
}

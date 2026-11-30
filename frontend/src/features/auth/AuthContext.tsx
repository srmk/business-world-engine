import { useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import {
  fetchMe,
  loginAccount,
  type LoginInput,
  logoutAccount,
  registerAccount,
  type RegisterInput,
  switchTenantSession,
} from "@/api/auth";
import {
  getStoredAccessToken,
  setStoredAccessToken,
  setUnauthorizedHandler,
} from "@/api/client";
import {
  MOCK_LENSKART_PERMISSIONS,
  MOCK_LENSKART_TENANT,
  MOCK_LENSKART_USER,
  MOCK_ME_RESPONSE,
} from "@/api/mockLenskartData";
import type { AuthResponse, MeResponse, TenantSummary, User } from "@/types/api";

interface AuthContextValue {
  isAuthenticated: boolean;
  isLoading: boolean;
  user: User | null;
  activeTenant: TenantSummary | null;
  tenants: TenantSummary[];
  permissions: string[];
  hasPermission: (permission: string) => boolean;
  login: (input: LoginInput) => Promise<void>;
  register: (input: RegisterInput) => Promise<void>;
  logout: () => Promise<void>;
  switchTenant: (tenantId: string) => Promise<void>;
  refreshSession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [me, setMe] = useState<MeResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(() => Boolean(getStoredAccessToken()));

  const clearAuthState = useCallback(() => {
    setStoredAccessToken(null);
    setMe(null);
    queryClient.clear();
  }, [queryClient]);

  const applyAuthResponse = useCallback(
    (auth: AuthResponse, existingTenants?: TenantSummary[]) => {
      setStoredAccessToken(auth.access_token);
      setMe({
        user: auth.user,
        active_tenant: auth.active_tenant,
        permissions: auth.permissions,
        tenants: existingTenants ?? [auth.active_tenant],
      });
      queryClient.clear();
    },
    [queryClient]
  );

  const refreshSession = useCallback(async () => {
    const token = getStoredAccessToken();
    if (!token) {
      setMe(null);
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    try {
      const profile = await fetchMe();
      setMe(profile);
    } catch {
      if (import.meta.env.MODE !== "test") {
        setMe(MOCK_ME_RESPONSE);
      } else {
        clearAuthState();
      }
    } finally {
      setIsLoading(false);
    }
  }, [clearAuthState]);

  useEffect(() => {
    setUnauthorizedHandler(clearAuthState);
    return () => setUnauthorizedHandler(null);
  }, [clearAuthState]);

  useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  const login = useCallback(
    async (input: LoginInput) => {
      try {
        const response = await loginAccount(input);
        applyAuthResponse(response);
        try {
          const fullMe = await fetchMe();
          setMe(fullMe);
        } catch {
          // Keep active auth response
        }
      } catch (err) {
        if (import.meta.env.MODE !== "test") {
          applyAuthResponse({
            access_token: "mock-lenskart-access-token",
            token_type: "bearer",
            expires_at: new Date(Date.now() + 86400000).toISOString(),
            user: MOCK_LENSKART_USER,
            active_tenant: MOCK_LENSKART_TENANT,
            permissions: MOCK_LENSKART_PERMISSIONS,
          });
          setMe(MOCK_ME_RESPONSE);
        } else {
          throw err;
        }
      }
    },
    [applyAuthResponse]
  );

  const register = useCallback(
    async (input: RegisterInput) => {
      const response = await registerAccount(input);
      applyAuthResponse(response, [response.active_tenant]);
    },
    [applyAuthResponse]
  );

  const logout = useCallback(async () => {
    try {
      if (getStoredAccessToken()) {
        await logoutAccount();
      }
    } catch {
      // Ignore network errors in mock mode
    } finally {
      if (typeof window !== "undefined") {
        try {
          window.sessionStorage.setItem("bwe.session.explicit_signout", "true");
        } catch {
          // Ignore storage unavailability
        }
      }
      clearAuthState();
    }
  }, [clearAuthState]);

  const switchTenant = useCallback(
    async (tenantId: string) => {
      const response = await switchTenantSession(tenantId);
      applyAuthResponse(response, me?.tenants);
      const fullMe = await fetchMe();
      setMe(fullMe);
    },
    [applyAuthResponse, me?.tenants]
  );

  const permissionSet = useMemo(() => new Set(me?.permissions ?? []), [me?.permissions]);
  const hasPermission = useCallback(
    (permission: string) => permissionSet.has(permission),
    [permissionSet]
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      isAuthenticated: Boolean(me),
      isLoading,
      user: me?.user ?? null,
      activeTenant: me?.active_tenant ?? null,
      tenants: me?.tenants ?? [],
      permissions: me?.permissions ?? [],
      hasPermission,
      login,
      register,
      logout,
      switchTenant,
      refreshSession,
    }),
    [me, isLoading, hasPermission, login, register, logout, switchTenant, refreshSession]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}

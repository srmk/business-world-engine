import { apiRequest } from "@/services/apiClient";

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  company_name: string;
  role: string;
  retailer_id: string | null;
  onboarding_completed: boolean;
  is_demo: boolean;
}

export interface AuthSession {
  access_token: string;
  token_type: "bearer";
  expires_at: string;
  redirect_to: string;
  user: AuthUser;
}

export interface ForgotPasswordResult {
  submitted: boolean;
  email: string;
  message: string;
}

export const authService = {
  login(email: string, password: string, remember_me: boolean): Promise<AuthSession> {
    return apiRequest<AuthSession>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password, remember_me }),
    });
  },

  register(input: {
    full_name: string;
    email: string;
    company_name: string;
    password: string;
    accepted_terms: boolean;
  }): Promise<AuthSession> {
    return apiRequest<AuthSession>("/auth/register", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },

  enterDemo(): Promise<AuthSession> {
    return apiRequest<AuthSession>("/auth/demo", { method: "POST" });
  },

  getCurrentUser(): Promise<AuthUser> {
    return apiRequest<AuthUser>("/auth/me");
  },

  logout(): Promise<{ revoked: boolean }> {
    return apiRequest<{ revoked: boolean }>("/auth/logout", { method: "POST" });
  },

  requestPasswordReset(email: string): Promise<ForgotPasswordResult> {
    return apiRequest<ForgotPasswordResult>("/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify({ email }),
    });
  },
};

import {
  ArrowRight,
  Check,
  Eye,
  EyeOff,
  LoaderCircle,
  LockKeyhole,
  ShieldCheck,
} from "lucide-react";
import { type FormEvent, type ReactNode, useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "@/app/AuthProvider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ApiError } from "@/services/apiClient";
import { authService } from "@/services/authService";

type AuthMode = "login" | "register" | "forgot";

function getMode(pathname: string): AuthMode {
  if (pathname === "/register") return "register";
  if (pathname === "/forgot-password") return "forgot";
  return "login";
}

function destinationFor(user: { onboarding_completed: boolean }): string {
  return user.onboarding_completed ? "/" : "/onboarding";
}

function getErrorMessage(reason: unknown): string {
  if (reason instanceof ApiError && reason.status === 422) {
    const validationMessages = reason.details
      .map((detail) => detail.message?.replace(/^Value error,\s*/, ""))
      .filter((message): message is string => Boolean(message));
    if (validationMessages.length > 0) {
      return validationMessages.join(" ");
    }
  }
  return reason instanceof Error ? reason.message : "The request could not be completed.";
}

function AuthBrand() {
  return (
    <Link to="/login" className="inline-flex items-center gap-3" aria-label="Business World Engine home">
      <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-900 text-emerald-300">
        <ShieldCheck className="h-6 w-6" aria-hidden="true" />
      </span>
      <span>
        <span className="block text-sm font-bold tracking-tight text-slate-950">
          Business World Engine
        </span>
        <span className="block text-xs text-slate-500">Retail readiness platform</span>
      </span>
    </Link>
  );
}

function Field({
  id,
  label,
  type = "text",
  autoComplete,
  required = true,
  minLength,
  value,
  onChange,
  placeholder,
  suffix,
}: {
  id: string;
  label: string;
  type?: string;
  autoComplete?: string;
  required?: boolean;
  minLength?: number;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  suffix?: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-slate-700">
        {label}
      </label>
      <div className="relative">
        <Input
          id={id}
          name={id}
          type={type}
          autoComplete={autoComplete}
          required={required}
          minLength={minLength}
          value={value}
          onChange={(event) => onChange(event.target.value)}
          placeholder={placeholder}
          className="h-11 rounded-lg border-slate-300 bg-white px-3 text-sm shadow-none placeholder:text-slate-400 focus-visible:ring-emerald-600"
        />
        {suffix}
      </div>
    </div>
  );
}

export function AuthPage() {
  const mode = getMode(useLocation().pathname);
  const navigate = useNavigate();
  const { user, status, login, register, enterDemo } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [rememberMe, setRememberMe] = useState(false);
  const [acceptedTerms, setAcceptedTerms] = useState(false);
  const [passwordVisible, setPasswordVisible] = useState(false);
  const [confirmVisible, setConfirmVisible] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resetMessage, setResetMessage] = useState<string | null>(null);

  if (status === "authenticated" && user) {
    return <Navigate to={destinationFor(user)} replace />;
  }

  const isRegister = mode === "register";
  const isForgot = mode === "forgot";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setResetMessage(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        const session = await login(email.trim(), password, rememberMe);
        navigate(session.redirect_to === "/onboarding" ? "/onboarding" : "/", { replace: true });
      } else if (mode === "register") {
        if (fullName.trim().length < 2) {
          setError("Full name must contain at least 2 non-whitespace characters.");
          return;
        }
        if (companyName.trim().length < 2) {
          setError("Company name must contain at least 2 non-whitespace characters.");
          return;
        }
        if (password !== confirmPassword) {
          setError("Passwords do not match.");
          return;
        }
        if (
          password.length < 10 ||
          !/[A-Z]/.test(password) ||
          !/[a-z]/.test(password) ||
          !/\d/.test(password) ||
          !/[^A-Za-z0-9]/.test(password)
        ) {
          setError(
            "Password must be at least 10 characters and include an uppercase letter, a lowercase letter, a number, and a symbol."
          );
          return;
        }
        if (!acceptedTerms) {
          setError("Please accept the Terms and Conditions to continue.");
          return;
        }
        const session = await register({
          full_name: fullName.trim(),
          email: email.trim(),
          company_name: companyName.trim(),
          password,
          accepted_terms: true,
        });
        navigate(session.redirect_to === "/onboarding" ? "/onboarding" : "/", { replace: true });
      } else {
        const result = await authService.requestPasswordReset(email.trim());
        setResetMessage(result.message);
      }
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDemoAccess() {
    setError(null);
    setSubmitting(true);
    try {
      const session = await enterDemo();
      navigate(session.redirect_to === "/onboarding" ? "/onboarding" : "/", { replace: true });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The demo environment is unavailable.");
    } finally {
      setSubmitting(false);
    }
  }

  const passwordSuffix = (
    <button
      type="button"
      className="absolute inset-y-0 right-0 inline-flex items-center px-3 text-slate-500 hover:text-slate-900"
      aria-label={passwordVisible ? "Hide password" : "Show password"}
      onClick={() => setPasswordVisible((visible) => !visible)}
    >
      {passwordVisible ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
    </button>
  );
  const confirmSuffix = (
    <button
      type="button"
      className="absolute inset-y-0 right-0 inline-flex items-center px-3 text-slate-500 hover:text-slate-900"
      aria-label={confirmVisible ? "Hide confirm password" : "Show confirm password"}
      onClick={() => setConfirmVisible((visible) => !visible)}
    >
      {confirmVisible ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
    </button>
  );

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-6 sm:px-8 sm:py-10">
      <div className="mx-auto flex w-full max-w-6xl flex-col gap-8">
        <header className="flex items-center justify-between">
          <AuthBrand />
          <span className="hidden items-center gap-2 text-xs font-medium text-slate-500 sm:flex">
            <LockKeyhole className="h-3.5 w-3.5" />
            Secure workspace access
          </span>
        </header>

        <section className="grid overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm lg:min-h-[620px] lg:grid-cols-[1.05fr_0.95fr]">
          <div className="flex flex-col justify-center px-6 py-10 sm:px-10 lg:px-14">
            <div className="mb-8">
              <p className="mb-3 text-xs font-semibold uppercase tracking-[0.16em] text-emerald-700">
                {isRegister ? "Create your workspace" : isForgot ? "Account recovery" : "Retail launch assurance"}
              </p>
              <h1 className="max-w-lg text-3xl font-semibold leading-tight tracking-tight text-slate-950 sm:text-4xl">
                {isRegister
                  ? "Start with confidence."
                  : isForgot
                    ? "Reset your password."
                    : "Know what could break before your business goes live."}
              </h1>
              <p className="mt-4 max-w-xl text-sm leading-6 text-slate-600">
                {isRegister
                  ? "Create an account to set up your retailer and test business rules before launch."
                  : isForgot
                    ? "Enter the business email associated with your account. We’ll show the reset request status here."
                    : "Simulate real-world retail scenarios across channels to uncover hidden business failures before they reach your customers."}
              </p>
            </div>

            {error ? (
              <div role="alert" className="mb-5 rounded-lg border border-red-200 bg-red-50 px-3.5 py-3 text-sm text-red-800">
                {error}
              </div>
            ) : null}
            {resetMessage ? (
              <div role="status" className="mb-5 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-3 text-sm text-emerald-900">
                {resetMessage}
              </div>
            ) : null}

            <form className="space-y-4" onSubmit={handleSubmit}>
              {isRegister ? (
                <>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field
                      id="full_name"
                      label="Full name"
                      autoComplete="name"
                      value={fullName}
                      onChange={setFullName}
                      placeholder="Alex Morgan"
                      minLength={2}
                    />
                    <Field
                      id="company_name"
                      label="Company name"
                      autoComplete="organization"
                      value={companyName}
                      onChange={setCompanyName}
                      placeholder="Your retail business"
                      minLength={2}
                    />
                  </div>
                  <Field
                    id="email"
                    label="Business email"
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={setEmail}
                    placeholder="you@company.com"
                  />
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field
                      id="password"
                      label="Password"
                      type={passwordVisible ? "text" : "password"}
                      autoComplete="new-password"
                      value={password}
                      onChange={setPassword}
                      placeholder="At least 10 characters"
                      minLength={10}
                      suffix={passwordSuffix}
                    />
                    <Field
                      id="confirm_password"
                      label="Confirm password"
                      type={confirmVisible ? "text" : "password"}
                      autoComplete="new-password"
                      value={confirmPassword}
                      onChange={setConfirmPassword}
                      placeholder="Enter password again"
                      minLength={10}
                      suffix={confirmSuffix}
                    />
                  </div>
                  <p className="-mt-2 text-xs leading-5 text-slate-500">
                    Use at least 10 characters with an uppercase letter, a lowercase letter, a number, and a symbol.
                  </p>
                  <label className="flex items-start gap-2.5 text-sm text-slate-600">
                    <input
                      type="checkbox"
                      checked={acceptedTerms}
                      onChange={(event) => setAcceptedTerms(event.target.checked)}
                      className="mt-0.5 h-4 w-4 rounded border-slate-300 accent-emerald-700 focus:ring-emerald-600"
                    />
                    <span>I agree to the Terms and Conditions.</span>
                  </label>
                </>
              ) : (
                <>
                  <Field
                    id="email"
                    label="Business email"
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={setEmail}
                    placeholder="you@company.com"
                  />
                  {!isForgot ? (
                    <>
                      <Field
                        id="password"
                        label="Password"
                        type={passwordVisible ? "text" : "password"}
                        autoComplete="current-password"
                        value={password}
                        onChange={setPassword}
                        placeholder="Enter your password"
                        suffix={passwordSuffix}
                      />
                      <div className="flex items-center justify-between gap-3">
                        <label className="flex items-center gap-2 text-sm text-slate-600">
                          <input
                            type="checkbox"
                            checked={rememberMe}
                            onChange={(event) => setRememberMe(event.target.checked)}
                            className="h-4 w-4 rounded border-slate-300 accent-emerald-700 focus:ring-emerald-600"
                          />
                          Remember me
                        </label>
                        <Link to="/forgot-password" className="text-sm font-medium text-emerald-800 hover:text-emerald-900">
                          Forgot password?
                        </Link>
                      </div>
                    </>
                  ) : null}
                </>
              )}

              <Button
                type="submit"
                disabled={submitting}
                className="h-11 w-full rounded-lg bg-emerald-700 text-sm font-semibold text-white hover:bg-emerald-800 focus-visible:ring-emerald-600"
              >
                {submitting ? <LoaderCircle className="h-4 w-4 animate-spin" /> : null}
                {submitting
                  ? isForgot
                    ? "Sending request…"
                    : isRegister
                      ? "Creating account…"
                      : "Signing in…"
                  : isForgot
                    ? "Send reset link"
                    : isRegister
                      ? "Create account"
                      : "Sign in"}
                {!submitting && !isForgot ? <ArrowRight className="h-4 w-4" /> : null}
              </Button>
            </form>

            {!isRegister && !isForgot ? (
              <>
                <div className="my-5 flex items-center gap-3">
                  <span className="h-px flex-1 bg-slate-200" />
                  <span className="text-xs text-slate-400">or</span>
                  <span className="h-px flex-1 bg-slate-200" />
                </div>
                <Button
                  type="button"
                  variant="outline"
                  disabled={submitting}
                  onClick={handleDemoAccess}
                  className="h-11 w-full rounded-lg border-slate-300 text-slate-800 hover:bg-slate-50"
                >
                  {submitting ? <LoaderCircle className="h-4 w-4 animate-spin" /> : null}
                  Explore UrbanStyle Demo
                </Button>
              </>
            ) : null}

            <p className="mt-6 text-center text-sm text-slate-600">
              {isRegister ? (
                <>
                  Already have an account?{" "}
                  <Link to="/login" className="font-semibold text-emerald-800 hover:text-emerald-900">
                    Sign in
                  </Link>
                </>
              ) : isForgot ? (
                <Link to="/login" className="font-semibold text-emerald-800 hover:text-emerald-900">
                  Return to sign in
                </Link>
              ) : (
                <>
                  New to Business World Engine?{" "}
                  <Link to="/register" className="font-semibold text-emerald-800 hover:text-emerald-900">
                    Create an account
                  </Link>
                </>
              )}
            </p>
          </div>

          <aside className="hidden flex-col justify-between bg-slate-950 p-10 text-white lg:flex xl:p-14">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-emerald-300">
                Simulate. Verify. Launch.
              </p>
              <h2 className="mt-6 max-w-md text-3xl font-semibold leading-tight tracking-tight">
                Find the business-rule failures ordinary tests miss.
              </h2>
              <p className="mt-4 max-w-md text-sm leading-6 text-slate-300">
                Test campaigns, pricing, checkout, inventory, and returns in an isolated retail twin—not in production.
              </p>
            </div>

            <div className="my-10 space-y-3">
              {[
                "Exercise omnichannel customer journeys",
                "Verify inventory and promotion rules deterministically",
                "Review evidence before making a launch decision",
              ].map((item) => (
                <div key={item} className="flex items-center gap-3 rounded-lg border border-white/10 bg-white/[0.04] p-3.5">
                  <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-emerald-400/15 text-emerald-300">
                    <Check className="h-4 w-4" />
                  </span>
                  <p className="text-sm text-slate-200">{item}</p>
                </div>
              ))}
            </div>

            <p className="text-xs text-slate-400">
              Designed for safe pre-launch verification across digital and physical retail.
            </p>
          </aside>
        </section>
        <footer className="text-center text-xs text-slate-400">
          © {new Date().getFullYear()} Business World Engine
        </footer>
      </div>
    </main>
  );
}

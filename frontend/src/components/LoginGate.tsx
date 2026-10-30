import { useState } from "react";
import { Layers, Moon, Sun, Shield, Terminal, ArrowRight, User } from "lucide-react";
import type { AuthConfig, AuthUser } from "@/lib/api";
import { api } from "@/lib/api";

interface LoginGateProps {
  dark: boolean;
  onToggleTheme: () => void;
  config: AuthConfig | null;
  onLoginSuccess: (user: AuthUser) => void;
}

export function LoginGate({ dark, onToggleTheme, config, onLoginSuccess }: LoginGateProps) {
  const [loadingDev, setLoadingDev] = useState(false);
  const [devName, setDevName] = useState("");
  const [error, setError] = useState<string | null>(null);

  const googleEnabled = Boolean(config?.google_enabled);
  const githubEnabled = Boolean(config?.github_enabled);
  const devAllowed = Boolean(config?.dev_login_allowed);

  const handleDevLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoadingDev(true);
    setError(null);
    try {
      const res = await api.devLogin(devName.trim() || undefined);
      if (res.authenticated && res.user) {
        onLoginSuccess(res.user);
      } else {
        setError("Developer sign-in failed");
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Developer sign-in failed");
    } finally {
      setLoadingDev(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 select-none overflow-y-auto"
      style={{ backgroundColor: "var(--background)", color: "var(--foreground)" }}
    >
      <div className="absolute top-4 right-4">
        <button
          onClick={onToggleTheme}
          className="p-2.5 rounded-full border border-border bg-card/80 text-foreground hover:bg-muted transition-colors shadow-sm"
          aria-label="Toggle theme"
        >
          {dark ? <Sun size={18} /> : <Moon size={18} />}
        </button>
      </div>

      <div className="relative w-full max-w-sm rounded-2xl border border-border p-7 shadow-2xl bg-card space-y-6">
        <div className="flex flex-col items-center text-center space-y-3">
          <div className="w-16 h-16 rounded-2xl border border-border bg-background flex items-center justify-center shadow-md p-2">
            <img src="/logo.png" alt="CopyThat" className="w-12 h-12 object-contain" />
          </div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-foreground">Sign in to CopyThat</h1>
            <p className="text-xs text-muted-foreground mt-1">The right context. Clearer answers.</p>
          </div>
        </div>

        {error && (
          <div className="p-3 rounded-lg border border-red-500/30 bg-red-500/10 text-xs text-red-600 dark:text-red-400 font-medium">
            {error}
          </div>
        )}

        <div className="space-y-3">
          {googleEnabled ? (
            <a
              href="/api/auth/login/google"
              className="w-full flex items-center justify-center gap-3 py-2.5 px-4 rounded-xl border border-border bg-background text-foreground font-medium text-sm hover:bg-muted/80 active:scale-[0.99] transition-all shadow-sm"
            >
              <svg className="w-4 h-4 shrink-0" viewBox="0 0 24 24">
                <path
                  fill="#4285F4"
                  d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
                />
                <path
                  fill="#34A853"
                  d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
                />
                <path
                  fill="#FBBC05"
                  d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
                />
                <path
                  fill="#EA4335"
                  d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
                />
              </svg>
              <span>Continue with Google</span>
            </a>
          ) : (
            <div
              className="w-full flex items-center justify-between py-2.5 px-4 rounded-xl border border-dashed border-border text-muted-foreground text-xs opacity-70"
              title="Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to .env to enable"
            >
              <div className="flex items-center gap-2.5">
                <Shield size={14} />
                <span>Google OAuth</span>
              </div>
              <span className="text-[10px] uppercase font-mono px-1.5 py-0.5 rounded bg-muted">Not configured</span>
            </div>
          )}

          {githubEnabled ? (
            <a
              href="/api/auth/login/github"
              className="w-full flex items-center justify-center gap-3 py-2.5 px-4 rounded-xl border border-border bg-background text-foreground font-medium text-sm hover:bg-muted/80 active:scale-[0.99] transition-all shadow-sm"
            >
              <svg className="w-4 h-4 fill-current shrink-0" viewBox="0 0 24 24">
                <path fillRule="evenodd" clipRule="evenodd" d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z" />
              </svg>
              <span>Continue with GitHub</span>
            </a>
          ) : (
            <div
              className="w-full flex items-center justify-between py-2.5 px-4 rounded-xl border border-dashed border-border text-muted-foreground text-xs opacity-70"
              title="Add GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET to .env to enable"
            >
              <div className="flex items-center gap-2.5">
                <Shield size={14} />
                <span>GitHub OAuth</span>
              </div>
              <span className="text-[10px] uppercase font-mono px-1.5 py-0.5 rounded bg-muted">Not configured</span>
            </div>
          )}
        </div>

        {devAllowed && (
          <form onSubmit={handleDevLogin} className="pt-3 border-t border-border space-y-2.5">
            <div className="flex items-center gap-2 text-xs font-semibold text-muted-foreground">
              <Terminal size={13} />
              <span>Developer bypass</span>
            </div>
            <div className="flex gap-2">
              <input
                type="text"
                placeholder="Name (optional)"
                value={devName}
                onChange={(e) => setDevName(e.target.value)}
                className="w-full text-xs px-3 py-2 rounded-lg border border-border bg-background text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
              />
              <button
                type="submit"
                disabled={loadingDev}
                className="shrink-0 flex items-center gap-1.5 px-3 py-2 rounded-lg bg-primary text-primary-foreground text-xs font-medium hover:opacity-90 active:scale-95 transition-all shadow-sm disabled:opacity-50"
              >
                <span>{loadingDev ? "Entering..." : "Dev Login"}</span>
                <ArrowRight size={13} />
              </button>
            </div>
            {!googleEnabled && !githubEnabled && (
              <p className="text-[11px] text-muted-foreground leading-relaxed">
                Add <code className="text-foreground font-mono">GOOGLE_CLIENT_ID</code> or{" "}
                <code className="text-foreground font-mono">GITHUB_CLIENT_ID</code> to your{" "}
                <code className="text-foreground font-mono">.env</code> file for live OAuth login.
              </p>
            )}
          </form>
        )}
      </div>
    </div>
  );
}

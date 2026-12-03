import { useNavigate, useLocation, Link } from "react-router-dom";
import { useState, FormEvent } from "react";
import { useAuth } from "../../contexts/AuthContext";
import { authApi } from "../../api";

import {
  Eye,
  EyeOff,
  Mail,
  Lock,
  ArrowRight,
  GraduationCap,
  ShieldCheck,
  BrainCircuit,
  CheckCircle2,
  AlertCircle,
  X
} from "lucide-react";

import "./Login.css";

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const { login } = useAuth();
  const routeState = (location.state as { message?: string; emailVerificationWarning?: boolean } | null) || null;

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [roleIntent, setRoleIntent] = useState("");
  const [rememberMe, setRememberMe] = useState(false);

  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  // Forgot password modal state
  const [showForgotModal, setShowForgotModal] = useState(false);
  const [forgotEmail, setForgotEmail] = useState("");
  const [forgotLoading, setForgotLoading] = useState(false);
  const [forgotSuccess, setForgotSuccess] = useState<string | null>(null);
  const [forgotError, setForgotError] = useState("");

  const handleLogin = async (e?: FormEvent) => {
    if (e) e.preventDefault();

    if (!roleIntent) {
      setError("Please select your account type before signing in.");
      return;
    }

    setError("");
    setLoading(true);

    try {
      await login({
        email: email.trim().toLowerCase(),
        password,
        account_type: roleIntent,
        rememberMe,
      });

      navigate("/dashboard");
    } catch (err: any) {
      setError(typeof err?.message === "string" ? err.message : "Failed to log in");
      // Clear password on failed login
      setPassword("");
    } finally {
      setLoading(false);
    }
  };

  const handleForgotPassword = async (e: FormEvent) => {
    e.preventDefault();
    if (!forgotEmail) {
      setForgotError("Please enter your college email address.");
      return;
    }

    setForgotLoading(true);
    setForgotError("");
    setForgotSuccess(null);

    try {
      const res: any = await authApi.forgotPassword({ email: forgotEmail.trim().toLowerCase() });
      setForgotSuccess(res?.message || `A password reset link has been dispatched to ${forgotEmail}. Please check your email inbox.`);
    } catch (err: any) {
      setForgotError(err.message || "Failed to send password reset email.");
    } finally {
      setForgotLoading(false);
    }
  };

  return (
    <div className="login-canvas">

      {/* AMBIENT BACKGROUND GLOWS */}
      <div className="login-ambient-glow login-glow-1" />
      <div className="login-ambient-glow login-glow-2" />
      <div className="login-ambient-glow login-glow-3" />

      {/* CENTERED AUTHENTICATION COMPOSITION */}
      <div className="login-container">

        {/* LEFT SIDE: PREMIUM CAMPUS VISUAL HERO CARD */}
        <section className="login-visual-panel">

          <div className="login-visual-image-wrapper">

            {/* Campus Photo Background */}
            <img
              src="/sbjit-campus.jpg"
              alt="SB Jain Institute of Technology, Management & Research, Nagpur"
              className="login-visual-bg-img"
            />

            {/* Glossy Multi-Gradient & Sheen Overlays */}
            <div className="login-visual-gradient-overlay" />
            <div className="login-visual-sheen" />

            {/* Layered Content Over Image */}
            <div className="login-visual-content">

              {/* Brand Logo Header */}
              <Link to="/" className="login-brand-link">
                <div className="login-brand-logo">
                  <GraduationCap size={24} />
                </div>

                <div>
                  <div className="login-brand-title">
                    HiéraSync <span className="login-brand-ai">AI</span>
                  </div>
                  <div className="login-brand-sub">
                    Academic Workflow Management
                  </div>
                </div>
              </Link>

              {/* Main Tagline & Hero Copy */}
              <div className="login-visual-hero">
                <div className="login-pill-badge">
                  <span className="login-pill-dot" />
                  <span>SECURE INSTITUTIONAL PORTAL</span>
                </div>

                <h2>
                  Department Orchestration & Workflow Intelligence
                </h2>

                <p>
                  Centralized academic coordination, role-scoped task pipelines,
                  calendar alignment, and department analytics for SBJIT Nagpur.
                </p>
              </div>

              {/* Value Highlights Pill Row */}
              <div className="login-visual-features">
                <div className="login-feature-item">
                  <div className="login-feature-icon">
                    <ShieldCheck size={16} />
                  </div>
                  <div className="login-feature-text">
                    <strong>Enterprise RBAC</strong>
                    <span>Admin • HOD • Faculty</span>
                  </div>
                </div>

                <div className="login-feature-item">
                  <div className="login-feature-icon">
                    <BrainCircuit size={16} />
                  </div>
                  <div className="login-feature-text">
                    <strong>Smart Insights</strong>
                    <span>Predictive workload AI</span>
                  </div>
                </div>
              </div>

              {/* Bottom Trust Watermark */}
              <div className="login-visual-footer">
                <div className="login-trust-icon">
                  <CheckCircle2 size={16} />
                </div>
                <span>SB Jain Institute of Technology, Management & Research</span>
              </div>

            </div>

          </div>

        </section>

        {/* RIGHT SIDE: AUTHENTICATION FORM CARD */}
        <section className="login-form-panel">

          <div className="login-card-inner">

            {/* Mobile Header */}
            <div className="login-mobile-header">
              <Link to="/" className="login-brand-link-mobile">
                <div className="login-brand-logo-mobile">
                  <GraduationCap size={22} />
                </div>
                <div>
                  <div className="login-brand-title-mobile">
                    HiéraSync <span className="login-brand-ai">AI</span>
                  </div>
                  <div className="login-brand-sub-mobile">
                    SBJIT NAGPUR
                  </div>
                </div>
              </Link>
            </div>

            {/* Login Header */}
            <div className="login-header-group">
              <div className="login-eyebrow">
                <span className="login-eyebrow-bar" />
                <span>DEPARTMENT SIGN IN</span>
              </div>

              <h1>Welcome Back</h1>

              <p>
                Sign in to access your HieraSync academic workspace.
              </p>
            </div>

            {/* Registration / Status Notice */}
            {!error && routeState?.message && (
              <div
                className={
                  routeState.emailVerificationWarning
                    ? "mb-4 p-3 bg-amber-50 border border-amber-200 text-amber-800 text-xs rounded-xl flex items-center gap-2"
                    : "mb-4 p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs rounded-xl flex items-center gap-2"
                }
              >
                <span>{routeState.message}</span>
              </div>
            )}

            {/* Error Notification */}
            {error && (
              <div className="login-error-banner">
                <span>{error}</span>
              </div>
            )}

            {/* =====================================================
                LOGIN FORM
            ===================================================== */}
            <form onSubmit={handleLogin} className="login-form">

              {/* Account Type Selector */}
              <div className="login-field-group">
                <label htmlFor="account-type" className="login-label">
                  Account Type
                </label>

                <div className="login-select-wrapper">
                  <select
                    id="account-type"
                    value={roleIntent}
                    onChange={(e) => setRoleIntent(e.target.value)}
                    className="login-select"
                    required
                  >
                    <option value="" disabled>
                      -- Select Your Account Type --
                    </option>
                    <option value="ADMIN">
                      Administrator
                    </option>
                    <option value="HOD">
                      Head of Department (HOD)
                    </option>
                    <option value="FACULTY">
                      Faculty / Staff (Teacher)
                    </option>
                    <option value="STUDENT">
                      Student / Member
                    </option>
                  </select>
                </div>
              </div>

              {/* Email Address Field */}
              <div className="login-field-group">
                <label htmlFor="email" className="login-label">
                  College Email Address
                </label>

                <div className="login-input-wrapper">
                  <Mail size={17} className="login-input-icon" />
                  <input
                    id="email"
                    type="email"
                    placeholder="name@sbjit.edu.in"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                    className="login-input"
                  />
                </div>
              </div>

              {/* Password Field */}
              <div className="login-field-group">
                <div className="login-label-row">
                  <label htmlFor="password" className="login-label">
                    Password
                  </label>

                  <button
                    type="button"
                    onClick={() => {
                      setForgotEmail(email);
                      setForgotError("");
                      setForgotSuccess(null);
                      
                      setShowForgotModal(true);
                    }}
                    className="login-forgot-btn"
                  >
                    Forgot Password?
                  </button>
                </div>

                <div className="login-input-wrapper">
                  <Lock size={17} className="login-input-icon" />
                  <input
                    id="password"
                    type={showPassword ? "text" : "password"}
                    placeholder="Enter your password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                    className="login-input login-input-password"
                  />

                  <button
                    type="button"
                    onClick={() => setShowPassword(!showPassword)}
                    className="login-eye-btn"
                    title={showPassword ? "Hide password" : "Show password"}
                  >
                    {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                  </button>
                </div>
              </div>

              {/* Remember Me */}
              <div className="login-remember-row">
                <label className="login-checkbox-label">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                    className="login-checkbox"
                  />
                  <span>Remember me on this device</span>
                </label>
              </div>

              {/* Primary Sign In Button */}
              <button
                type="submit"
                disabled={loading}
                className="login-submit-btn"
              >
                {loading ? (
                  <>
                    <div className="login-spinner" />
                    <span>Authenticating...</span>
                  </>
                ) : (
                  <>
                    <span>Sign In to Dashboard</span>
                    <ArrowRight size={18} className="login-btn-arrow" />
                  </>
                )}
              </button>

            </form>

            {/* Login Footer */}
            <div className="login-card-footer">
              <p>
                Don't have an account?{" "}
                <Link to="/register" className="login-register-link">
                  Create an Account
                </Link>
              </p>

              <div className="login-footer-meta">
                <span>HIÉRASYNC AI</span>
                <span>•</span>
                <span>SBJIT NAGPUR</span>
                <span>•</span>
                <span>CSE AI & ML</span>
              </div>
            </div>

          </div>

        </section>

      </div>

      {/* FORGOT PASSWORD MODAL */}
      {showForgotModal && (
        <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-100 relative">
            <button
              onClick={() => setShowForgotModal(false)}
              className="absolute top-4 right-4 text-slate-400 hover:text-slate-600 transition-colors"
            >
              <X size={20} />
            </button>

            <div className="flex items-center gap-2 mb-2">
              <div className="w-8 h-8 rounded-lg bg-indigo-50 text-indigo-600 flex items-center justify-center font-bold">
                <Lock size={16} />
              </div>
              <h3 className="text-lg font-bold text-slate-800">Reset Your Password</h3>
            </div>

            <p className="text-xs text-slate-500 mb-4 leading-relaxed">
              Enter your registered college email. A verified Firebase password reset action link will be generated.
            </p>

            {forgotError && (
              <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-700 text-xs rounded-xl flex items-center gap-2">
                <AlertCircle size={15} className="shrink-0" />
                <span>{forgotError}</span>
              </div>
            )}

            {forgotSuccess ? (
              <div className="mb-4 p-4 bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs rounded-xl space-y-3">
                <div className="flex items-center gap-2 font-bold text-sm">
                  <CheckCircle2 size={16} />
                  <span>Reset Email Sent</span>
                </div>
                
                <p className="leading-relaxed text-slate-700">
                  {forgotSuccess}
                </p>

                <p className="text-[11px] text-slate-500">
                  For security, the password reset link is sent exclusively to the email address above. Please open your email to complete the password reset.
                </p>

                <div className="pt-2">
                  <button
                    onClick={() => setShowForgotModal(false)}
                    className="w-full bg-indigo-600 hover:bg-indigo-700 text-white font-bold py-2.5 rounded-xl text-xs transition-colors shadow-sm"
                  >
                    Back to Sign In
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleForgotPassword} className="space-y-4">
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    Email Address
                  </label>
                  <div className="relative">
                    <Mail size={16} className="absolute left-3 top-3 text-slate-400" />
                    <input
                      type="email"
                      required
                      placeholder="name@sbjit.edu.in"
                      value={forgotEmail}
                      onChange={(e) => setForgotEmail(e.target.value)}
                      className="w-full text-sm pl-9 pr-3 py-2 border border-slate-300 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    />
                  </div>
                </div>

                <div className="flex justify-end gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => setShowForgotModal(false)}
                    className="px-4 py-2 text-xs font-bold text-slate-600 hover:bg-slate-100 rounded-lg"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={forgotLoading}
                    className="px-4 py-2 text-xs font-bold bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg disabled:opacity-50 flex items-center gap-1.5"
                  >
                    {forgotLoading ? "Processing..." : "Generate Reset Link"}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

    </div>
  );
}

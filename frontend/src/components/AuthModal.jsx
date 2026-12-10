import React, { useEffect, useState } from "react";
import { useAuth } from "../hooks/useAuth";
import {
  XMarkIcon,
  EnvelopeIcon,
  LockClosedIcon,
  UserIcon,
  SparklesIcon,
  EyeIcon,
  EyeSlashIcon,
} from "@heroicons/react/24/outline";

function AuthModal({ onClose, onSuccess, initialMode = "signin" }) {
  const [mode, setMode] = useState(initialMode); // 'signin', 'signup', or 'forgot'
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [successMessage, setSuccessMessage] = useState(null);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const [formData, setFormData] = useState({
    fullName: "",
    email: "",
    password: "",
    confirmPassword: "",
    role: "student",
    consent: false,
    teacherInviteCode: "",
  });

  const { signUp, signIn, signInWithGoogle, requestPasswordReset } = useAuth();

  const handleInputChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value,
    });
    setError(null);
  };

  const validateForm = () => {
    if (mode === "forgot") {
      if (!formData.email.trim() || !formData.email.includes("@")) {
        setError("Please enter a valid email address");
        return false;
      }
      return true;
    }
    if (mode === "signup") {
      if (!formData.consent) {
        setError("Please accept the Privacy Policy and Terms of Service");
        return false;
      }
      if (!formData.fullName.trim()) {
        setError("Please enter your full name");
        return false;
      }
      if (formData.password !== formData.confirmPassword) {
        setError("Passwords do not match");
        return false;
      }
      // Mirrors the backend password policy (FR-AUTH-03)
      if (
        formData.password.length < 8 ||
        !/[A-Z]/.test(formData.password) ||
        !/[a-z]/.test(formData.password) ||
        !/\d/.test(formData.password)
      ) {
        setError(
          "Password must be at least 8 characters and include an uppercase letter, a lowercase letter, and a digit"
        );
        return false;
      }
    }

    if (!formData.email.trim() || !formData.email.includes("@")) {
      setError("Please enter a valid email address");
      return false;
    }

    if (mode !== "forgot" && !formData.password.trim()) {
      setError("Please enter a password");
      return false;
    }

    return true;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    if (!validateForm()) return;

    try {
      setLoading(true);
      setError(null);
      setSuccessMessage(null);

      let result;
      if (mode === "forgot") {
        result = await requestPasswordReset(formData.email);
        if (result.error) {
          setError(result.error.message);
        } else {
          setSuccessMessage(result.message);
        }
      } else if (mode === "signup") {
        result = await signUp(
          formData.email,
          formData.password,
          formData.fullName,
          formData.role,
          formData.teacherInviteCode,
          formData.consent
        );

        if (result.error) {
          setError(result.error.message);
        } else {
          // Successfully signed up - DON'T auto sign in, show sign in page
          setSuccessMessage(
            result.user?.teacherRequest === "pending"
              ? "Account created! Your teacher request is waiting for an admin to approve it. You can sign in and use Cognify as a student until then."
              : "Account created successfully! Please sign in with your credentials."
          );
          setMode("signin");
          // Clear the password fields but keep email
          setFormData({
            ...formData,
            password: "",
            confirmPassword: "",
          });
        }
      } else {
        result = await signIn(formData.email, formData.password);

        if (result.error) {
          setError(result.error.message);
        } else {
          // Successfully signed in - call onSuccess to navigate to chat page
          if (onSuccess) {
            onSuccess();
          } else if (onClose) {
            onClose();
          }
        }
      }
    } catch (err) {
      console.error("Auth error:", err);
      // Show more detailed error message
      const errorMessage =
        err.message || "An unexpected error occurred. Please try again.";
      setError(errorMessage);
    } finally {
      setLoading(false);
    }
  };

  const handleSocialAuth = async (provider) => {
    try {
      setLoading(true);
      setError(null);
      if (provider !== "google") {
        setError(`${provider} authentication coming soon!`);
        return;
      }

      const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID;
      if (!clientId) {
        setError("Google sign-in is not configured.");
        return;
      }

      await new Promise((resolve, reject) => {
        if (window.google?.accounts?.id) {
          resolve();
          return;
        }
        const script = document.createElement("script");
        script.src = "https://accounts.google.com/gsi/client";
        script.async = true;
        script.defer = true;
        script.onload = resolve;
        script.onerror = () => reject(new Error("Could not load Google sign-in."));
        document.head.appendChild(script);
      });

      await new Promise((resolve, reject) => {
        window.google.accounts.id.initialize({
          client_id: clientId,
          callback: async (response) => {
            const result = await signInWithGoogle(response.credential);
            if (result.error) {
              setError(result.error.message);
              reject(new Error(result.error.message));
            } else {
              if (onSuccess) onSuccess();
              else if (onClose) onClose();
              resolve();
            }
          },
        });
        window.google.accounts.id.prompt((notification) => {
          if (notification.isNotDisplayed() || notification.isSkippedMoment()) {
            reject(new Error("Google sign-in was cancelled or unavailable."));
          }
        });
      });
    } catch (err) {
      setError("An unexpected error occurred");
      console.error("Auth error:", err);
    } finally {
      setLoading(false);
    }
  };

  const switchMode = () => {
    setMode(mode === "signin" ? "signup" : "signin");
    setError(null);
    setSuccessMessage(null);
    setFormData({
      fullName: "",
      email: "",
      password: "",
      confirmPassword: "",
      role: "student",
      teacherInviteCode: "",
    });
  };

  useEffect(() => {
    const handleEscape = (e) => {
      if (e.key === "Escape") onClose();
    };

    document.addEventListener("keydown", handleEscape);
    return () => document.removeEventListener("keydown", handleEscape);
  }, [onClose]);

  useEffect(() => {
    const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID;
    if (!clientId) return;

    const renderGoogleButton = () => {
      if (!window.google?.accounts?.id) return;
      window.google.accounts.id.initialize({
        client_id: clientId,
        callback: async (response) => {
          const result = await signInWithGoogle(response.credential);
          if (result.error) {
            setError(result.error.message);
          } else if (onSuccess) {
            onSuccess();
          } else if (onClose) {
            onClose();
          }
        },
      });
      window.google.accounts.id.renderButton(
        document.getElementById("google-signin-button"),
        { type: "standard", theme: "outline", size: "large", width: 220 }
      );
    };

    if (window.google?.accounts?.id) {
      renderGoogleButton();
      return;
    }
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.onload = renderGoogleButton;
    document.head.appendChild(script);
  }, [onClose, onSuccess, signInWithGoogle]);

  return (
    <div
      className="fixed inset-0 bg-black/60 backdrop-blur-sm flex justify-center items-center z-50 p-4"
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className="bg-gradient-to-br from-red-50 via-white to-gray-50 rounded-3xl max-w-5xl w-full max-h-[90vh] overflow-hidden shadow-2xl flex flex-col">
        <div className="grid md:grid-cols-2 flex-1 overflow-hidden">
          {/* Left Side - Illustration/Branding */}
          <div className="hidden md:block bg-gradient-to-br from-red-600 to-red-800 p-12 relative overflow-hidden">
            {/* Abstract Background Graphics */}
            <div className="absolute inset-0 opacity-20">
              <div className="absolute top-10 left-10 w-40 h-40 bg-white rounded-full blur-3xl"></div>
              <div className="absolute bottom-20 right-10 w-60 h-60 bg-red-300 rounded-full blur-3xl"></div>
              <div className="absolute top-1/2 left-1/4 w-32 h-32 bg-orange-300 rounded-full blur-2xl"></div>
            </div>

            <div className="relative z-10 h-full flex flex-col justify-between overflow-y-auto">
              <div>
                <div className="flex items-center space-x-3 mb-8">
                  <div className="w-12 h-12 bg-white rounded-xl flex items-center justify-center shadow-lg">
                    <SparklesIcon className="w-7 h-7 text-red-600" />
                  </div>
                  <h2 className="text-2xl font-bold text-white">Cognify AI</h2>
                </div>

                <h3 className="text-4xl font-bold text-white mb-6 leading-tight">
                  {mode === "signup"
                    ? "Start Your Learning Journey"
                    : "Welcome Back!"}
                </h3>
                <p className="text-red-100 text-lg mb-8">
                  {mode === "signup"
                    ? "Join thousands of students transforming their education with AI-powered learning."
                    : "Continue your personalized learning experience with intelligent study tools."}
                </p>
              </div>

              <div className="space-y-6">
                <div className="flex items-start space-x-3">
                  <div className="w-10 h-10 bg-white/20 rounded-lg flex items-center justify-center flex-shrink-0">
                    <SparklesIcon className="w-5 h-5 text-white" />
                  </div>
                  <div>
                    <h4 className="text-white font-semibold mb-1">
                      AI-Powered Learning
                    </h4>
                    <p className="text-red-100 text-sm">
                      Personalized content adapted to your pace
                    </p>
                  </div>
                </div>

                <div className="flex items-start space-x-3">
                  <div className="w-10 h-10 bg-white/20 rounded-lg flex items-center justify-center flex-shrink-0">
                    <svg
                      className="w-5 h-5 text-white"
                      fill="none"
                      stroke="currentColor"
                      viewBox="0 0 24 24"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={2}
                        d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"
                      />
                    </svg>
                  </div>
                  <div>
                    <h4 className="text-white font-semibold mb-1">
                      Track Your Progress
                    </h4>
                    <p className="text-red-100 text-sm">
                      Detailed analytics and performance insights
                    </p>
                  </div>
                </div>

                <div className="flex items-start space-x-3">
                  <div className="w-10 h-10 bg-white/20 rounded-lg flex items-center justify-center flex-shrink-0">
                    <svg
                      className="w-5 h-5 text-white"
                      fill="none"
                      stroke="currentColor"
                      viewBox="0 0 24 24"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={2}
                        d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"
                      />
                    </svg>
                  </div>
                  <div>
                    <h4 className="text-white font-semibold mb-1">
                      24/7 Availability
                    </h4>
                    <p className="text-red-100 text-sm">
                      Learn anytime, anywhere you want
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Right Side - Form */}
          <div className="p-8 md:p-12 relative overflow-y-auto">
            <button
              onClick={onClose}
              className="absolute top-6 right-6 p-2 hover:bg-red-100 rounded-lg transition-colors z-10"
              aria-label="Close"
            >
              <XMarkIcon className="w-6 h-6 text-gray-600" />
            </button>

            <div className="max-w-md mx-auto">
              {/* Mobile Logo */}
              <div className="md:hidden flex items-center justify-center space-x-3 mb-8">
                <div className="w-10 h-10 bg-gradient-to-br from-red-600 to-red-800 rounded-xl flex items-center justify-center">
                  <SparklesIcon className="w-6 h-6 text-white" />
                </div>
                <h2 className="text-2xl font-bold bg-gradient-to-r from-red-600 to-red-800 bg-clip-text text-transparent">
                  Cognify AI
                </h2>
              </div>

              <div className="mb-8">
                <h3 className="text-3xl font-bold text-gray-800 mb-2">
                  {mode === "signup"
                    ? "Create Account"
                    : mode === "forgot"
                      ? "Reset Password"
                      : "Sign In"}
                </h3>
                <p className="text-gray-600">
                  {mode === "signup"
                    ? "Fill in your details to get started"
                    : "Enter your credentials to continue"}
                </p>
              </div>

              {error && (
                <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-xl">
                  <p className="text-red-600 text-sm font-medium">{error}</p>
                </div>
              )}

              {successMessage && (
                <div className="mb-6 p-4 bg-green-50 border border-green-200 rounded-xl">
                  <p className="text-green-600 text-sm font-medium">
                    {successMessage}
                  </p>
                </div>
              )}

              <form onSubmit={handleSubmit} className="space-y-5">
                {mode === "signup" && (
                  <div>
                    <label className="block text-sm font-semibold text-gray-700 mb-2">
                      Full Name
                    </label>
                    <div className="relative">
                      <UserIcon className="absolute left-4 top-1/2 transform -translate-y-1/2 w-5 h-5 text-gray-400" />
                      <input
                        type="text"
                        name="fullName"
                        value={formData.fullName}
                        onChange={handleInputChange}
                        placeholder="John Doe"
                        className="w-full pl-12 pr-4 py-3.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-red-500 focus:border-transparent transition-all outline-none"
                      />
                    </div>
                  </div>
                )}

                {mode === "signup" && (
                  <div>
                    <label className="block text-sm font-semibold text-gray-700 mb-2">
                      I am a
                    </label>
                    <div className="grid grid-cols-2 gap-3">
                      {[
                        { value: "student", label: "Student" },
                        { value: "teacher", label: "Teacher" },
                      ].map((option) => (
                        <button
                          key={option.value}
                          type="button"
                          onClick={() =>
                            setFormData({ ...formData, role: option.value })
                          }
                          aria-pressed={formData.role === option.value}
                          className={`py-3 rounded-xl border font-semibold transition-all ${
                            formData.role === option.value
                              ? "border-red-600 bg-red-50 text-red-700"
                              : "border-gray-300 text-gray-600 hover:border-gray-400"
                          }`}
                        >
                          {option.label}
                        </button>
                      ))}
                    </div>
                    {formData.role === "teacher" && (
                      <div className="mt-3">
                        <label
                          htmlFor="teacher-invite-code"
                          className="block text-sm font-semibold text-gray-700 mb-2"
                        >
                          Institution invite code{" "}
                          <span className="font-normal text-gray-500">(optional)</span>
                        </label>
                        <input
                          id="teacher-invite-code"
                          type="text"
                          name="teacherInviteCode"
                          value={formData.teacherInviteCode}
                          onChange={handleInputChange}
                          maxLength={64}
                          autoComplete="off"
                          placeholder="e.g. CAMPUS-2026"
                          className="w-full px-4 py-3 border border-gray-300 rounded-xl focus:ring-2 focus:ring-red-500 focus:border-transparent transition-all outline-none"
                        />
                        <p className="mt-1 text-xs text-gray-500">
                          Without a code, an admin approves your teacher account. Until then
                          you can use Cognify as a student.
                        </p>
                      </div>
                    )}
                  </div>
                )}

                <div>
                  <label className="block text-sm font-semibold text-gray-700 mb-2">
                    Email Address
                  </label>
                  <div className="relative">
                    <EnvelopeIcon className="absolute left-4 top-1/2 transform -translate-y-1/2 w-5 h-5 text-gray-400" />
                    <input
                      type="email"
                      name="email"
                      value={formData.email}
                      onChange={handleInputChange}
                      placeholder="you@example.com"
                      className="w-full pl-12 pr-4 py-3.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-red-500 focus:border-transparent transition-all outline-none"
                    />
                  </div>
                </div>

                {mode !== "forgot" && (
                <div>
                  <label className="block text-sm font-semibold text-gray-700 mb-2">
                    Password
                  </label>
                  <div className="relative">
                    <LockClosedIcon className="absolute left-4 top-1/2 transform -translate-y-1/2 w-5 h-5 text-gray-400" />
                    <input
                      type={showPassword ? "text" : "password"}
                      name="password"
                      value={formData.password}
                      onChange={handleInputChange}
                      placeholder="••••••••"
                      minLength={mode === "signup" ? 8 : undefined}
                      className="w-full pl-12 pr-12 py-3.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-red-500 focus:border-transparent transition-all outline-none"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-4 top-1/2 transform -translate-y-1/2 text-gray-400 hover:text-gray-600"
                    >
                      {showPassword ? (
                        <EyeSlashIcon className="w-5 h-5" />
                      ) : (
                        <EyeIcon className="w-5 h-5" />
                      )}
                    </button>
                  </div>
                  {mode === "signup" && (
                    <p className="mt-1 text-xs text-gray-500">At least 8 characters, with an uppercase letter, a lowercase letter and a digit.</p>
                  )}
                </div>
                )}

                {mode === "signin" && (
                  <div className="text-right">
                  <button
                    type="button"
                    onClick={() => {
                      setMode("forgot");
                      setError(null);
                      setSuccessMessage(null);
                    }}
                    className="text-sm text-red-600 hover:text-red-700 font-semibold"
                  >
                    Forgot password?
                  </button>
                  </div>
                )}

                {mode === "signup" && (
                  <div>
                    <label className="block text-sm font-semibold text-gray-700 mb-2">
                      Confirm Password
                    </label>
                    <div className="relative">
                      <LockClosedIcon className="absolute left-4 top-1/2 transform -translate-y-1/2 w-5 h-5 text-gray-400" />
                      <input
                        type={showConfirmPassword ? "text" : "password"}
                        name="confirmPassword"
                        value={formData.confirmPassword}
                        onChange={handleInputChange}
                        placeholder="••••••••"
                        minLength={8}
                        className="w-full pl-12 pr-12 py-3.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-red-500 focus:border-transparent transition-all outline-none"
                      />
                      <button
                        type="button"
                        onClick={() =>
                          setShowConfirmPassword(!showConfirmPassword)
                        }
                        className="absolute right-4 top-1/2 transform -translate-y-1/2 text-gray-400 hover:text-gray-600"
                      >
                        {showConfirmPassword ? (
                          <EyeSlashIcon className="w-5 h-5" />
                        ) : (
                          <EyeIcon className="w-5 h-5" />
                        )}
                      </button>
                    </div>
                  </div>
                )}

                {mode === "signup" && (
                  <label className="flex items-start gap-3 text-sm text-gray-600">
                    <input
                      type="checkbox"
                      name="consent"
                      checked={formData.consent}
                      onChange={(e) =>
                        setFormData({ ...formData, consent: e.target.checked })
                      }
                      className="mt-1 h-4 w-4 rounded border-gray-300 text-red-600 focus:ring-red-500"
                    />
                    <span>
                      I accept the{" "}
                      <a href="/privacy-policy" className="text-red-600 hover:underline" target="_blank" rel="noreferrer">
                        Privacy Policy
                      </a>{" "}
                      and{" "}
                      <a href="/terms" className="text-red-600 hover:underline" target="_blank" rel="noreferrer">
                        Terms of Service
                      </a>
                      .
                    </span>
                  </label>
                )}

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-4 bg-gradient-to-r from-red-600 to-red-700 text-white rounded-xl font-bold text-lg hover:from-red-700 hover:to-red-800 transition-all shadow-lg hover:shadow-xl transform hover:scale-[1.02] disabled:opacity-50 disabled:cursor-not-allowed disabled:transform-none"
                >
                  {loading ? (
                    <span className="flex items-center justify-center">
                      <svg
                        className="animate-spin -ml-1 mr-3 h-5 w-5 text-white"
                        xmlns="http://www.w3.org/2000/svg"
                        fill="none"
                        viewBox="0 0 24 24"
                      >
                        <circle
                          className="opacity-25"
                          cx="12"
                          cy="12"
                          r="10"
                          stroke="currentColor"
                          strokeWidth="4"
                        ></circle>
                        <path
                          className="opacity-75"
                          fill="currentColor"
                          d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                        ></path>
                      </svg>
                      Processing...
                    </span>
                  ) : mode === "signup" ? (
                    "Create Account"
                  ) : mode === "forgot" ? (
                    "Send Reset Link"
                  ) : (
                    "Sign In"
                  )}
                </button>
              </form>

              <div className="mt-6">
                <div className="relative">
                  <div className="absolute inset-0 flex items-center">
                    <div className="w-full border-t border-gray-300"></div>
                  </div>
                  <div className="relative flex justify-center text-sm">
                    <span className="px-4 bg-white text-gray-500 font-medium">
                      Or continue with
                    </span>
                  </div>
                </div>

                <div className="mt-6 grid grid-cols-2 gap-4">
                  <div
                    id="google-signin-button"
                    className="flex justify-center min-h-[44px]"
                    aria-label="Sign in with Google"
                  />

                  <button
                    type="button"
                    onClick={() => handleSocialAuth("github")}
                    disabled={loading}
                    className="flex items-center justify-center gap-3 px-4 py-3 bg-gray-900 text-white rounded-xl hover:bg-gray-800 transition-colors disabled:opacity-50"
                  >
                    <svg
                      className="w-5 h-5"
                      fill="currentColor"
                      viewBox="0 0 24 24"
                    >
                      <path d="M12 0c-6.626 0-12 5.373-12 12 0 5.302 3.438 9.8 8.207 11.387.599.111.793-.261.793-.577v-2.234c-3.338.726-4.033-1.416-4.033-1.416-.546-1.387-1.333-1.756-1.333-1.756-1.089-.745.083-.729.083-.729 1.205.084 1.839 1.237 1.839 1.237 1.07 1.834 2.807 1.304 3.492.997.107-.775.418-1.305.762-1.604-2.665-.305-5.467-1.334-5.467-5.931 0-1.311.469-2.381 1.236-3.221-.124-.303-.535-1.524.117-3.176 0 0 1.008-.322 3.301 1.23.957-.266 1.983-.399 3.003-.404 1.02.005 2.047.138 3.006.404 2.291-1.552 3.297-1.23 3.297-1.23.653 1.653.242 2.874.118 3.176.77.84 1.235 1.911 1.235 3.221 0 4.609-2.807 5.624-5.479 5.921.43.372.823 1.102.823 2.222v3.293c0 .319.192.694.801.576 4.765-1.589 8.199-6.086 8.199-11.386 0-6.627-5.373-12-12-12z" />
                    </svg>
                    <span className="text-sm font-medium">GitHub</span>
                  </button>
                </div>
                <p className="mt-3 text-xs text-gray-500 text-center">
                  Signing in with Google for the first time links it to an
                  existing account with the same email and replaces that
                  account&apos;s password. Use &ldquo;Forgot password&rdquo; to set a
                  new one later.
                </p>
              </div>

              <div className="mt-8 text-center">
                <p className="text-gray-600">
                  {mode === "signup"
                    ? "Already have an account?"
                    : mode === "forgot"
                      ? "Remembered your password?"
                      : "Don't have an account?"}{" "}
                  <button
                    type="button"
                    onClick={() => {
                      if (mode === "forgot") {
                        setMode("signin");
                        setError(null);
                        setSuccessMessage(null);
                      } else {
                        switchMode();
                      }
                    }}
                    className="text-red-600 hover:text-red-700 font-semibold hover:underline"
                  >
                    {mode === "signup" ? "Sign In" : mode === "forgot" ? "Sign In" : "Sign Up"}
                  </button>
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default AuthModal;

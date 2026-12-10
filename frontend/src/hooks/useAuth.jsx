import { useState, useEffect, createContext, useContext } from "react";
import { apiService } from "../services/apiService";

const AuthContext = createContext({});
const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

// FastAPI returns `detail` as a string, or as a list of validation errors (422)
const getErrorMessage = (data, fallback) => {
  if (typeof data?.detail === "string") return data.detail;
  if (Array.isArray(data?.detail) && data.detail.length > 0) {
    return data.detail[0].msg?.replace(/^Value error, /, "") || fallback;
  }
  return fallback;
};

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const clearSession = () => {
      setUser(null);
      localStorage.removeItem("user");
      localStorage.removeItem("access_token");
    };
    window.addEventListener("cognify:session-expired", clearSession);
    return () => window.removeEventListener("cognify:session-expired", clearSession);
  }, []);

  useEffect(() => {
    // Refresh role, name, and join date from the server, so sessions saved
    // before these fields existed (or before an admin changed the role) stay current
    const refreshProfile = async (token, storedUser) => {
      try {
        const response = await fetch(`${API_URL}/api/auth/me`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (response.status === 401) {
          // Share the one in-flight refresh with apiService so two refreshes never race (A5)
          const newToken = await apiService.refreshAccessToken();
          if (newToken) {
            await refreshProfile(newToken, storedUser);
            return;
          }
          window.dispatchEvent(new Event("cognify:session-expired"));
          return;
        }
        if (response.status === 403) {
          window.dispatchEvent(new Event("cognify:session-expired"));
          return;
        }
        if (!response.ok) return;
        const data = await response.json();
        const refreshed = {
          ...storedUser,
          name: data.full_name,
          role: data.role,
          createdAt: data.created_at,
          teacherRequest: data.teacher_request || null,
          consentRequired: Boolean(data.consent_required),
        };
        setUser(refreshed);
        localStorage.setItem("user", JSON.stringify(refreshed));
      } catch (error) {
        console.error("Error refreshing profile:", error);
      }
    };

    // Get initial session from localStorage
    const getInitialSession = () => {
      try {
        const storedUser = localStorage.getItem("user");
        const token = localStorage.getItem("access_token");
        if (storedUser && token) {
          const parsedUser = JSON.parse(storedUser);
          setUser(parsedUser);
          if (token !== "demo-token") {
            refreshProfile(token, parsedUser);
          }
        }
      } catch (error) {
        console.error("Error getting session:", error);
      } finally {
        setLoading(false);
      }
    };

    getInitialSession();
  }, []);

  // Sign up with email, password, and role ("student" or "teacher").
  // A teacher without a valid invite code waits for admin approval (A4).
  const signUp = async (
    email,
    password,
    fullName,
    role = "student",
    teacherInviteCode = "",
    consent = true
  ) => {
    try {
      const response = await fetch(`${API_URL}/api/auth/signup`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          email,
          password,
          fullName,
          role,
          consent,
          ...(role === "teacher" && teacherInviteCode.trim()
            ? { teacherInviteCode: teacherInviteCode.trim() }
            : {}),
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        return {
          user: null,
          error: { message: getErrorMessage(data, "Sign up failed") },
        };
      }

      // Create user object from response
      const userData = {
        id: data.user_id,
        email: data.email,
        name: data.full_name,
        role: data.role,
        createdAt: data.created_at,
        teacherRequest: data.teacher_request || null,
      };

      // Don't store user and token - let them sign in manually
      // This creates the account but doesn't log them in
      return { user: userData, error: null };
    } catch (error) {
      console.error("Error signing up:", error);
      return {
        user: null,
        error: {
          message:
            error.message ||
            "Network error. Please check if backend is running.",
        },
      };
    }
  };

  // Sign in with email and password
  const signIn = async (email, password) => {
    try {
      const response = await fetch(`${API_URL}/api/auth/signin`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        credentials: "include",
        body: JSON.stringify({ email, password }),
      });

      const data = await response.json();

      if (!response.ok) {
        return {
          user: null,
          error: { message: getErrorMessage(data, "Sign in failed") },
        };
      }

      // Create user object from response
      const userData = {
        id: data.user_id,
        email: data.email,
        name: data.full_name,
        role: data.role,
        createdAt: data.created_at,
        teacherRequest: data.teacher_request || null,
      };

      // Store user and token
      setUser(userData);
      localStorage.setItem("user", JSON.stringify(userData));
      localStorage.setItem("access_token", data.access_token);

      return { user: userData, error: null };
    } catch (error) {
      console.error("Error signing in:", error);
      return {
        user: null,
        error: {
          message:
            error.message ||
            "Network error. Please check if backend is running.",
        },
      };
    }
  };

  const signInWithGoogle = async (credential) => {
    try {
      const response = await fetch(`${API_URL}/api/auth/google`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ credential }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        return { user: null, error: { message: getErrorMessage(data, "Google sign-in failed") } };
      }
      const userData = {
        id: data.user_id,
        email: data.email,
        name: data.full_name,
        role: data.role,
        createdAt: data.created_at,
      };
      setUser(userData);
      localStorage.setItem("user", JSON.stringify(userData));
      localStorage.setItem("access_token", data.access_token);
      return { user: userData, error: null };
    } catch {
      return { user: null, error: { message: "Network error. Please try again." } };
    }
  };

  const refreshSession = async () => {
    try {
      const newToken = await apiService.refreshAccessToken();
      if (!newToken) return { error: { message: "Session expired" } };
      return { error: null };
    } catch {
      return { error: { message: "Network error. Please try again." } };
    }
  };

  // Sign out
  const signOut = async () => {
    try {
      await fetch(`${API_URL}/api/auth/logout`, {
        method: "POST",
        credentials: "include",
      }).catch(() => {});
      setUser(null);
      localStorage.removeItem("user");
      localStorage.removeItem("access_token");
      return { error: null };
    } catch {
      return { error: { message: "Network error. Please try again." } };
    }
  };

  const logoutEverywhere = async () => {
    try {
      // Goes through authenticatedFetch, so an expired access token is refreshed first
      const response = await apiService.authenticatedFetch(
        `${API_URL}/api/auth/logout-everywhere`,
        { method: "POST" },
      );
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        return { error: { message: getErrorMessage(data, "Could not log out everywhere") } };
      }
      // Clear local state only once the server has really revoked the sessions
      setUser(null);
      localStorage.removeItem("user");
      localStorage.removeItem("access_token");
      return { error: null };
    } catch {
      return { error: { message: "Network error. Please try again." } };
    }
  };

  // Get authorization header
  const getAuthHeader = () => {
    const token = localStorage.getItem("access_token");
    return token ? { Authorization: `Bearer ${token}` } : {};
  };

  // Update the signed-in user's own name (FR-AUTH-10)
  // Accept the Privacy Policy and Terms for an admin-created account (A6)
  const acceptConsent = async () => {
    try {
      const response = await fetch(`${API_URL}/api/auth/consent`, {
        method: "POST",
        headers: getAuthHeader(),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) return { error: { message: getErrorMessage(data, "Could not save your consent") } };
      const updated = { ...user, consentRequired: false };
      setUser(updated);
      localStorage.setItem("user", JSON.stringify(updated));
      return { error: null };
    } catch {
      return { error: { message: "Network error. Please try again." } };
    }
  };

  const updateProfile = async (fullName) => {
    try {
      const response = await fetch(`${API_URL}/api/auth/me`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", ...getAuthHeader() },
        body: JSON.stringify({ full_name: fullName }),
      });
      const data = await response.json();
      if (!response.ok) {
        return {
          error: { message: getErrorMessage(data, "Could not update profile") },
        };
      }
      const updatedUser = { ...user, name: data.full_name };
      setUser(updatedUser);
      localStorage.setItem("user", JSON.stringify(updatedUser));
      return { error: null };
    } catch (error) {
      console.error("Error updating profile:", error);
      return { error: { message: "Network error. Please try again." } };
    }
  };

  // Change password after confirming the current one (FR-AUTH-10)
  const changePassword = async (currentPassword, newPassword) => {
    try {
      const response = await fetch(`${API_URL}/api/auth/change-password`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...getAuthHeader() },
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        return {
          error: {
            message: getErrorMessage(data, "Could not change password"),
          },
        };
      }
      return { error: null };
    } catch (error) {
      console.error("Error changing password:", error);
      return { error: { message: "Network error. Please try again." } };
    }
  };

  const exportAccount = async () => {
    try {
      const response = await fetch(`${API_URL}/api/auth/export`, {
        headers: getAuthHeader(),
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        return { error: { message: getErrorMessage(data, "Could not export account") } };
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "cognify-account-export.json";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      return { error: null };
    } catch {
      return { error: { message: "Network error. Please try again." } };
    }
  };

  const deleteAccount = async (password) => {
    try {
      const response = await fetch(`${API_URL}/api/auth/delete`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...getAuthHeader() },
        body: JSON.stringify({ password }),
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        return { error: { message: getErrorMessage(data, "Could not delete account") } };
      }
      setUser(null);
      localStorage.removeItem("user");
      localStorage.removeItem("access_token");
      return { error: null };
    } catch {
      return { error: { message: "Network error. Please try again." } };
    }
  };

  const requestPasswordReset = async (email) => {
    try {
      const response = await fetch(`${API_URL}/api/auth/password-reset/request`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        return { error: { message: getErrorMessage(data, "Could not request password reset") } };
      }
      return { error: null, message: data.message };
    } catch {
      return { error: { message: "Network error. Please try again." } };
    }
  };

  const confirmEmailVerification = async (token) => {
    try {
      const response = await fetch(`${API_URL}/api/auth/email-verification/confirm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        return { error: { message: getErrorMessage(data, "Could not verify email") } };
      }
      return { error: null, message: data.message };
    } catch {
      return { error: { message: "Network error. Please try again." } };
    }
  };

  const confirmPasswordReset = async (token, newPassword) => {
    try {
      const response = await fetch(`${API_URL}/api/auth/password-reset/confirm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, new_password: newPassword }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        return { error: { message: getErrorMessage(data, "Could not reset password") } };
      }
      return { error: null, message: data.message };
    } catch {
      return { error: { message: "Network error. Please try again." } };
    }
  };

  // Sign in anonymously for demo mode
  const signInAnonymously = async () => {
    try {
      const demoUser = {
        id: "demo-" + Date.now(),
        email: "demo@cognify.ai",
        name: "Demo User",
      };

      setUser(demoUser);
      localStorage.setItem("user", JSON.stringify(demoUser));
      localStorage.setItem("access_token", "demo-token");

      return { user: demoUser, error: null };
    } catch (error) {
      console.error("Error in demo sign in:", error);
      return {
        user: null,
        error: { message: "Demo sign in failed" },
      };
    }
  };

  // Role helpers for hiding features the user cannot access (FR-AUTH-07).
  // The backend enforces access; this only controls what the UI shows.
  const role = user?.role || "student";
  const hasRole = (...roles) => roles.includes(role);
  // A demo session ("Get Started" without an account) has no account on the server
  const isDemo = Boolean(user?.id?.startsWith("demo-"));

  const value = {
    acceptConsent,
    user,
    loading,
    role,
    hasRole,
    isDemo,
    signUp,
    signIn,
    signInWithGoogle,
    signOut,
    refreshSession,
    logoutEverywhere,
    signInAnonymously,
    getAuthHeader,
    updateProfile,
    changePassword,
    exportAccount,
    deleteAccount,
    requestPasswordReset,
    confirmEmailVerification,
    confirmPasswordReset,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}

// Hook for getting current user ID
export function useUserId() {
  const { user } = useAuth();

  // Get user ID from authenticated user
  if (user?.id) {
    return user.id;
  }

  // Fallback to localStorage
  const storedUser = localStorage.getItem("user");
  if (storedUser) {
    try {
      return JSON.parse(storedUser).id;
    } catch (error) {
      console.error("Error parsing stored user:", error);
    }
  }

  return null;
}

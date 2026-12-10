import React, { useEffect, useState } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth.jsx";

function EmailAction() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { confirmEmailVerification, confirmPasswordReset } = useAuth();
  const [status, setStatus] = useState("idle");
  const [message, setMessage] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const token = params.get("token") || "";
  const action = window.location.pathname === "/verify-email" ? "verify" : "reset";

  useEffect(() => {
    if (action !== "verify") return;
    let active = true;
    confirmEmailVerification(token).then((result) => {
      if (!active) return;
      setStatus(result.error ? "error" : "success");
      setMessage(result.error?.message || result.message);
    });
    return () => {
      active = false;
    };
  }, [action, token]);

  const submitReset = async (event) => {
    event.preventDefault();
    if (!token) {
      setStatus("error");
      setMessage("This password reset link is invalid.");
      return;
    }
    if (password.length < 8 || !/[A-Z]/.test(password) || !/[a-z]/.test(password) || !/\d/.test(password)) {
      setStatus("error");
      setMessage("Password must be at least 8 characters and include an uppercase letter, lowercase letter, and digit.");
      return;
    }
    if (password !== confirm) {
      setStatus("error");
      setMessage("Passwords do not match.");
      return;
    }
    setStatus("loading");
    const result = await confirmPasswordReset(token, password);
    setStatus(result.error ? "error" : "success");
    setMessage(result.error?.message || result.message);
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50 p-4">
      <div className="w-full max-w-md bg-white rounded-2xl border border-gray-200 p-6 shadow-sm">
        <h1 className="text-2xl font-bold text-gray-900 mb-4">
          {action === "verify" ? "Email verification" : "Reset password"}
        </h1>
        {action === "verify" ? (
          <p className={status === "error" ? "text-red-700" : "text-gray-700"}>{status === "idle" ? "Verifying..." : message}</p>
        ) : (
          status === "success" ? (
            <p className="text-green-700">{message}</p>
          ) : (
            <form onSubmit={submitReset} className="space-y-4">
              <div>
                <label htmlFor="new-password" className="block text-sm font-semibold mb-2">New password</label>
                <input id="new-password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} className="w-full px-4 py-3 border rounded-xl" autoComplete="new-password" />
              </div>
              <div>
                <label htmlFor="confirm-password" className="block text-sm font-semibold mb-2">Confirm password</label>
                <input id="confirm-password" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} className="w-full px-4 py-3 border rounded-xl" autoComplete="new-password" />
              </div>
              {status === "error" && <p className="text-sm text-red-700">{message}</p>}
              <button type="submit" disabled={status === "loading"} className="w-full px-4 py-3 bg-red-600 text-white rounded-xl font-semibold disabled:opacity-50">
                {status === "loading" ? "Resetting..." : "Reset password"}
              </button>
            </form>
          )
        )}
        <button type="button" onClick={() => navigate("/")} className="mt-5 text-red-600 font-semibold">Back to Cognify</button>
      </div>
    </div>
  );
}

export default EmailAction;

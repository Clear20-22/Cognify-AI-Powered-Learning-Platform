import { useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../hooks/useAuth.jsx";

// Shown once to accounts an admin created (single or CSV import): they never
// saw the Privacy Policy and Terms, so they accept them here (A6, W8).
export default function ConsentPrompt() {
  const { user, acceptConsent, signOut } = useAuth();
  const [checked, setChecked] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  if (!user?.consentRequired) return null;

  const accept = async () => {
    setSaving(true);
    setError("");
    const result = await acceptConsent();
    if (result.error) setError(result.error.message);
    setSaving(false);
  };

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/50 p-4" role="dialog" aria-modal="true" aria-labelledby="consent-title">
      <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
        <h2 id="consent-title" className="text-xl font-semibold text-gray-900">Before you continue</h2>
        <p className="mt-2 text-sm text-gray-600">
          Your account was created by your institution. Please read and accept our policies to use Cognify.
        </p>
        <label className="mt-4 flex items-start gap-3 text-sm text-gray-700">
          <input type="checkbox" className="mt-1" checked={checked} onChange={(e) => setChecked(e.target.checked)} />
          <span>
            I agree to the{" "}
            <Link to="/privacy-policy" target="_blank" className="text-indigo-600 underline">Privacy Policy</Link>{" "}
            and{" "}
            <Link to="/terms" target="_blank" className="text-indigo-600 underline">Terms of Service</Link>.
          </span>
        </label>
        {error && <p className="mt-3 text-sm text-red-600">{error}</p>}
        <div className="mt-6 flex justify-end gap-3">
          <button type="button" onClick={signOut} className="rounded-xl px-4 py-2 text-sm text-gray-600 hover:bg-gray-100">
            Sign out
          </button>
          <button
            type="button"
            onClick={accept}
            disabled={!checked || saving}
            className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {saving ? "Saving..." : "Accept and continue"}
          </button>
        </div>
      </div>
    </div>
  );
}

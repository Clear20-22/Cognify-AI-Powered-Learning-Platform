import React from "react";
import { useParams, useNavigate } from "react-router-dom";

function PolicyPage() {
  const { kind } = useParams();
  const navigate = useNavigate();
  const isPrivacy = kind === "privacy" || window.location.pathname === "/privacy-policy";

  return (
    <main className="min-h-screen bg-gray-50 px-4 py-12">
      <article className="max-w-3xl mx-auto bg-white border border-gray-200 rounded-2xl p-8">
        <h1 className="text-3xl font-bold text-gray-900 mb-4">
          {isPrivacy ? "Privacy Policy" : "Terms of Service"}
        </h1>
        {isPrivacy ? (
          <div className="space-y-4 text-gray-700">
            <p>Cognify stores account details and learning activity needed to provide the service.</p>
            <p>You may export or delete your account from Profile Settings. Account deletion is irreversible.</p>
            <p>Do not submit passwords, payment secrets, or sensitive personal data into learning content.</p>
          </div>
        ) : (
          <div className="space-y-4 text-gray-700">
            <p>Use Cognify responsibly and do not abuse accounts, APIs, or other users.</p>
            <p>AI-generated answers can be inaccurate and must be verified by the user or a qualified teacher.</p>
            <p>Account owners are responsible for safeguarding their login credentials.</p>
          </div>
        )}
        <button type="button" onClick={() => navigate(-1)} className="mt-8 px-5 py-3 bg-red-600 text-white rounded-xl font-semibold">
          Back
        </button>
      </article>
    </main>
  );
}

export default PolicyPage;

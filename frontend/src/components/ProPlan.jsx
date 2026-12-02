import React, { useState } from "react";
import Sidebar from "./Sidebar";
import {
  Bars3Icon,
  SparklesIcon,
  CheckIcon,
  XMarkIcon,
  ChatBubbleLeftRightIcon,
  BookOpenIcon,
  AcademicCapIcon,
  ChartBarIcon,
  BoltIcon,
  ShieldCheckIcon,
  ChevronDownIcon,
} from "@heroicons/react/24/outline";

// Prices are placeholders until payments are connected.
const PRICES = {
  monthly: { amount: "৳299", period: "/month", note: "Billed every month" },
  yearly: { amount: "৳2,499", period: "/year", note: "Save 30% compared to monthly" },
};

const HIGHLIGHTS = [
  { icon: ChatBubbleLeftRightIcon, title: "Unlimited AI chat", text: "Ask as many questions as you like, with faster and more detailed answers.", color: "from-red-500 to-red-600" },
  { icon: BookOpenIcon, title: "Bigger document library", text: "Upload large PDFs and slides, and study from all of them at once.", color: "from-purple-500 to-purple-600" },
  { icon: AcademicCapIcon, title: "Unlimited practice tests", text: "Generate as many AI exams as you need, with explanations for every answer.", color: "from-green-500 to-green-600" },
  { icon: ChartBarIcon, title: "Advanced analytics", text: "Deeper performance insights and study-pattern reports to find weak spots.", color: "from-yellow-500 to-orange-600" },
  { icon: BoltIcon, title: "Priority speed", text: "Your requests go to the front of the queue, even at busy times.", color: "from-blue-500 to-blue-600" },
  { icon: ShieldCheckIcon, title: "Priority support", text: "Get help from our team quickly whenever something goes wrong.", color: "from-teal-500 to-teal-600" },
];

// [feature, free, pro] — true/false shows a check/cross, a string is shown as text.
const COMPARISON = [
  ["AI chat messages", "20 / day", "Unlimited"],
  ["Document uploads", "5 files", "Unlimited"],
  ["Max file size", "10 MB", "100 MB"],
  ["Practice tests", "3 / week", "Unlimited"],
  ["Answer explanations", true, true],
  ["Notes", true, true],
  ["Advanced analytics", false, true],
  ["Study-pattern reports", false, true],
  ["Priority speed", false, true],
  ["Priority support", false, true],
];

const FAQS = [
  ["Can I cancel anytime?", "Yes. You keep Pro until the end of the period you paid for, then go back to the Free plan. Your notes and documents stay safe."],
  ["Will I lose my data if I downgrade?", "No. Everything you created stays in your account. Only the Pro limits are removed."],
  ["Is there a student discount?", "The yearly plan already saves you 30%. Classroom and institution pricing is coming soon."],
  ["Which payment methods are accepted?", "Card and mobile payments will be supported when checkout opens."],
];

const Cell = ({ value }) => {
  if (value === true) return <CheckIcon className="w-5 h-5 text-green-600 mx-auto" aria-label="Included" />;
  if (value === false) return <XMarkIcon className="w-5 h-5 text-gray-300 mx-auto" aria-label="Not included" />;
  return <span>{value}</span>;
};

function ProPlan({ onNavigate }) {
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [billing, setBilling] = useState("yearly");
  const [upgradeClicked, setUpgradeClicked] = useState(false);
  const [openFaq, setOpenFaq] = useState(0);
  const price = PRICES[billing];

  return (
    <div className="min-h-screen bg-gradient-to-br from-red-50 via-white to-gray-50">
      {/* Navigation */}
      <nav className="bg-white/80 backdrop-blur-md shadow-sm sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-6 py-4 flex items-center space-x-4">
          <button
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className="lg:hidden p-2 hover:bg-gray-100 rounded-lg transition-colors"
          >
            <Bars3Icon className="w-6 h-6 text-gray-700" />
          </button>
          {sidebarOpen && (
            <div className="flex items-center space-x-3">
              <div className="w-10 h-10 bg-gradient-to-br from-red-600 to-red-800 rounded-xl flex items-center justify-center shadow-lg">
                <SparklesIcon className="w-6 h-6 text-white" />
              </div>
              <h1 className="text-2xl font-bold bg-gradient-to-r from-red-600 to-red-800 bg-clip-text text-transparent">
                Cognify AI
              </h1>
            </div>
          )}
        </div>
      </nav>

      <Sidebar
        sidebarOpen={sidebarOpen}
        setSidebarOpen={setSidebarOpen}
        onNavigate={onNavigate}
        currentPage="pro"
      />

      <main className={`transition-all duration-300 p-6 lg:p-8 ${sidebarOpen ? "lg:ml-64" : "lg:ml-16"}`}>
        <div className="max-w-6xl mx-auto">
          {/* Hero */}
          <section className="text-center mb-12">
            <span className="inline-flex items-center gap-2 rounded-full bg-red-100 px-4 py-1.5 text-sm font-semibold text-red-700 mb-4">
              <SparklesIcon className="w-4 h-4" /> Cognify Pro
            </span>
            <h1 className="text-4xl md:text-5xl font-bold text-gray-800 mb-4">
              Learn faster with <span className="bg-gradient-to-r from-red-600 to-red-800 bg-clip-text text-transparent">Pro</span>
            </h1>
            <p className="text-gray-600 text-lg max-w-2xl mx-auto">
              Remove the limits and get the full power of your AI study partner:
              unlimited chats, tests and uploads, plus deeper insights into how you learn.
            </p>
          </section>

          {/* Billing toggle */}
          <div className="flex justify-center mb-8">
            <div className="inline-flex rounded-full bg-white p-1 shadow border border-gray-100">
              {["monthly", "yearly"].map((key) => (
                <button
                  key={key}
                  onClick={() => setBilling(key)}
                  className={`px-5 py-2 rounded-full text-sm font-semibold transition-colors ${
                    billing === key ? "bg-red-600 text-white shadow" : "text-gray-600 hover:text-gray-900"
                  }`}
                >
                  {key === "monthly" ? "Monthly" : "Yearly"}
                  {key === "yearly" && (
                    <span className={`ml-2 text-xs ${billing === key ? "text-red-100" : "text-green-600"}`}>-30%</span>
                  )}
                </button>
              ))}
            </div>
          </div>

          {/* Plan cards */}
          <section className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-16 max-w-4xl mx-auto">
            {/* Free */}
            <div className="bg-white rounded-3xl p-8 border border-gray-100 shadow-lg flex flex-col">
              <h2 className="text-xl font-bold text-gray-800">Free</h2>
              <p className="text-gray-500 text-sm mb-6">Everything you need to get started</p>
              <p className="mb-6">
                <span className="text-4xl font-bold text-gray-800">৳0</span>
                <span className="text-gray-500"> forever</span>
              </p>
              <ul className="space-y-3 text-gray-700 text-sm mb-8">
                {["20 AI chat messages a day", "5 document uploads", "3 practice tests a week", "Notes and history"].map((f) => (
                  <li key={f} className="flex items-start gap-2">
                    <CheckIcon className="w-5 h-5 text-gray-400 flex-shrink-0" /> {f}
                  </li>
                ))}
              </ul>
              <button disabled className="mt-auto w-full rounded-xl border border-gray-200 py-3 font-semibold text-gray-500 cursor-default">
                Your current plan
              </button>
            </div>

            {/* Pro */}
            <div className="relative bg-gradient-to-br from-red-600 to-red-800 rounded-3xl p-8 shadow-2xl shadow-red-600/30 text-white flex flex-col">
              <span className="absolute -top-3 right-6 rounded-full bg-yellow-400 px-3 py-1 text-xs font-extrabold text-gray-900 shadow">
                MOST POPULAR
              </span>
              <h2 className="text-xl font-bold">Pro</h2>
              <p className="text-red-100 text-sm mb-6">For serious learners who want more</p>
              <p className="mb-1">
                <span className="text-4xl font-bold">{price.amount}</span>
                <span className="text-red-100">{price.period}</span>
              </p>
              <p className="text-red-100 text-xs mb-6">{price.note}</p>
              <ul className="space-y-3 text-sm mb-8">
                {["Unlimited AI chat", "Unlimited document uploads (up to 100 MB)", "Unlimited practice tests", "Advanced analytics and study-pattern reports", "Priority speed and support"].map((f) => (
                  <li key={f} className="flex items-start gap-2">
                    <CheckIcon className="w-5 h-5 text-yellow-300 flex-shrink-0" /> {f}
                  </li>
                ))}
              </ul>
              <button
                onClick={() => setUpgradeClicked(true)}
                className="mt-auto w-full rounded-xl bg-white py-3 font-bold text-red-700 shadow-lg transition-transform hover:scale-[1.02] focus:outline-none focus-visible:ring-4 focus-visible:ring-yellow-300"
              >
                Upgrade to Pro
              </button>
              {upgradeClicked && (
                <p role="status" className="mt-3 text-center text-sm text-red-50">
                  Checkout is coming soon. Thanks for your interest! 🎉
                </p>
              )}
            </div>
          </section>

          {/* Highlights */}
          <section className="mb-16">
            <h2 className="text-2xl font-bold text-gray-800 text-center mb-2">What you get with Pro</h2>
            <p className="text-gray-500 text-center mb-8">Every tool in Cognify, without the limits.</p>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
              {HIGHLIGHTS.map(({ icon: Icon, title, text, color }) => (
                <div key={title} className="bg-white rounded-2xl p-6 border border-gray-100 shadow transition-all duration-300 hover:-translate-y-1 hover:shadow-xl">
                  <div className={`w-12 h-12 mb-4 rounded-xl bg-gradient-to-br ${color} flex items-center justify-center shadow`}>
                    <Icon className="w-6 h-6 text-white" />
                  </div>
                  <h3 className="font-bold text-gray-800 mb-1">{title}</h3>
                  <p className="text-sm text-gray-600 leading-relaxed">{text}</p>
                </div>
              ))}
            </div>
          </section>

          {/* Comparison table */}
          <section className="mb-16">
            <h2 className="text-2xl font-bold text-gray-800 text-center mb-8">Free vs Pro</h2>
            <div className="overflow-x-auto bg-white rounded-2xl border border-gray-100 shadow">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-100 text-gray-500">
                    <th className="text-left font-semibold px-6 py-4">Feature</th>
                    <th className="font-semibold px-6 py-4 text-center">Free</th>
                    <th className="font-semibold px-6 py-4 text-center text-red-600">Pro</th>
                  </tr>
                </thead>
                <tbody>
                  {COMPARISON.map(([feature, free, pro]) => (
                    <tr key={feature} className="border-b border-gray-50 last:border-0">
                      <td className="px-6 py-3 text-gray-700">{feature}</td>
                      <td className="px-6 py-3 text-center text-gray-600"><Cell value={free} /></td>
                      <td className="px-6 py-3 text-center font-semibold text-gray-800 bg-red-50/50"><Cell value={pro} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* FAQ */}
          <section className="mb-12 max-w-3xl mx-auto">
            <h2 className="text-2xl font-bold text-gray-800 text-center mb-8">Questions</h2>
            <div className="space-y-3">
              {FAQS.map(([q, a], i) => (
                <div key={q} className="bg-white rounded-2xl border border-gray-100 shadow-sm">
                  <button
                    onClick={() => setOpenFaq(openFaq === i ? -1 : i)}
                    aria-expanded={openFaq === i}
                    className="w-full flex items-center justify-between px-6 py-4 text-left font-semibold text-gray-800"
                  >
                    {q}
                    <ChevronDownIcon className={`w-5 h-5 text-gray-400 transition-transform ${openFaq === i ? "rotate-180" : ""}`} />
                  </button>
                  {openFaq === i && <p className="px-6 pb-4 text-sm text-gray-600">{a}</p>}
                </div>
              ))}
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}

export default ProPlan;

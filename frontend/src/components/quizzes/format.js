// Shared helpers for the teacher quiz pages (MIM — FR-QZ).

export const MIN_OPTIONS = 2;
export const MAX_OPTIONS = 6;
export const DIFFICULTIES = [
  { id: "easy", label: "Easy" },
  { id: "medium", label: "Medium" },
  { id: "hard", label: "Hard" },
];

export const DIFFICULTY_STYLES = {
  easy: "bg-green-100 text-green-800",
  medium: "bg-yellow-100 text-yellow-800",
  hard: "bg-red-100 text-red-800",
};

export const WINDOW_STYLES = {
  draft: { label: "Draft", className: "bg-gray-100 text-gray-700" },
  upcoming: { label: "Upcoming", className: "bg-blue-100 text-blue-700" },
  open: { label: "Open", className: "bg-green-100 text-green-800" },
  closed: { label: "Closed", className: "bg-gray-200 text-gray-700" },
};

export const formatDateTime = (iso) =>
  iso
    ? new Date(iso).toLocaleString("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })
    : "—";

// <input type="datetime-local"> works in local time without a zone.
export const toLocalInput = (date) => {
  const d = new Date(date);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};

export const fromLocalInput = (value) => new Date(value).toISOString();

export const emptyQuestion = () => ({
  text: "",
  options: ["", "", "", ""],
  correct_index: 0,
  topic: "",
  difficulty: "medium",
  explanation: "",
});

// Returns an error message for the first invalid question, or null (mirrors the backend rules).
export const checkQuestions = (questions) => {
  for (let i = 0; i < questions.length; i += 1) {
    const q = questions[i];
    const n = i + 1;
    if (!q.text.trim()) return `Question ${n}: write the question`;
    if (!q.topic.trim()) return `Question ${n}: add a topic`;
    const options = q.options.map((o) => o.trim());
    if (options.length < MIN_OPTIONS || options.length > MAX_OPTIONS) {
      return `Question ${n}: needs ${MIN_OPTIONS}–${MAX_OPTIONS} options`;
    }
    if (options.some((o) => !o)) return `Question ${n}: fill in or remove empty options`;
    if (new Set(options.map((o) => o.toLowerCase())).size !== options.length) {
      return `Question ${n}: options must be different`;
    }
    if (q.correct_index < 0 || q.correct_index >= options.length) {
      return `Question ${n}: mark the correct option`;
    }
  }
  return null;
};

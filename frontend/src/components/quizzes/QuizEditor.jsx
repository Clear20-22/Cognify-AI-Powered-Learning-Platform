import React, { useEffect, useState } from "react";
import { PlusIcon, TrashIcon } from "@heroicons/react/24/outline";
import { apiService } from "../../services/apiService";
import { DIFFICULTIES, MAX_OPTIONS, MIN_OPTIONS, checkQuestions, emptyQuestion } from "./format";

// Teacher: create or edit a quiz (FR-QZ-01 MCQ, FR-QZ-02 topic + difficulty,
// FR-QZ-05 shuffling, FR-QZ-07 max attempts). Once students have attempted the quiz,
// only the title, description and max attempts can change.
function QuizEditor({ quiz, courseId = "", onSaved, onCancel }) {
  const locked = Boolean(quiz?.attempt_count);
  const [courses, setCourses] = useState([]);
  const [form, setForm] = useState(() => ({
    course_id: quiz?.course_id || courseId,
    title: quiz?.title || "",
    description: quiz?.description || "",
    duration_minutes: quiz?.duration_minutes || 30,
    max_attempts: quiz?.max_attempts || 1,
    shuffle_questions: quiz?.shuffle_questions ?? true,
    shuffle_options: quiz?.shuffle_options ?? true,
  }));
  const [questions, setQuestions] = useState(() =>
    quiz?.questions?.length
      ? quiz.questions.map(({ text, options, correct_index, topic, difficulty, explanation }) => ({
          text, options: [...options], correct_index, topic, difficulty, explanation: explanation || "",
        }))
      : [emptyQuestion()]
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (quiz) return;
    apiService
      .listCourses("", true)
      .then((data) => {
        const owned = data.courses || [];
        setCourses(owned);
        setForm((f) => (f.course_id || !owned.length ? f : { ...f, course_id: owned[0].id }));
      })
      .catch((err) => setError(err.message));
  }, [quiz]);

  const setField = (name, value) => setForm((f) => ({ ...f, [name]: value }));
  const setQuestion = (index, changes) =>
    setQuestions((qs) => qs.map((q, i) => (i === index ? { ...q, ...changes } : q)));
  const setOption = (qIndex, oIndex, value) =>
    setQuestions((qs) =>
      qs.map((q, i) =>
        i === qIndex ? { ...q, options: q.options.map((o, j) => (j === oIndex ? value : o)) } : q
      )
    );
  const addOption = (qIndex) =>
    setQuestions((qs) => qs.map((q, i) => (i === qIndex ? { ...q, options: [...q.options, ""] } : q)));
  const removeOption = (qIndex, oIndex) =>
    setQuestions((qs) =>
      qs.map((q, i) => {
        if (i !== qIndex) return q;
        const options = q.options.filter((_, j) => j !== oIndex);
        let correct = q.correct_index;
        if (oIndex === correct) correct = 0;
        else if (oIndex < correct) correct -= 1;
        return { ...q, options, correct_index: correct };
      })
    );

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!form.title.trim()) return setError("Give the quiz a title");
    if (!quiz && !form.course_id) return setError("Choose a course");
    if (!locked) {
      const problem = checkQuestions(questions);
      if (problem) return setError(problem);
    }
    setSaving(true);
    setError(null);
    try {
      const cleanQuestions = questions.map((q) => ({
        ...q,
        text: q.text.trim(),
        topic: q.topic.trim(),
        options: q.options.map((o) => o.trim()),
        explanation: q.explanation.trim(),
      }));
      const common = {
        title: form.title.trim(),
        description: form.description.trim(),
        max_attempts: Number(form.max_attempts),
      };
      const saved = quiz
        ? await apiService.updateQuiz(
            quiz.id,
            locked
              ? common
              : {
                  ...common,
                  duration_minutes: Number(form.duration_minutes),
                  shuffle_questions: form.shuffle_questions,
                  shuffle_options: form.shuffle_options,
                  questions: cleanQuestions,
                }
          )
        : await apiService.createQuiz({
            ...common,
            course_id: form.course_id,
            duration_minutes: Number(form.duration_minutes),
            shuffle_questions: form.shuffle_questions,
            shuffle_options: form.shuffle_options,
            questions: cleanQuestions,
          });
      onSaved(saved);
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  };

  const inputClass =
    "w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-red-500 disabled:bg-gray-100";

  return (
    <form onSubmit={handleSubmit} className="max-w-4xl space-y-6">
      <div>
        <button type="button" onClick={onCancel} className="text-sm font-medium text-red-700 hover:text-red-800">
          ← Back
        </button>
        <h2 className="text-3xl font-bold text-gray-900 mt-2">{quiz ? "Edit quiz" : "New quiz"}</h2>
        {locked && (
          <p className="mt-2 p-3 bg-yellow-50 border border-yellow-200 rounded-lg text-sm text-yellow-800">
            Students have already taken this quiz, so its questions and timing are locked.
            You can still change the title, description and max attempts.
          </p>
        )}
      </div>

      <section className="bg-white rounded-xl border border-gray-200 p-6 space-y-4">
        {!quiz && (
          <div>
            <label htmlFor="quiz-course" className="block text-sm font-medium text-gray-700 mb-1">Course</label>
            {courses.length === 0 ? (
              <p className="text-sm text-gray-600">
                You have no courses yet. Create a course first, then add quizzes to it.
              </p>
            ) : (
              <select id="quiz-course" className={inputClass} value={form.course_id}
                onChange={(e) => setField("course_id", e.target.value)}>
                {courses.map((c) => (
                  <option key={c.id} value={c.id}>{c.code} — {c.title}</option>
                ))}
              </select>
            )}
          </div>
        )}
        <div>
          <label htmlFor="quiz-title" className="block text-sm font-medium text-gray-700 mb-1">Title</label>
          <input id="quiz-title" className={inputClass} value={form.title} maxLength={150} required
            onChange={(e) => setField("title", e.target.value)} />
        </div>
        <div>
          <label htmlFor="quiz-description" className="block text-sm font-medium text-gray-700 mb-1">
            Instructions (optional)
          </label>
          <textarea id="quiz-description" className={inputClass} rows={2} maxLength={2000}
            value={form.description} onChange={(e) => setField("description", e.target.value)} />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label htmlFor="quiz-duration" className="block text-sm font-medium text-gray-700 mb-1">
              Time limit (minutes)
            </label>
            <input id="quiz-duration" type="number" min={1} max={300} className={inputClass}
              disabled={locked} value={form.duration_minutes}
              onChange={(e) => setField("duration_minutes", e.target.value)} />
          </div>
          <div>
            <label htmlFor="quiz-attempts" className="block text-sm font-medium text-gray-700 mb-1">
              Attempts allowed per student
            </label>
            <input id="quiz-attempts" type="number" min={1} max={20} className={inputClass}
              value={form.max_attempts} onChange={(e) => setField("max_attempts", e.target.value)} />
          </div>
        </div>
        <div className="flex flex-wrap gap-6">
          <label className="inline-flex items-center gap-2 text-sm text-gray-700">
            <input type="checkbox" disabled={locked} checked={form.shuffle_questions}
              onChange={(e) => setField("shuffle_questions", e.target.checked)} />
            Shuffle question order for each student
          </label>
          <label className="inline-flex items-center gap-2 text-sm text-gray-700">
            <input type="checkbox" disabled={locked} checked={form.shuffle_options}
              onChange={(e) => setField("shuffle_options", e.target.checked)} />
            Shuffle option order
          </label>
        </div>
      </section>

      {!locked && (
        <section className="space-y-4">
          <h3 className="text-xl font-bold text-gray-900">Questions ({questions.length})</h3>
          {questions.map((q, qIndex) => (
            <fieldset key={qIndex} className="bg-white rounded-xl border border-gray-200 p-6 space-y-4">
              <div className="flex items-start justify-between gap-4">
                <legend className="font-semibold text-gray-900">Question {qIndex + 1}</legend>
                {questions.length > 1 && (
                  <button type="button" aria-label={`Remove question ${qIndex + 1}`}
                    onClick={() => setQuestions((qs) => qs.filter((_, i) => i !== qIndex))}
                    className="p-1 text-gray-500 hover:text-red-600">
                    <TrashIcon className="w-5 h-5" />
                  </button>
                )}
              </div>
              <textarea aria-label={`Question ${qIndex + 1} text`} className={inputClass} rows={2}
                placeholder="Write the question" value={q.text} maxLength={2000}
                onChange={(e) => setQuestion(qIndex, { text: e.target.value })} />

              <div className="space-y-2">
                <p className="text-sm text-gray-600">Options — select the correct one</p>
                {q.options.map((option, oIndex) => (
                  <div key={oIndex} className="flex items-center gap-2">
                    <input type="radio" name={`correct-${qIndex}`} checked={q.correct_index === oIndex}
                      aria-label={`Option ${oIndex + 1} is correct`}
                      onChange={() => setQuestion(qIndex, { correct_index: oIndex })} />
                    <input className={inputClass} value={option} maxLength={500}
                      aria-label={`Question ${qIndex + 1} option ${oIndex + 1}`}
                      placeholder={`Option ${oIndex + 1}`}
                      onChange={(e) => setOption(qIndex, oIndex, e.target.value)} />
                    {q.options.length > MIN_OPTIONS && (
                      <button type="button" aria-label={`Remove option ${oIndex + 1}`}
                        onClick={() => removeOption(qIndex, oIndex)}
                        className="p-1 text-gray-400 hover:text-red-600">
                        <TrashIcon className="w-4 h-4" />
                      </button>
                    )}
                  </div>
                ))}
                {q.options.length < MAX_OPTIONS && (
                  <button type="button" onClick={() => addOption(qIndex)}
                    className="text-sm font-medium text-red-700 hover:text-red-800">
                    + Add option
                  </button>
                )}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label htmlFor={`topic-${qIndex}`} className="block text-sm font-medium text-gray-700 mb-1">Topic</label>
                  <input id={`topic-${qIndex}`} className={inputClass} value={q.topic} maxLength={80}
                    placeholder="e.g. Sorting" list="quiz-topics"
                    onChange={(e) => setQuestion(qIndex, { topic: e.target.value })} />
                </div>
                <div>
                  <label htmlFor={`difficulty-${qIndex}`} className="block text-sm font-medium text-gray-700 mb-1">Difficulty</label>
                  <select id={`difficulty-${qIndex}`} className={inputClass} value={q.difficulty}
                    onChange={(e) => setQuestion(qIndex, { difficulty: e.target.value })}>
                    {DIFFICULTIES.map((d) => <option key={d.id} value={d.id}>{d.label}</option>)}
                  </select>
                </div>
              </div>
              <div>
                <label htmlFor={`explanation-${qIndex}`} className="block text-sm font-medium text-gray-700 mb-1">
                  Explanation shown after the quiz closes (optional)
                </label>
                <textarea id={`explanation-${qIndex}`} className={inputClass} rows={2} maxLength={2000}
                  value={q.explanation} onChange={(e) => setQuestion(qIndex, { explanation: e.target.value })} />
              </div>
            </fieldset>
          ))}
          {/* Suggest topics already used in this quiz */}
          <datalist id="quiz-topics">
            {[...new Set(questions.map((q) => q.topic.trim()).filter(Boolean))].map((t) => (
              <option key={t} value={t} />
            ))}
          </datalist>
          <button type="button" onClick={() => setQuestions((qs) => [...qs, emptyQuestion()])}
            className="inline-flex items-center gap-2 px-4 py-2 border border-gray-300 rounded-xl font-medium text-gray-700 hover:bg-gray-50">
            <PlusIcon className="w-5 h-5" /> Add question
          </button>
        </section>
      )}

      {error && (
        <div role="alert" className="p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-700">{error}</div>
      )}
      <div className="flex gap-3">
        <button type="submit" disabled={saving}
          className="px-5 py-3 bg-red-600 text-white rounded-xl font-semibold hover:bg-red-700 disabled:opacity-60">
          {saving ? "Saving…" : quiz ? "Save changes" : "Save as draft"}
        </button>
        <button type="button" onClick={onCancel}
          className="px-5 py-3 border border-gray-300 rounded-xl font-medium text-gray-700 hover:bg-gray-50">
          Cancel
        </button>
      </div>
    </form>
  );
}

export default QuizEditor;

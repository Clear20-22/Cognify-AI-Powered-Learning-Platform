import React, { useEffect, useState } from "react";
import { apiService } from "../../services/apiService";

const barColor = (accuracy) =>
  accuracy >= 80 ? "bg-green-500" : accuracy >= 60 ? "bg-yellow-500" : "bg-red-500";

// FR-ANL-03 topic-wise accuracy and FR-ANL-04 weak areas, from the student's course quizzes
// and practice tests. Shown on the Performance page; hidden for demo sessions.
function TopicAccuracy() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [showAll, setShowAll] = useState(false);

  useEffect(() => {
    if (apiService.isDemoSession()) return;
    apiService.getTopicAnalytics().then(setData).catch((err) => setError(err.message));
  }, []);

  if (apiService.isDemoSession()) return null;
  if (error) {
    return (
      <div role="alert" className="bg-white rounded-xl p-6 shadow-md border border-gray-100 text-sm text-red-700">
        Could not load topic accuracy: {error}
      </div>
    );
  }
  if (!data) return null;

  const topics = showAll ? data.topics : data.topics.slice(0, 8);
  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      <section className="lg:col-span-2 bg-white rounded-xl p-6 shadow-md border border-gray-100">
        <h3 className="text-lg font-bold text-gray-800 mb-1">Accuracy by topic</h3>
        <p className="text-sm text-gray-500 mb-4">
          {data.total_answers} answers from course quizzes and practice tests
        </p>
        {data.topics.length === 0 ? (
          <p className="text-sm text-gray-500">Take a quiz or practice test to see your accuracy per topic.</p>
        ) : (
          <>
            <ul className="space-y-3">
              {topics.map((t) => (
                <li key={t.topic}>
                  <div className="flex justify-between text-sm mb-1">
                    <span className="font-medium text-gray-800">{t.topic}</span>
                    <span className="text-gray-700">{t.accuracy}% · {t.correct}/{t.total}</span>
                  </div>
                  <div className="h-2 bg-gray-100 rounded-full overflow-hidden" role="progressbar"
                    aria-label={`${t.topic} accuracy`} aria-valuenow={t.accuracy} aria-valuemin={0} aria-valuemax={100}>
                    <div className={`h-full ${barColor(t.accuracy)}`} style={{ width: `${t.accuracy}%` }} />
                  </div>
                </li>
              ))}
            </ul>
            {data.topics.length > 8 && (
              <button type="button" onClick={() => setShowAll(!showAll)}
                className="w-full mt-3 px-4 py-2 text-red-600 hover:bg-red-50 rounded-lg text-sm font-medium">
                {showAll ? "Show less" : `View all (${data.topics.length})`}
              </button>
            )}
          </>
        )}
      </section>

      <section className="bg-white rounded-xl p-6 shadow-md border border-gray-100">
        <h3 className="text-lg font-bold text-gray-800 mb-1">Weak areas</h3>
        <p className="text-xs text-gray-500 mb-4">
          Topics under {data.weak_threshold_percent}% accuracy with at least {data.weak_min_answers} answers
        </p>
        {data.weak_areas.length === 0 ? (
          <p className="text-sm text-gray-500">
            No weak areas right now. Keep practising — a topic needs {data.weak_min_answers} answers before it is judged.
          </p>
        ) : (
          <ul className="space-y-2">
            {data.weak_areas.map((t) => (
              <li key={t.topic} className="flex justify-between items-center p-3 bg-red-50 rounded-lg">
                <span className="text-sm font-medium text-gray-800">{t.topic}</span>
                <span className="text-sm font-bold text-red-700">{t.accuracy}%</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

export default TopicAccuracy;

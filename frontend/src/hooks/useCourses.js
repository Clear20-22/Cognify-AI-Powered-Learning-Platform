import { useState } from "react";
import { apiService } from "../services/apiService";

export function useCourses() {
  const [courses, setCourses] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const loadCourses = async (query = "", owned = false) => {
    setLoading(true);
    setError("");
    try {
      const data = await apiService.listCourses(query, owned);
      setCourses(data.courses || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return { courses, loading, error, loadCourses, setCourses };
}

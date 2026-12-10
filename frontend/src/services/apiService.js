// DTO Adapters (Adapter Pattern) for API normalization
export const adaptExamData = (rawExam) => {
  if (!rawExam) return null;
  return {
    id: rawExam.id || rawExam._id || rawExam.exam_id,
    topic: rawExam.topic || 'General Topic',
    difficulty: rawExam.difficulty || 'intermediate',
    numQuestions: rawExam.num_questions || (rawExam.questions ? rawExam.questions.length : 0),
    questions: (rawExam.questions || []).map((q, idx) => ({
      index: q.index !== undefined ? q.index : idx,
      question: q.question || '',
      options: q.options || [],
      correct: q.correct || null
    })),
    score: rawExam.score || null,
    submitted: !!rawExam.submitted,
    createdAt: rawExam.created_at || new Date().toISOString()
  };
};

export const adaptDocumentData = (rawDoc) => {
  if (!rawDoc) return null;
  return {
    id: rawDoc.id || rawDoc._id,
    filename: rawDoc.filename || rawDoc.name || 'Untitled Document',
    fileType: rawDoc.file_type || rawDoc.type || 'pdf',
    charCount: rawDoc.char_count || 0,
    uploadedAt: rawDoc.uploaded_at || rawDoc.created_at || new Date().toISOString()
  };
};

// Simple API service for backend communication
class ApiService {
  constructor() {
    this.baseURL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
    this.refreshPromise = null;
  }

  async refreshAccessToken() {
    if (!this.refreshPromise) {
      this.refreshPromise = fetch(`${this.baseURL}/api/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
      }).then(async (response) => {
        if (!response.ok) return null;
        const data = await response.json();
        localStorage.setItem('access_token', data.access_token);
        return data.access_token;
      }).finally(() => {
        this.refreshPromise = null;
      });
    }
    return this.refreshPromise;
  }

  async authenticatedFetch(url, options = {}) {
    const headers = { ...(options.headers || {}) };
    const token = localStorage.getItem('access_token');
    if (token && token !== 'demo-token') {
      headers.Authorization = `Bearer ${token}`;
    }
    let response = await fetch(url, { ...options, headers, credentials: 'include' });
    if (response.status !== 401) return response;

    const newToken = await this.refreshAccessToken();
    if (!newToken) return response;
    headers.Authorization = `Bearer ${newToken}`;
    return fetch(url, { ...options, headers, credentials: 'include' });
  }

  async sendMessage(message, userId, context = null, chatId = null) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/chat`, {
        method: 'POST',
        headers: this.authHeaders('Sign in to use the AI chat'),
        body: JSON.stringify({
          message,
          user_id: userId,
          context: context,
          chat_id: chatId
        })
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      return data;
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to get AI response: ${error.message}`);
    }
  }

  async healthCheck() {
    try {
      const response = await fetch(`${this.baseURL}/health`);
      return response.ok;
    } catch (error) {
      console.error('Health check failed:', error);
      return false;
    }
  }

  // Chat API methods
  async generateChat(userId, subject, difficulty = 'intermediate') {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/chats/generate?user_id=${userId}&subject=${encodeURIComponent(subject)}&difficulty=${difficulty}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to generate chat: ${error.message}`);
    }
  }

  async getChat(chatId) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/chats/${chatId}`, {
        method: 'GET',
        headers: this.authHeaders('Sign in to view your chats')
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to get chat: ${error.message}`);
    }
  }

  async getUserChats(userId) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/users/${userId}/chats`, {
        method: 'GET',
        headers: this.authHeaders('Sign in to view your chats')
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to get user chats: ${error.message}`);
    }
  }

  // Exam API methods
  async generateExamFromChat(chatId, userId, numQuestions = 5) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/exams/generate-from-chat/${chatId}?user_id=${userId}&num_questions=${numQuestions}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to generate exam from chat: ${error.message}`);
    }
  }

  async generateExamByTopic(userId, subject, topic = null, difficulty = 'intermediate', numQuestions = 5, chatId = null) {
    try {
      const params = new URLSearchParams({
        user_id: userId,
        subject: subject,
        difficulty: difficulty,
        num_questions: numQuestions
      });
      
      if (topic) params.append('topic', topic);
      if (chatId) params.append('chat_id', chatId);

      const response = await this.authenticatedFetch(`${this.baseURL}/api/exams/generate-by-topic?${params}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to generate exam by topic: ${error.message}`);
    }
  }

  async getExam(examId) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/exams/${examId}`, {
        method: 'GET',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to get exam: ${error.message}`);
    }
  }

  async getUserExams(userId, status = null) {
    try {
      let url = `${this.baseURL}/api/exams/users/${userId}`;
      if (status) {
        url += `?status=${status}`;
      }

      const response = await this.authenticatedFetch(url, {
        method: 'GET',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (!response.ok) {
        // Return empty array if endpoint doesn't exist yet
        if (response.status === 404) {
          return { exams: [] };
        }
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      // Return empty array instead of throwing
      return { exams: [] };
    }
  }

  async getChatExams(chatId) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/exams/chat/${chatId}`, {
        method: 'GET',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to get chat exams: ${error.message}`);
    }
  }

  async createExam(examData) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/exams/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(examData)
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to create exam: ${error.message}`);
    }
  }

  async submitAnswer(examId, questionId, answer) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/exams/${examId}/submit-answer`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          exam_id: examId,
          question_id: questionId,
          answer: answer
        })
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to submit answer: ${error.message}`);
    }
  }

  async submitExam(data) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/exams/submit`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify(data)
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to submit exam: ${error.message}`);
    }
  }

  async saveExamProgress(examId, answers) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/exams/progress`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          exam_id: examId,
          answers: answers
        })
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to save progress: ${error.message}`);
    }
  }

  async completeExam(examId) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/exams/${examId}/complete`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to complete exam: ${error.message}`);
    }
  }

  async deleteExam(examId) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/exams/${examId}`, {
        method: 'DELETE',
        headers: {
          'Content-Type': 'application/json'
        }
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      // DELETE may return 204 No Content or a success response
      if (response.status === 204) {
        return { success: true };
      }
      
      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to delete exam: ${error.message}`);
    }
  }

  // Notes API methods
  // Notes are private to their owner (FR-NOTE-04), so every call sends the user's token.
  // A demo session has no account on the server, so it has no notes.
  notesHeaders() {
    return this.authHeaders('Sign in to save and view notes');
  }

  // Headers for endpoints that require a signed-in account
  authHeaders(demoMessage = 'Please sign in to continue') {
    const token = localStorage.getItem('access_token');
    if (!token || token === 'demo-token') {
      throw new Error(demoMessage);
    }
    return {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`
    };
  }

  isDemoSession() {
    const token = localStorage.getItem('access_token');
    return !token || token === 'demo-token';
  }

  async saveNote(userId, content, chatId = null, pdfName = null, tags = [], topic = null) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/notes`, {
        method: 'POST',
        headers: this.notesHeaders(),
        body: JSON.stringify({
          content: content,
          chat_id: chatId,
          pdf_name: pdfName,
          tags: tags,
          topic: topic
        })
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to save note: ${error.message}`);
    }
  }

  async getNote(noteId) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/notes/${noteId}`, {
        method: 'GET',
        headers: this.notesHeaders()
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to get note: ${error.message}`);
    }
  }

  async getUserNotes(userId, limit = 100) {
    if (this.isDemoSession()) {
      return { user_id: userId, total: 0, notes: [] };
    }
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/notes/users/${userId}/notes?limit=${limit}`, {
        method: 'GET',
        headers: this.notesHeaders()
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to get user notes: ${error.message}`);
    }
  }

  async updateNote(noteId, updates) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/notes/${noteId}`, {
        method: 'PATCH',
        headers: this.notesHeaders(),
        body: JSON.stringify(updates)
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to update note: ${error.message}`);
    }
  }

  async deleteNote(noteId) {
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/notes/${noteId}`, {
        method: 'DELETE',
        headers: this.notesHeaders()
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      // DELETE returns 204 No Content, so don't try to parse JSON
      return { success: true };
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to delete note: ${error.message}`);
    }
  }

  // Admin API methods (FR-AUTH-09) — the backend allows these for admins only
  async adminRequest(path, options = {}) {
    const response = await this.authenticatedFetch(`${this.baseURL}/api/users${path}`, {
      ...options,
      headers: this.authHeaders()
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      if (response.status === 401) this.invalidateSession();
      const detail = typeof data.detail === 'string' ? data.detail : `HTTP error! status: ${response.status}`;
      throw new Error(detail);
    }
    return data;
  }

  async listUsers(limit = 500) {
    return this.adminRequest(`?limit=${limit}`);
  }

  async setUserStatus(userId, isActive) {
    return this.adminRequest(`/${userId}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ is_active: isActive })
    });
  }

  async setUserRole(userId, role) {
    return this.adminRequest(`/${userId}/role`, {
      method: 'PATCH',
      body: JSON.stringify({ role })
    });
  }

  // Akram: approve or decline a pending teacher sign-up (A4)
  async decideTeacherRequest(userId, approve) {
    return this.adminRequest(`/${userId}/teacher-request`, {
      method: 'PATCH',
      body: JSON.stringify({ approve })
    });
  }

  async listInstitutionDepartments() {
    return this.adminRequest('/institution/departments');
  }

  async addInstitutionDepartment(name) {
    return this.adminRequest('/institution/departments', {
      method: 'POST',
      body: JSON.stringify({ name })
    });
  }

  async removeInstitutionDepartment(name) {
    return this.adminRequest(`/institution/departments/${encodeURIComponent(name)}`, {
      method: 'DELETE'
    });
  }

  async assignUserDepartment(userId, department) {
    return this.adminRequest(`/institution/users/${userId}/department`, {
      method: 'PATCH',
      body: JSON.stringify({ department })
    });
  }

  async getInstitutionReport() {
    return this.adminRequest('/institution/report');
  }

  async importInstitutionStudents(file) {
    const form = new FormData();
    form.append('file', file);
    const headers = this.authHeaders('Sign in as an admin to import students');
    delete headers['Content-Type'];
    const response = await this.authenticatedFetch(`${this.baseURL}/api/users/institution/students/import`, {
      method: 'POST',
      headers,
      body: form
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not import students');
    }
    return data;
  }

  invalidateSession() {
    window.dispatchEvent(new Event('cognify:session-expired'));
  }

  async classroomRequest(path, { method = 'GET', body } = {}) {
    const response = await this.authenticatedFetch(`${this.baseURL}/api/classrooms${path}`, {
      method,
      headers: this.authHeaders('Sign in to use classrooms'),
      body: body && JSON.stringify(body)
    });
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      if (response.status === 401) {
        this.invalidateSession();
        throw new Error('Your session expired. Please sign in again.');
      }
      const detail = data && (typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg);
      throw new Error(detail || `HTTP error! status: ${response.status}`);
    }
    return data;
  }

  async listClassrooms() {
    return this.classroomRequest('');
  }

  async createClassroom(fields) {
    return this.classroomRequest('', { method: 'POST', body: fields });
  }

  async joinClassroom(joinCode) {
    return this.classroomRequest('/join', { method: 'POST', body: { join_code: joinCode } });
  }

  async listClassroomAnnouncements(classroomId) {
    return this.classroomRequest(`/${encodeURIComponent(classroomId)}/announcements`);
  }

  async listClassroomPeople(classroomId) {
    return this.classroomRequest(`/${encodeURIComponent(classroomId)}/people`);
  }

  // ---- Unread-badge read state on the server (MIM — M5) ----
  async readStateRequest(path, { method = 'GET', body } = {}) {
    const response = await fetch(`${this.baseURL}/api/read-state${path}`, {
      method,
      headers: this.authHeaders('Sign in to sync unread badges'),
      body: body && JSON.stringify(body)
    });
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      const detail = data && (typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg);
      throw new Error(detail || `HTTP error! status: ${response.status}`);
    }
    return data;
  }

  async getReadState() {
    return this.readStateRequest('');
  }

  async addUnreadChatReply(chatId) {
    return this.readStateRequest(`/chats/${encodeURIComponent(chatId)}/unread`, { method: 'POST' });
  }

  async markChatSeen(chatId) {
    return this.readStateRequest(`/chats/${encodeURIComponent(chatId)}`, { method: 'DELETE' });
  }

  async markAnnouncementsSeen(ids) {
    return this.readStateRequest('/announcements/seen', { method: 'POST', body: { ids } });
  }

  async mergeReadState(chats, announcements) {
    return this.readStateRequest('/merge', { method: 'POST', body: { chats, announcements } });
  }

  async createClassroomAnnouncement(classroomId, fields) {
    return this.classroomRequest(`/${encodeURIComponent(classroomId)}/announcements`, {
      method: 'POST',
      body: fields
    });
  }

  // Teacher quiz API methods (MIM — FR-QZ-01..09, FR-ANL-03/04)
  async quizRequest(path, { method = 'GET', body } = {}) {
    const response = await this.authenticatedFetch(`${this.baseURL}/api/quizzes${path}`, {
      method,
      headers: this.authHeaders('Sign in to use quizzes'),
      body: body && JSON.stringify(body)
    });
    if (response.status === 204) return null;
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      if (response.status === 401) {
        this.invalidateSession();
        throw new Error('Your session expired. Please sign in again.');
      }
      const detail = data && (typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg);
      throw new Error(detail || `HTTP error! status: ${response.status}`);
    }
    return data;
  }

  async listQuizzes(courseId = '') {
    return this.quizRequest(courseId ? `?course_id=${encodeURIComponent(courseId)}` : '');
  }

  async getQuiz(quizId) {
    return this.quizRequest(`/${encodeURIComponent(quizId)}`);
  }

  async createQuiz(fields) {
    return this.quizRequest('', { method: 'POST', body: fields });
  }

  async updateQuiz(quizId, fields) {
    return this.quizRequest(`/${encodeURIComponent(quizId)}`, { method: 'PATCH', body: fields });
  }

  async publishQuiz(quizId, startAt, endAt) {
    return this.quizRequest(`/${encodeURIComponent(quizId)}/publish`, {
      method: 'POST',
      body: { start_at: startAt, end_at: endAt }
    });
  }

  async deleteQuiz(quizId) {
    return this.quizRequest(`/${encodeURIComponent(quizId)}`, { method: 'DELETE' });
  }

  async startQuizAttempt(quizId) {
    return this.quizRequest(`/${encodeURIComponent(quizId)}/attempts`, { method: 'POST' });
  }

  async listQuizAttempts(quizId) {
    return this.quizRequest(`/${encodeURIComponent(quizId)}/attempts`);
  }

  async getQuizAttempt(attemptId) {
    return this.quizRequest(`/attempts/${encodeURIComponent(attemptId)}`);
  }

  async saveQuizAnswers(attemptId, answers) {
    return this.quizRequest(`/attempts/${encodeURIComponent(attemptId)}/answers`, {
      method: 'PUT',
      body: { answers }
    });
  }

  async submitQuizAttempt(attemptId, answers) {
    return this.quizRequest(`/attempts/${encodeURIComponent(attemptId)}/submit`, {
      method: 'POST',
      body: { answers }
    });
  }

  async getTopicAnalytics() {
    return this.quizRequest('/analytics/topics');
  }

  // ---- "Report a wrong question" (MIM — M6) ----
  async questionReportRequest(path, { method = 'GET', body } = {}) {
    const response = await this.authenticatedFetch(`${this.baseURL}/api/question-reports${path}`, {
      method,
      headers: this.authHeaders('Sign in to report a question'),
      body: body && JSON.stringify(body)
    });
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      if (response.status === 401) {
        this.invalidateSession();
        throw new Error('Your session expired. Please sign in again.');
      }
      const detail = data && (typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg);
      throw new Error(detail || `HTTP error! status: ${response.status}`);
    }
    return data;
  }

  // report: { source: 'practice' | 'quiz', source_id, question_id, reason, comment }
  async reportQuestion(report) {
    return this.questionReportRequest('', { method: 'POST', body: report });
  }

  async listQuestionReports(status = '') {
    return this.questionReportRequest(status ? `?status=${encodeURIComponent(status)}` : '');
  }

  async reviewQuestionReport(reportId, status, note = '') {
    return this.questionReportRequest(`/${encodeURIComponent(reportId)}`, {
      method: 'PATCH',
      body: { status, note }
    });
  }

  // Assignment API methods (FR-ASG-01..08)
  // `body` is either a plain object (sent as JSON) or FormData (multipart, for files).
  async assignmentRequest(path, { method = 'GET', body } = {}) {
    const headers = this.authHeaders('Sign in to use assignments');
    if (body instanceof FormData) {
      delete headers['Content-Type']; // the browser sets the multipart boundary
    }
    const response = await this.authenticatedFetch(`${this.baseURL}/api/assignments${path}`, {
      method,
      headers,
      body: body instanceof FormData ? body : body && JSON.stringify(body)
    });
    if (response.status === 204) return null;
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      if (response.status === 401) this.invalidateSession();
      const detail = data && (typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg);
      throw new Error(detail || `HTTP error! status: ${response.status}`);
    }
    return data;
  }

  async listAssignments() {
    return this.assignmentRequest('');
  }

  // Teacher dashboard summary (FR-TDSH-01..03), teachers and admins only
  async getTeacherDashboard() {
    return this.assignmentRequest('/dashboard');
  }

  async createAssignment(fields, files = []) {
    const form = new FormData();
    Object.entries(fields).forEach(([key, value]) => {
      if (value !== undefined && value !== null) form.append(key, value);
    });
    files.forEach((file) => form.append('files', file));
    return this.assignmentRequest('', { method: 'POST', body: form });
  }

  async updateAssignment(assignmentId, updates) {
    return this.assignmentRequest(`/${assignmentId}`, { method: 'PATCH', body: updates });
  }

  async deleteAssignment(assignmentId) {
    return this.assignmentRequest(`/${assignmentId}`, { method: 'DELETE' });
  }

  async submitAssignment(assignmentId, text, file = null) {
    const form = new FormData();
    form.append('text', text || '');
    if (file) form.append('file', file);
    return this.assignmentRequest(`/${assignmentId}/submission`, { method: 'POST', body: form });
  }

  async getMySubmission(assignmentId) {
    return this.assignmentRequest(`/${assignmentId}/submission`);
  }

  async listSubmissions(assignmentId) {
    return this.assignmentRequest(`/${assignmentId}/submissions`);
  }

  async gradeSubmission(assignmentId, submissionId, marks, feedback) {
    return this.assignmentRequest(`/${assignmentId}/submissions/${submissionId}/grade`, {
      method: 'PATCH',
      body: { marks, feedback }
    });
  }

  // Files need the auth token, so they are fetched and saved instead of opened as links
  async downloadAssignmentFile(path, filename) {
    const headers = this.authHeaders('Sign in to download files');
    delete headers['Content-Type'];
    const response = await this.authenticatedFetch(`${this.baseURL}/api/assignments${path}`, { headers });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      if (response.status === 401) this.invalidateSession();
      throw new Error(typeof data.detail === 'string' ? data.detail : 'Download failed');
    }
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  async downloadAttachment(assignmentId, file) {
    return this.downloadAssignmentFile(`/${assignmentId}/attachments/${file.file_id}`, file.filename);
  }

  async downloadSubmissionFile(assignmentId, submission) {
    return this.downloadAssignmentFile(
      `/${assignmentId}/submissions/${submission.id}/file`,
      submission.file.filename
    );
  }

  // Document API methods
  // S3: the upload limit lives in backend config (DOCUMENT_MAX_UPLOAD_MB)
  async getUploadLimitMb() {
    const response = await fetch(`${this.baseURL}/api/documents/upload-limit`);
    if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
    const data = await response.json();
    return data.max_upload_mb;
  }

  async uploadDocument(userId, file) {
    try {
      const formData = new FormData();
      formData.append('file', file);

      const token = localStorage.getItem('access_token');
      const headers = {};
      if (token && token !== 'demo-token') {
        headers['Authorization'] = `Bearer ${token}`;
      }
      
      const response = await this.authenticatedFetch(`${this.baseURL}/api/documents/upload?user_id=${userId}`, {
        method: 'POST',
        headers: headers,
        body: formData
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      return { success: true, document: data };
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to upload document: ${error.message}`);
    }
  }

  async getUserDocuments(userId) {
    try {
      const token = localStorage.getItem('access_token');
      const headers = { 'Content-Type': 'application/json' };
      if (token && token !== 'demo-token') {
        headers['Authorization'] = `Bearer ${token}`;
      }
      
      const response = await this.authenticatedFetch(`${this.baseURL}/api/documents/?user_id=${userId}`, {
        method: 'GET',
        headers: headers
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      return { success: true, documents: data.documents, total: data.total };
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to get documents: ${error.message}`);
    }
  }

  async getDocument(docId, userId) {
    try {
      const token = localStorage.getItem('access_token');
      const headers = { 'Content-Type': 'application/json' };
      if (token && token !== 'demo-token') {
        headers['Authorization'] = `Bearer ${token}`;
      }
      
      const response = await this.authenticatedFetch(`${this.baseURL}/api/documents/${docId}?user_id=${userId}`, {
        method: 'GET',
        headers: headers
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      return { success: true, document: data };
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to get document: ${error.message}`);
    }
  }

  async deleteDocument(docId, userId) {
    try {
      const token = localStorage.getItem('access_token');
      const headers = { 'Content-Type': 'application/json' };
      if (token && token !== 'demo-token') {
        headers['Authorization'] = `Bearer ${token}`;
      }
      
      const response = await this.authenticatedFetch(`${this.baseURL}/api/documents/${docId}?user_id=${userId}`, {
        method: 'DELETE',
        headers: headers
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      return { success: true };
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to delete document: ${error.message}`);
    }
  }

  // FR-DOC-07: ask a question grounded in one document
  async askDocument(docId, userId, question) {
    const token = localStorage.getItem('access_token');
    const headers = { 'Content-Type': 'application/json' };
    if (token && token !== 'demo-token') {
      headers['Authorization'] = `Bearer ${token}`;
    }

    const response = await this.authenticatedFetch(`${this.baseURL}/api/documents/${docId}/ask?user_id=${userId}`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ question })
    });

    if (!response.ok) {
      let detail = `HTTP error! status: ${response.status}`;
      try {
        const body = await response.json();
        if (body && body.detail) detail = body.detail;
      } catch { /* keep default message */ }
      throw new Error(detail);
    }
    return response.json();
  }

  async processDocument(docId, userId, action, options = {}) {
    try {
      const token = localStorage.getItem('access_token');
      const headers = { 'Content-Type': 'application/json' };
      if (token && token !== 'demo-token') {
        headers['Authorization'] = `Bearer ${token}`;
      }
      
      const response = await this.authenticatedFetch(`${this.baseURL}/api/documents/${docId}/process?user_id=${userId}`, {
        method: 'POST',
        headers: headers,
        body: JSON.stringify({ action, options })
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      return { success: data.success, result: data.result, message: data.message };
    } catch (error) {
      console.error('API Error:', error);
      throw new Error(`Failed to process document: ${error.message}`);
    }
  }

  getDocumentFileUrl(docId) {
    // The PDF is opened in an iframe, which cannot send headers, so the token goes in the URL.
    const token = localStorage.getItem('access_token');
    const query = token && token !== 'demo-token' ? `?token=${encodeURIComponent(token)}` : '';
    return `${this.baseURL}/api/documents/${docId}/file${query}`;
  }

  async submitQuiz(docId, userId, questions, userAnswers) {
    try {
      const token = localStorage.getItem('access_token');
      const headers = { 'Content-Type': 'application/json' };
      if (token && token !== 'demo-token') {
        headers['Authorization'] = `Bearer ${token}`;
      }
      
      console.log('💾 Submitting quiz for doc:', docId, 'with', Object.keys(userAnswers).length, 'answers');
      
      const response = await this.authenticatedFetch(`${this.baseURL}/api/documents/${docId}/quiz/submit?user_id=${userId}`, {
        method: 'POST',
        headers: headers,
        body: JSON.stringify({
          document_id: docId,
          questions: questions,
          user_answers: userAnswers
        })
      });

      if (!response.ok) {
        console.error('❌ Failed to submit quiz. Status:', response.status);
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      console.log('✅ Quiz submitted successfully:', data);
      return { success: true, attempt: data };
    } catch (error) {
      console.error('❌ API Error submitting quiz:', error);
      throw new Error(`Failed to submit quiz: ${error.message}`);
    }
  }

  // ARIK — Course Management API methods (FR-CRS)
  getCourseAuthHeaders(json = false) {
    const token = localStorage.getItem('access_token');
    const headers = json ? { 'Content-Type': 'application/json' } : {};
    if (token && token !== 'demo-token') {
      headers['Authorization'] = `Bearer ${token}`;
    }
    return headers;
  }

  async courseRequest(path, options = {}) {
    const response = await this.authenticatedFetch(`${this.baseURL}${path}`, options);
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || `HTTP error! status: ${response.status}`);
    }
    if (response.status === 204) return { success: true };
    return response.json();
  }

  async listCourses(query = '', owned = false) {
    const params = new URLSearchParams();
    if (query) params.set('q', query);
    if (owned) params.set('owned', 'true');
    return this.courseRequest(`/api/courses${params.toString() ? `?${params}` : ''}`, {
      headers: this.getCourseAuthHeaders()
    });
  }

  async createCourse(payload) {
    return this.courseRequest('/api/courses', {
      method: 'POST',
      headers: this.getCourseAuthHeaders(true),
      body: JSON.stringify(payload)
    });
  }

  async getCourse(courseId) {
    return this.courseRequest(`/api/courses/${courseId}`, {
      headers: this.getCourseAuthHeaders()
    });
  }

  async updateCourse(courseId, payload) {
    return this.courseRequest(`/api/courses/${courseId}`, {
      method: 'PATCH',
      headers: this.getCourseAuthHeaders(true),
      body: JSON.stringify(payload)
    });
  }

  async deleteCourse(courseId) {
    return this.courseRequest(`/api/courses/${courseId}`, {
      method: 'DELETE',
      headers: this.getCourseAuthHeaders()
    });
  }

  async enrollCourse(courseId) {
    return this.courseRequest(`/api/courses/${courseId}/enroll`, {
      method: 'POST',
      headers: this.getCourseAuthHeaders()
    });
  }

  async unenrollCourse(courseId) {
    return this.courseRequest(`/api/courses/${courseId}/enroll`, {
      method: 'DELETE',
      headers: this.getCourseAuthHeaders()
    });
  }

  async getCourseStudents(courseId) {
    return this.courseRequest(`/api/courses/${courseId}/students`, {
      headers: this.getCourseAuthHeaders()
    });
  }

  async removeCourseStudent(courseId, studentId) {
    return this.courseRequest(`/api/courses/${courseId}/students/${studentId}`, {
      method: 'DELETE',
      headers: this.getCourseAuthHeaders()
    });
  }

  async uploadCourseMaterial(courseId, file) {
    const formData = new FormData();
    formData.append('file', file);
    return this.courseRequest(`/api/courses/${courseId}/materials`, {
      method: 'POST',
      headers: this.getCourseAuthHeaders(),
      body: formData
    });
  }

  async downloadCourseMaterial(courseId, materialId, filename) {
    const response = await this.authenticatedFetch(
      `${this.baseURL}/api/courses/${courseId}/materials/${materialId}/download`,
      { headers: this.getCourseAuthHeaders() }
    );
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || `HTTP error! status: ${response.status}`);
    }

    const objectUrl = window.URL.createObjectURL(await response.blob());
    const link = document.createElement('a');
    link.href = objectUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 1000);
  }

  async getLatestQuizAttempt(docId, userId) {
    try {
      const token = localStorage.getItem('access_token');
      const headers = { 'Content-Type': 'application/json' };
      if (token && token !== 'demo-token') {
        headers['Authorization'] = `Bearer ${token}`;
      }
      
      console.log('🔍 Fetching latest quiz attempt for doc:', docId);
      
      const response = await this.authenticatedFetch(`${this.baseURL}/api/documents/${docId}/quiz/latest?user_id=${userId}`, {
        method: 'GET',
        headers: headers
      });

      if (!response.ok) {
        if (response.status === 404) {
          console.log('ℹ️ No previous quiz attempt found for doc:', docId);
          return { success: false, attempt: null };
        }
        console.error('❌ Error fetching quiz attempt. Status:', response.status);
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      console.log('✅ Retrieved previous quiz attempt:', data);
      return { success: true, attempt: data };
    } catch (error) {
      console.error('❌ API Error fetching quiz attempt:', error);
      return { success: false, attempt: null };
    }
  }

  // SOJIB: Chat message with 30s timeout & backend error detail (FR-AI-09, FR-AI-10)
  async sendChatMessageWithGuard(message, userId, context = null, chatId = null, timeoutMs = 30000) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await this.authenticatedFetch(`${this.baseURL}/api/chat`, {
        method: 'POST',
        headers: this.authHeaders('Sign in to use the AI chat'),
        signal: controller.signal,
        body: JSON.stringify({
          message,
          user_id: userId,
          context,
          chat_id: chatId
        })
      });

      if (!response.ok) {
        let detail = `HTTP error! status: ${response.status}`;
        try {
          const errBody = await response.json();
          if (errBody?.detail) detail = errBody.detail;
        } catch {
          // ignore non-JSON error bodies
        }
        const err = new Error(detail);
        err.status = response.status;
        throw err;
      }

      return await response.json();
    } catch (error) {
      if (error.name === 'AbortError') {
        const timeoutErr = new Error('AI request timed out after 30 seconds. Please try again.');
        timeoutErr.status = 504;
        throw timeoutErr;
      }
      throw error;
    } finally {
      clearTimeout(timer);
    }
  }
}

export const apiService = new ApiService();
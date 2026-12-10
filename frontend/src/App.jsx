import React, { useState } from "react";
import { Routes, Route, Navigate, useNavigate, useLocation } from "react-router-dom";
import LandingPage from "./components/LandingPage";
import ChatPage from "./components/ChatPage";
import Dashboard from "./components/Dashboard";
import Notes from "./components/Notes";
import Documents from "./components/Documents";
import History from "./components/History";
import Performance from "./components/Performance";
import StudyPatterns from "./components/StudyPatterns";
import PracticeTest from "./components/PracticeTest";
import AuthModal from "./components/AuthModal";
import Courses from "./components/Courses";
import CourseDetail from "./components/CourseDetail";
import ProfileSettings from "./components/ProfileSettings";
import PolicyPage from "./components/PolicyPage";
import ConsentPrompt from "./components/ConsentPrompt";
import Settings from "./components/Settings";
import EmailAction from "./components/EmailAction";
import AdminUsers from "./components/AdminUsers";
import Assignments from "./components/Assignments";
import Classrooms from "./components/Classrooms";
import TeacherDashboard from "./components/TeacherDashboard";
import ProPlan from "./components/ProPlan";
import Quizzes from "./components/Quizzes";
import FloatingProButton from "./components/FloatingProButton";
import { AuthProvider, useAuth } from "./hooks/useAuth.jsx";
import "./index.css";
import LiveQuiz, { LiveQuizNavigation } from "./components/LiveQuiz.jsx";
import LiveQuizHost from "./components/LiveQuizHost.jsx";
import { UnreadBadgesProvider } from "./hooks/useUnreadBadges.jsx";

function AppContent() {
  const { user, loading, signInAnonymously } = useAuth();
  const [showAuthModal, setShowAuthModal] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  const handleGetStarted = async () => {
    if (!user && !loading) {
      // Sign in anonymously for demo
      await signInAnonymously();
    }
    navigate("/dashboard");
  };

  const handleSignIn = () => {
    setShowAuthModal(true);
  };

  const handleAuthSuccess = () => {
    setShowAuthModal(false);
    navigate("/dashboard");
  };

  const handleNavigate = (page) => {
    navigate(`/${page}`);
  };

  // Automatically redirect to dashboard when user logs in
  React.useEffect(() => {
    if (user && location.pathname === "/") {
      navigate("/dashboard");
    }
  }, [user, location.pathname, navigate]);

  React.useEffect(() => {
    const handleExpiredSession = () => {
      setShowAuthModal(true);
    };
    window.addEventListener("cognify:session-expired", handleExpiredSession);
    return () => window.removeEventListener("cognify:session-expired", handleExpiredSession);
  }, []);

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-100 flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-500 mx-auto mb-4"></div>
          <p className="text-gray-600">Loading...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="App">
      {/* Masum: live navigation and private notifications (FR-RT-01..07). */}
      {user && <LiveQuizNavigation />}
      {/* Floating "Go Pro" button on every signed-in page */}
      {user && <FloatingProButton />}
      <Routes>
        <Route
          path="/"
          element={
            <LandingPage
              onGetStarted={handleGetStarted}
              showAuthModal={showAuthModal}
              setShowAuthModal={setShowAuthModal}
              onAuthSuccess={handleAuthSuccess}
            />
          }
        />
        <Route
          path="/dashboard"
          element={
            user ? (
              <Dashboard onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route
          path="/chat"
          element={
            user ? (
              <ChatPage onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route
          path="/chat/:chatId"
          element={
            user ? (
              <ChatPage onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route
          path="/notes"
          element={
            user ? (
              <Notes onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route
          path="/documents"
          element={
            user ? (
              <Documents onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route
          path="/history"
          element={
            user ? (
              <History onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route
          path="/performance"
          element={
            user ? (
              <Performance onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route
          path="/studypatterns"
          element={
            user ? (
              <StudyPatterns onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route
          path="/practicetest"
          element={
            user ? (
              <PracticeTest onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        {/* ARIK — Course Management (FR-CRS) */}
        <Route
          path="/courses"
          element={
            user ? (
              <Courses onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route
          path="/courses/:courseId"
          element={
            user ? (
              <CourseDetail onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        {/* Account pages (AKRAM): each page also redirects users without access */}
        <Route
          path="/profile"
          element={
            user ? (
              <ProfileSettings onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route
          path="/admin"
          element={
            user ? (
              <AdminUsers onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route path="/privacy-policy" element={<PolicyPage />} />
        <Route path="/terms" element={<PolicyPage />} />
        <Route path="/verify-email" element={<EmailAction />} />
        <Route path="/reset-password" element={<EmailAction />} />
        {/* Masum: each live page enforces its account role. */}
        <Route
          path="/settings"
          element={
            user ? (
              <Settings onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route path="/live" element={user ? <LiveQuiz /> : <Navigate to="/" replace />} />
        <Route path="/live/host" element={user ? <LiveQuizHost /> : <Navigate to="/" replace />} />
        <Route
          path="/assignments"
          element={
            user ? (
              <Assignments onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route
          path="/classrooms"
          element={
            user ? (
              <Classrooms onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route
          path="/classrooms/:classroomId"
          element={
            user ? (
              <Classrooms onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route
          path="/teacher"
          element={
            user ? (
              <TeacherDashboard onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route
          path="/pro"
          element={
            user ? (
              <ProPlan onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        {/* MIM: teacher-authored timed course quizzes (FR-QZ-01..09) */}
        <Route
          path="/quizzes"
          element={
            user ? (
              <Quizzes onNavigate={handleNavigate} />
            ) : (
              <Navigate to="/" replace />
            )
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </div>
  );
}

function App() {
  return (
    <AuthProvider>
      {/* Sidebar unread badges (chat replies, classroom announcements) */}
      <UnreadBadgesProvider>
        <AppContent />
        {/* Admin-created accounts accept the policy at first sign-in (A6) */}
        <ConsentPrompt />
      </UnreadBadgesProvider>
    </AuthProvider>
  );
}

export default App;

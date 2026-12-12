import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { ToastProvider } from '@/components/ui/toast'
import { ConfirmProvider } from '@/components/ui/confirm'
import { useAuthStore } from '@/store/authStore'
import Layout from '@/components/layout/Layout'
import Login from '@/pages/auth/Login'
import ResetPassword from '@/pages/auth/ResetPassword'
import AcceptInvite from '@/pages/auth/AcceptInvite'
import Dashboard from '@/pages/dashboard/Dashboard'
import Companies from '@/pages/companies/Companies'
import CompanyDetail from '@/pages/companies/CompanyDetail'
import Students from '@/pages/students/Students'
import Drives from '@/pages/drives/Drives'
import Offers from '@/pages/offers/Offers'
import DriveDetail from '@/pages/drives/DriveDetail'
import Analytics from '@/pages/analytics/Analytics'
import Officers from '@/pages/officers/Officers'
import Communications from '@/pages/communications/Communications'
import HRContacts from '@/pages/hr/HRContacts'
import Training from '@/pages/training/Training'
import DailyUpdate from '@/pages/daily/DailyUpdate'
import DailyDigest from '@/pages/daily/DailyDigest'
import Opportunities from '@/pages/opportunities/Opportunities'
import People from '@/pages/people/People'
import Colleges from '@/pages/colleges/Colleges'
import Platform from '@/pages/platform/Platform'
import AIUsage from '@/pages/platform/AIUsage'
import Accounts from '@/pages/platform/Accounts'
import Plans from '@/pages/platform/Plans'
import Subscription from '@/pages/portal/Subscription'
import Notifications from '@/pages/notifications/Notifications'
import Reports from '@/pages/reports/Reports'
import StudentLayout from '@/pages/portal/StudentLayout'
import StudentDashboard from '@/pages/portal/StudentDashboard'
import Practice from '@/pages/portal/Practice'
import SkillReport from '@/pages/portal/SkillReport'
import ResumeReview from '@/pages/portal/ResumeReview'
import StudentDrives from '@/pages/portal/StudentDrives'
import Career from '@/pages/portal/Career'
import MyPlan from '@/pages/portal/MyPlan'
import Applications from '@/pages/portal/Applications'
import PrepKit from '@/pages/portal/PrepKit'
import Passport from '@/pages/portal/Passport'
import PublicPassport from '@/pages/portal/PublicPassport'
import Privacy from '@/pages/legal/Privacy'
import Terms from '@/pages/legal/Terms'
import Refund from '@/pages/legal/Refund'
import Contact from '@/pages/legal/Contact'
import Mentoring from '@/pages/portal/Mentoring'
import Achievements from '@/pages/portal/Achievements'
import Progress from '@/pages/portal/Progress'
import TargetEmployer from '@/pages/portal/TargetEmployer'
import Openings from '@/pages/portal/Openings'
import StudentSignIn from '@/pages/independent/StudentSignIn'
import SignUp from '@/pages/independent/SignUp'
import VerifyEmail from '@/pages/independent/VerifyEmail'
import ForgotPassword from '@/pages/independent/ForgotPassword'
import { isRecruiterHost, isStudentHost } from '@/lib/tenant'
import RecruiterSignUp from '@/pages/talent/RecruiterSignUp'
import TalentLayout from '@/pages/talent/TalentLayout'
import TalentSearch from '@/pages/talent/TalentSearch'
import TalentProfile from '@/pages/talent/TalentProfile'
import TalentShortlist from '@/pages/talent/TalentShortlist'
import TalentPlan from '@/pages/talent/TalentPlan'
import Visibility from '@/pages/portal/Visibility'
import Employers from '@/pages/platform/Employers'
import CompanyDirectoryAdmin from '@/pages/platform/CompanyDirectoryAdmin'
import CompanyDirectory from '@/pages/portal/CompanyDirectory'
import CompanyProfile from '@/pages/portal/CompanyProfile'
import ResumeBuilder, { RoleResumePage } from '@/pages/portal/ResumeBuilder'
import Competitions from '@/pages/portal/Competitions'
import TechNews from '@/pages/portal/TechNews'
import ProjectIdeas from '@/pages/portal/ProjectIdeas'
import Coding, { CodingProblem } from '@/pages/portal/Coding'
import Exams from '@/pages/portal/Exams'
import Roadmap from '@/pages/portal/Roadmap'
import Curriculum from '@/pages/curriculum/Curriculum'
import ExamPathwaysAdmin from '@/pages/platform/ExamPathwaysAdmin'
import LearningAdmin from '@/pages/platform/LearningAdmin'
import Learning from '@/pages/portal/Learning'
import CompetitionsAdmin from '@/pages/platform/CompetitionsAdmin'
import CurriculumGaps from '@/pages/curriculum/CurriculumGaps'
import EvidenceQueue from '@/pages/evidence/EvidenceQueue'
import CompetencyFramework from '@/pages/competencies/CompetencyFramework'
import MentorWorkspace from '@/pages/mentoring/MentorWorkspace'
import MentorsAdmin from '@/pages/mentoring/MentorsAdmin'
import RecruiterWorkspace from '@/pages/recruiter/RecruiterWorkspace'
import Landing from '@/pages/marketing/Landing'
import {
  AdminRoute,
  CollegeRoute,
  ConsoleRoute,
  EmployerRoute,
  MentorRoute,
  ProtectedRoute,
  RecruiterRoute,
  StudentRoute,
  home,
  isApex,
} from '@/routes/guards'

// Kept here rather than in guards.tsx: it renders a page, so it is a route
// element rather than a reusable guard.
function ResetPasswordRoute() {
  const isAuthenticated = useAuthStore((s) => !!s.token)
  return isAuthenticated ? <ResetPassword /> : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
      <ConfirmProvider>
      <Routes>
        {/* students.* (students with no college) and recruiters.* (employers' HR)
            sign people up themselves, with their own sign-in pages. */}
        <Route path="/login" element={isStudentHost() || isRecruiterHost() ? <StudentSignIn /> : <Login />} />
        {isStudentHost() && <Route path="/signup" element={<SignUp />} />}
        {isRecruiterHost() && <Route path="/signup" element={<RecruiterSignUp />} />}
        {(isStudentHost() || isRecruiterHost()) && <Route path="/verify-email/:token" element={<VerifyEmail />} />}
        {(isStudentHost() || isRecruiterHost()) && <Route path="/forgot-password" element={<ForgotPassword />} />}
        {isStudentHost() && <Route path="/" element={<Navigate to="/portal" replace />} />}
        {isRecruiterHost() && <Route path="/" element={<Navigate to="/talent" replace />} />}
        {isRecruiterHost() && (
          <Route path="/talent" element={<EmployerRoute><TalentLayout /></EmployerRoute>}>
            <Route index element={<TalentSearch />} />
            <Route path="students/:id" element={<TalentProfile />} />
            <Route path="shortlist" element={<TalentShortlist />} />
            <Route path="plan" element={<TalentPlan />} />
          </Route>
        )}
        {/* Cashfree's return address for a company's plan. */}
        {isRecruiterHost() && <Route path="/plan" element={<Navigate to={`/talent/plan${window.location.search}`} replace />} />}
        <Route path="/reset-password" element={<ResetPasswordRoute />} />
        {/* Public: the token in the URL is the credential, so no session is
            required (and an existing one is irrelevant). */}
        <Route path="/accept-invite/:token" element={<AcceptInvite />} />
        {/* Public: a student's shared placement passport; the token is the credential. */}
        <Route path="/p/:token" element={<PublicPassport />} />
        {/* Compliance pages. Registered on every host - apex, students.*,
            recruiters.*, admin.* and every college subdomain - so a link to
            /terms works from wherever someone happens to be signed in. */}
        <Route path="/privacy" element={<Privacy />} />
        <Route path="/terms" element={<Terms />} />
        <Route path="/refund" element={<Refund />} />
        <Route path="/contact" element={<Contact />} />
        <Route path="/mentor" element={<MentorRoute><MentorWorkspace /></MentorRoute>} />
        <Route path="/recruiter" element={<RecruiterRoute><RecruiterWorkspace /></RecruiterRoute>} />
        <Route
          path="/portal"
          element={
            <StudentRoute>
              <StudentLayout />
            </StudentRoute>
          }
        >
          <Route index element={<StudentDashboard />} />
          <Route path="practice" element={<Practice />} />
          <Route path="coding" element={<Coding />} />
          <Route path="coding/:slug" element={<CodingProblem />} />
          <Route path="skills" element={<SkillReport />} />
          <Route path="resume" element={<ResumeReview />} />
          <Route path="resume-builder" element={<ResumeBuilder />} />
          <Route path="resume-builder/roles/:id" element={<RoleResumePage />} />
          <Route path="drives" element={<StudentDrives />} />
          <Route path="drives/:id/kit" element={<PrepKit />} />
          <Route path="career" element={<Career />} />
          <Route path="plan" element={<MyPlan />} />
          <Route path="applications" element={<Applications />} />
          <Route path="progress" element={<Progress />} />
          <Route path="employers" element={<TargetEmployer />} />
          <Route path="openings" element={<Openings />} />
          <Route path="companies" element={<CompanyDirectory />} />
          <Route path="competitions" element={<Competitions />} />
          <Route path="tech-news" element={<TechNews />} />
          <Route path="learning" element={<Learning />} />
          <Route path="projects" element={<ProjectIdeas />} />
          <Route path="exams" element={<Exams />} />
          <Route path="roadmap" element={<Roadmap />} />
          <Route path="companies/:id" element={<CompanyProfile />} />
          <Route path="subscription" element={<Subscription />} />
          <Route path="visibility" element={<Visibility />} />
          <Route path="achievements" element={<Achievements />} />
          <Route path="passport" element={<Passport />} />
          <Route path="mentoring" element={<Mentoring />} />
        </Route>
        {/* The staff app needs a tenant subdomain; the apex only serves marketing. */}
        {isApex() && <Route path="/" element={<Landing />} />}
        {!isApex() && !isStudentHost() && !isRecruiterHost() && (
        <Route
          path="/"
          element={
            <ProtectedRoute>
              <Layout />
            </ProtectedRoute>
          }
        >
          <Route index element={<Navigate to={home()} replace />} />
          {/* Not wrapped in CollegeRoute: a platform admin has their own
              notifications on the console host too. */}
          <Route path="notifications" element={<Notifications />} />
          <Route path="colleges" element={<ConsoleRoute><Colleges /></ConsoleRoute>} />
          {/* Platform-wide switches. Console only, and super_admin only —
              the API refuses anyone else regardless. */}
          <Route path="platform" element={<ConsoleRoute><Platform /></ConsoleRoute>} />
          <Route path="accounts" element={<ConsoleRoute><Accounts /></ConsoleRoute>} />
          <Route path="ai-usage" element={<ConsoleRoute><AIUsage /></ConsoleRoute>} />
          <Route path="plans" element={<ConsoleRoute><Plans /></ConsoleRoute>} />
          <Route path="employers" element={<ConsoleRoute><Employers /></ConsoleRoute>} />
          <Route path="company-directory" element={<ConsoleRoute><CompanyDirectoryAdmin /></ConsoleRoute>} />
          <Route path="competitions" element={<ConsoleRoute><CompetitionsAdmin /></ConsoleRoute>} />
          <Route path="exam-pathways" element={<ConsoleRoute><ExamPathwaysAdmin /></ConsoleRoute>} />
          <Route path="learning-resources" element={<ConsoleRoute><LearningAdmin /></ConsoleRoute>} />
          <Route path="dashboard" element={<CollegeRoute><Dashboard /></CollegeRoute>} />
          <Route path="companies" element={<CollegeRoute><Companies /></CollegeRoute>} />
          <Route path="companies/:id" element={<CollegeRoute><CompanyDetail /></CollegeRoute>} />
          <Route path="students" element={<CollegeRoute><Students /></CollegeRoute>} />
          <Route path="evidence" element={<CollegeRoute><EvidenceQueue /></CollegeRoute>} />
          <Route path="competencies" element={<CollegeRoute><CompetencyFramework /></CollegeRoute>} />
          <Route path="curriculum-gaps" element={<CollegeRoute><CurriculumGaps /></CollegeRoute>} />
          <Route path="curriculum" element={<CollegeRoute><Curriculum /></CollegeRoute>} />
          <Route path="drives" element={<CollegeRoute><Drives /></CollegeRoute>} />
          <Route path="drives/:id" element={<CollegeRoute><DriveDetail /></CollegeRoute>} />
          <Route path="offers" element={<CollegeRoute><Offers /></CollegeRoute>} />
          <Route path="officers" element={<CollegeRoute><Officers /></CollegeRoute>} />
          <Route path="communications" element={<CollegeRoute><Communications /></CollegeRoute>} />
          <Route path="hr-contacts" element={<CollegeRoute><HRContacts /></CollegeRoute>} />
          <Route path="training" element={<CollegeRoute><Training /></CollegeRoute>} />
          <Route path="daily-update" element={<CollegeRoute><DailyUpdate /></CollegeRoute>} />
          <Route
            path="daily-digest"
            element={<CollegeRoute><AdminRoute><DailyDigest /></AdminRoute></CollegeRoute>}
          />
          {/* Staff-wide: officers read the radar, leadership acts on it. The
              action buttons are gated inside the page. */}
          <Route path="opportunities" element={<CollegeRoute><Opportunities /></CollegeRoute>} />
          <Route path="analytics" element={<CollegeRoute><Analytics /></CollegeRoute>} />
          <Route path="mentoring" element={<CollegeRoute><MentorsAdmin /></CollegeRoute>} />
          {/* Reports cover the whole college, so they follow the same role gate
              the API enforces: leadership only. */}
          <Route path="reports" element={<CollegeRoute><AdminRoute><Reports /></AdminRoute></CollegeRoute>} />
          <Route
            path="people"
            element={
              <AdminRoute>
                <People />
              </AdminRoute>
            }
          />
        </Route>
        )}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      </ConfirmProvider>
      </ToastProvider>
    </BrowserRouter>
  )
}

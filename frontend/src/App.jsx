import { Routes, Route, Navigate } from 'react-router-dom';
import Layout from './components/Layout.jsx';
import Toaster from './components/Toaster.jsx';
import ConfirmHost from './components/ConfirmDialog.jsx';
import ProtectedRoute from './components/ProtectedRoute.jsx';
import { AuthProvider } from './context/AuthContext.jsx';

import Login from './pages/Login.jsx';
import Register from './pages/Register.jsx';
import VerifyEmail from './pages/VerifyEmail.jsx';
import ForgotPassword from './pages/ForgotPassword.jsx';
import ResetPassword from './pages/ResetPassword.jsx';
import Projects from './pages/Projects.jsx';
import CreateProject from './pages/CreateProject.jsx';
import EvaluatorDetail from './pages/EvaluatorDetail.jsx';
import EvaluationSetDetail from './pages/EvaluationSetDetail.jsx';
import UploadDataset from './pages/UploadDataset.jsx';
import OnlineEvalDetail from './pages/OnlineEvalDetail.jsx';
import RunDetail from './pages/RunDetail.jsx';
import Overview from './pages/Overview.jsx';
import Members from './pages/Members.jsx';
import TagsLabels from './pages/TagsLabels.jsx';
import Models from './pages/Models.jsx';
import Connectors from './pages/Connectors.jsx';
import Evaluators from './pages/Evaluators.jsx';
import EvaluationSets from './pages/EvaluationSets.jsx';
import Datasets from './pages/Datasets.jsx';
import DatasetDetail from './pages/DatasetDetail.jsx';
import GoldenDataset from './pages/GoldenDataset.jsx';
import OfflineEval from './pages/OfflineEval.jsx';
import JudgeCompare from './pages/JudgeCompare.jsx';
import RunCompare from './pages/RunCompare.jsx';
import OnlineEvalSetup from './pages/OnlineEvalSetup.jsx';
import OnlineEval from './pages/OnlineEval.jsx';
import EvaluatorsBuilder from './pages/EvaluatorsBuilder.jsx';
import DataBuilder from './pages/DataBuilder.jsx';
import EvalainEval from './pages/EvalainEval.jsx';
import DataSources from './pages/DataSources.jsx';
import VoiceEval from './pages/VoiceEval.jsx';
import VoiceSetDetail from './pages/VoiceSetDetail.jsx';
import VoiceRunDetail from './pages/VoiceRunDetail.jsx';
import VoiceCompare from './pages/VoiceCompare.jsx';

// Route theo project đang mở: /projects/:slug/... (slug đọc trong ProjectProvider)
const BASE = '/projects/:slug';

// route path -> page component (dữ liệu lấy thật từ backend API)
const ROUTES = [
  { path: BASE, element: <Overview /> },
  { path: `${BASE}/members`, element: <Members /> },
  { path: `${BASE}/settings/tags-labels`, element: <TagsLabels /> },
  { path: `${BASE}/setup/models`, element: <Models /> },
  { path: `${BASE}/setup/agents`, element: <Connectors /> },
  { path: `${BASE}/setup/metrics`, element: <Evaluators /> },
  { path: `${BASE}/setup/metrics/:code`, element: <EvaluatorDetail /> },
  { path: `${BASE}/setup/evaluators`, element: <EvaluationSets /> },
  { path: `${BASE}/setup/evaluators/:id`, element: <EvaluationSetDetail /> },
  { path: `${BASE}/runs/datasets`, element: <Datasets /> },
  { path: `${BASE}/runs/datasets/upload`, element: <UploadDataset /> },
  { path: `${BASE}/runs/datasets/:code`, element: <DatasetDetail /> },
  { path: `${BASE}/runs/golden`, element: <GoldenDataset /> },
  { path: `${BASE}/runs`, element: <OfflineEval /> },
  { path: `${BASE}/runs/compare-judges`, element: <JudgeCompare /> },
  // Route tĩnh phải đứng TRƯỚC `runs/:runId`, nếu không 'compare' bị coi là run id
  { path: `${BASE}/runs/compare`, element: <RunCompare /> },
  { path: `${BASE}/runs/:runId`, element: <RunDetail /> },
  // Voice route tĩnh phải đứng trước các route có tham số.
  { path: `${BASE}/voice`, element: <VoiceEval /> },
  { path: `${BASE}/voice/compare`, element: <VoiceCompare /> },
  { path: `${BASE}/voice/sets/:setId`, element: <VoiceSetDetail /> },
  { path: `${BASE}/voice/runs/:runId`, element: <VoiceRunDetail /> },
  { path: `${BASE}/production/setup`, element: <OnlineEvalSetup /> },
  { path: `${BASE}/production/evals`, element: <OnlineEval /> },
  { path: `${BASE}/production/evals/:evalId`, element: <OnlineEvalDetail /> },
  { path: `${BASE}/data/builder`, element: <EvaluatorsBuilder /> },
  { path: `${BASE}/data/data-builder`, element: <DataBuilder /> },
  { path: `${BASE}/data/evalain`, element: <EvalainEval /> },
  { path: `${BASE}/data/sources`, element: <DataSources /> },
];

export default function App() {
  return (
    <AuthProvider>
      <Toaster />
      <ConfirmHost />
      <Routes>
        {/* Công khai — vào được khi chưa đăng nhập */}
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />

        {/* Cần đăng nhập. Route "*" phải nằm TRONG nhánh này, nếu để ngoài thì
            mọi URL lạ sẽ nhảy về /projects trước khi kịp kiểm tra phiên. */}
        <Route element={<ProtectedRoute />}>
          <Route path="/" element={<Navigate to="/projects" replace />} />
          <Route
            path="/projects"
            element={
              <main className="portal-main portal-main-standalone">
                <Projects />
              </main>
            }
          />
          <Route path="/projects/new" element={<Layout><CreateProject /></Layout>} />
          {ROUTES.map((r) => (
            <Route key={r.path} path={r.path} element={<Layout>{r.element}</Layout>} />
          ))}
          <Route path="*" element={<Navigate to="/projects" replace />} />
        </Route>
      </Routes>
    </AuthProvider>
  );
}

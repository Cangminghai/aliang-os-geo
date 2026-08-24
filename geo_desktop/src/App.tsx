import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import MainLayout from './layouts/MainLayout';
import OverviewPage from './pages/OverviewPage';
import CompaniesPage from './pages/CompaniesPage';
import CompanyDetailPage from './pages/CompanyDetailPage';
import SettingsPage from './pages/SettingsPage';
import QueueDetailPage from './pages/QueueDetailPage';

export default function App() {
  return <BrowserRouter>
    <Routes>
      <Route element={<MainLayout />}>
        <Route path="/" element={<Navigate to="/overview" replace />} />
        <Route path="/overview" element={<OverviewPage />} />
        <Route path="/companies" element={<CompaniesPage />} />
        <Route path="/companies/:projectId/queues/:queueId" element={<QueueDetailPage />} />
        <Route path="/companies/:projectId/*" element={<CompanyDetailPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/overview" replace />} />
      </Route>
    </Routes>
  </BrowserRouter>;
}

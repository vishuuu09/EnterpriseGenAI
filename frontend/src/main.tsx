/* Frontend entry point - main React application */
import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import './index.css';
import LoginPage from './pages/LoginPage';
import DashboardPage from './pages/DashboardPage';
import DocumentUploadPage from './pages/DocumentUploadPage';
import DocumentLibraryPage from './pages/DocumentLibraryPage';
import DocumentDetailsPage from './pages/DocumentDetailsPage';
import KnowledgeAssistantPage from './pages/KnowledgeAssistantPage';
import ApprovalDashboardPage from './pages/ApprovalDashboardPage';
import EvaluationDashboardPage from './pages/EvaluationDashboardPage';
import MonitoringViewPage from './pages/MonitoringViewPage';
import { AuthProvider } from './context/AuthContext';

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/" element={<DashboardPage />} />
          <Route path="/documents/upload" element={<DocumentUploadPage />} />
          <Route path="/documents/library" element={<DocumentLibraryPage />} />
          <Route path="/documents/:id" element={<DocumentDetailsPage />} />
          <Route path="/knowledge" element={<KnowledgeAssistantPage />} />
          <Route path="/approvals" element={<ApprovalDashboardPage />} />
          <Route path="/evaluation" element={<EvaluationDashboardPage />} />
          <Route path="/monitoring" element={<MonitoringViewPage />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>
);
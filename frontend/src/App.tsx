import { Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import ProtectedRoute from "./components/ProtectedRoute";
import ApplicationDetails from "./pages/ApplicationDetails";
import Applications from "./pages/Applications";
import AuditLogs from "./pages/AuditLogs";
import ComplianceResults from "./pages/ComplianceResults";
import Dashboard from "./pages/Dashboard";
import DocumentAnalysis from "./pages/DocumentAnalysis";
import Login from "./pages/Login";
import NewApplication from "./pages/NewApplication";
import Register from "./pages/Register";
import Reports from "./pages/Reports";
import Settings from "./pages/Settings";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route element={<ProtectedRoute />}>
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="applications" element={<Applications />} />
          <Route path="applications/new" element={<NewApplication />} />
          <Route path="applications/:id" element={<ApplicationDetails />} />
          <Route path="applications/:id/documents/:documentId" element={<DocumentAnalysis />} />
          <Route path="applications/:id/compliance" element={<ComplianceResults />} />
          <Route path="applications/:id/reports" element={<Reports />} />
          <Route path="applications/:id/audit" element={<AuditLogs />} />
          <Route path="settings" element={<Settings />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Route>
    </Routes>
  );
}

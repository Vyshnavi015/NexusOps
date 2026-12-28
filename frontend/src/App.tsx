import { Navigate, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { AssistantPage } from './pages/AssistantPage';
import { DeploymentsPage } from './pages/DeploymentsPage';
import { LiveMonitoringPage } from './pages/LiveMonitoringPage';
import { OverviewPage } from './pages/OverviewPage';
import { ResourceIntelligencePage } from './pages/ResourceIntelligencePage';
import { ServiceCatalogPage } from './pages/ServiceCatalogPage';

export function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/services" element={<ServiceCatalogPage />} />
        <Route path="/analytics" element={<ResourceIntelligencePage />} />
        <Route path="/monitoring" element={<LiveMonitoringPage />} />
        <Route path="/assistant" element={<AssistantPage />} />
        <Route path="/deployments" element={<DeploymentsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  );
}

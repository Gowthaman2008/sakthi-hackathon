import { Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { OverviewPage } from './pages/OverviewPage';
import { ComplaintsPage } from './pages/ComplaintsPage';
import { RootCausePage } from './pages/RootCausePage';
import { RiskPredictorPage } from './pages/RiskPredictorPage';
import { AlertsPage } from './pages/AlertsPage';
import { ActionsPage } from './pages/ActionsPage';
import { ImportPage } from './pages/ImportPage';
import { ModelLabPage } from './pages/ModelLabPage';
import { ReportsPage } from './pages/ReportsPage';

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/complaints" element={<ComplaintsPage />} />
        <Route path="/root-cause" element={<RootCausePage />} />
        <Route path="/predictor" element={<RiskPredictorPage />} />
        <Route path="/alerts" element={<AlertsPage />} />
        <Route path="/actions" element={<ActionsPage />} />
        <Route path="/import" element={<ImportPage />} />
        <Route path="/model-lab" element={<ModelLabPage />} />
        <Route path="/reports" element={<ReportsPage />} />
      </Route>
    </Routes>
  );
}

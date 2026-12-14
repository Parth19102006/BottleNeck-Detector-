import React, { useState } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { WorkspaceProvider } from "./context/WorkspaceContext";
import { Sidebar } from "./components/layout/Sidebar";
import { TopBar } from "./components/layout/TopBar";
import { OverviewPage } from "./pages/OverviewPage";
import { DataManagementPage } from "./pages/DataManagementPage";
import { ProductionAnalysisPage } from "./pages/ProductionAnalysisPage";
import { BottleneckDetectionPage } from "./pages/BottleneckDetectionPage";
import { RootCausePage } from "./pages/RootCausePage";
import { RecommendationsPage } from "./pages/RecommendationsPage";
import { SimulatorPage } from "./pages/SimulatorPage";

export const AppRoutes: React.FC = () => {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  return (
    <div className="min-h-screen flex bg-slate-50 text-slate-900">
      <Sidebar mobileOpen={mobileNavOpen} onClose={() => setMobileNavOpen(false)} />
      <div className="flex-1 flex flex-col min-w-0">
        <TopBar onToggleSidebar={() => setMobileNavOpen((prev) => !prev)} />
        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">
          <Routes>
            <Route path="/" element={<OverviewPage />} />
            <Route path="/data" element={<DataManagementPage />} />
            <Route path="/production" element={<ProductionAnalysisPage />} />
            <Route path="/bottlenecks" element={<BottleneckDetectionPage />} />
            <Route path="/root-causes" element={<RootCausePage />} />
            <Route path="/recommendations" element={<RecommendationsPage />} />
            <Route path="/simulator" element={<SimulatorPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
};

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <WorkspaceProvider>
        <AppRoutes />
      </WorkspaceProvider>
    </BrowserRouter>
  );
};

export default App;

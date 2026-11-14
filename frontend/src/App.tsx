import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { Navbar } from './components/Navbar';
import { Dashboard } from './components/Dashboard';
import { AssetList } from './components/AssetList';
import { MapView } from './components/MapView';
import { ScenarioBuilder } from './components/ScenarioBuilder';
import { SimulationView } from './components/SimulationView';
import { MetricsView } from './components/MetricsView';
import { ConditionObservability } from './components/ConditionObservability';

function App() {
  return (
    <BrowserRouter>
      <div className="min-h-screen bg-slate-50">
        <Navbar />
        <div className="flex flex-col h-screen overflow-hidden">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/assets" element={<AssetList />} />
            <Route path="/map" element={<MapView />} />
            <Route path="/scenarios" element={<ScenarioBuilder />} />
            <Route path="/simulations" element={<SimulationView />} />
            <Route path="/metrics" element={<MetricsView />} />
            <Route path="/conditions/:runId" element={<ConditionObservability />} />
          </Routes>
        </div>
      </div>
    </BrowserRouter>
  );
}

export default App;

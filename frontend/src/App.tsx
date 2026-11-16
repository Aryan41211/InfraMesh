import {
  BrowserRouter,
  Routes,
  Route,
} from 'react-router-dom';
import { Layout } from './components/Layout';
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
      <Routes>
        <Route path="/" element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="assets" element={<AssetList />} />
          <Route path="map" element={<MapView />} />
          <Route path="scenarios" element={<ScenarioBuilder />} />
          <Route path="simulations" element={<SimulationView />} />
          <Route path="metrics" element={<MetricsView />} />
          <Route path="conditions" element={<ConditionObservability />} />
          <Route path="conditions/:runId" element={<ConditionObservability />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;

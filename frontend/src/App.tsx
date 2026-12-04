import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppProvider } from './context/AppContext';
import { AppShell } from './components/layout/AppShell';
import { HomePage } from './pages/HomePage';
import { PlayerProfilePage } from './pages/PlayerProfilePage';
import { MatchDetailPage } from './pages/MatchDetailPage';
import { SimulatorPage } from './pages/SimulatorPage';
import { ChampionsPage } from './pages/ChampionsPage';

export function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route path="/" element={<HomePage />} />
            <Route path="/players/:puuid" element={<PlayerProfilePage />} />
            <Route path="/matches/:matchId" element={<MatchDetailPage />} />
            <Route path="/simulator" element={<SimulatorPage />} />
            <Route path="/champions" element={<ChampionsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AppProvider>
  );
}

export default App;

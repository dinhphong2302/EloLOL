import React, { createContext, useContext, useEffect, useState } from 'react';
import { api } from '../lib/api';
import type { OverviewResponse } from '../types/api';

export type GlobalRegion = 'pooled' | 'vn2' | 'na1';

interface AppContextValue {
  region: GlobalRegion;
  setRegion: (r: GlobalRegion) => void;
  ddragonVersion: string;
  overview: OverviewResponse | null;
  overviewLoading: boolean;
  overviewError: string | null;
  glossaryOpen: boolean;
  glossaryTermId: string | null;
  openGlossary: (termId?: string) => void;
  closeGlossary: () => void;
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [region, setRegion] = useState<GlobalRegion>('pooled');
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [overviewLoading, setOverviewLoading] = useState<boolean>(true);
  const [overviewError, setOverviewError] = useState<string | null>(null);
  const [ddragonVersion, setDdragonVersion] = useState<string>('16.23.1');
  const [glossaryOpen, setGlossaryOpen] = useState<boolean>(false);
  const [glossaryTermId, setGlossaryTermId] = useState<string | null>(null);

  const openGlossary = (termId?: string) => {
    setGlossaryTermId(termId ?? null);
    setGlossaryOpen(true);
  };

  const closeGlossary = () => {
    setGlossaryOpen(false);
  };

  useEffect(() => {
    let cancelled = false;
    setOverviewLoading(true);
    setOverviewError(null);
    api
      .getOverview(region)
      .then((data) => {
        if (cancelled) return;
        setOverview(data);
        if (data.ddragon_version) {
          setDdragonVersion(data.ddragon_version);
        }
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setOverviewError(err instanceof Error ? err.message : 'Failed to connect to API');
      })
      .finally(() => {
        if (!cancelled) setOverviewLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [region]);

  return (
    <AppContext.Provider
      value={{
        region,
        setRegion,
        ddragonVersion,
        overview,
        overviewLoading,
        overviewError,
        glossaryOpen,
        glossaryTermId,
        openGlossary,
        closeGlossary,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used inside AppProvider');
  return ctx;
}

import type {
  ChampionsResponse,
  FeaturedMatchesResponse,
  LeaderboardResponse,
  LiveGameLookupResponse,
  MatchDetailResponse,
  ModelAblationResponse,
  ModelMatricesResponse,
  OverviewResponse,
  PlayerMatchesResponse,
  PlayerProfileResponse,
  RandomSimulatorMatchResponse,
  RegionCode,
  RoleSwapOptimizeRequest,
  RoleSwapOptimizeResponse,
  SearchResponse,
  SimulatorPredictRequest,
  SimulatorPredictResponse,
} from '../types/api';

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') || '/api/v1';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body?.detail) {
        detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // ignore json parse error
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') {
      sp.set(k, String(v));
    }
  });
  const s = sp.toString();
  return s ? `?${s}` : '';
}

export const api = {
  getOverview(region: RegionCode = 'pooled'): Promise<OverviewResponse> {
    return request<OverviewResponse>(`/overview${qs({ region })}`);
  },

  search(q: string, limit = 10): Promise<SearchResponse> {
    return request<SearchResponse>(`/search${qs({ q, limit })}`);
  },

  getLeaderboard(params: {
    region?: RegionCode;
    role?: string;
    archetype?: string;
    sort_by?: string;
    min_games?: number;
    page?: number;
    limit?: number;
  }): Promise<LeaderboardResponse> {
    return request<LeaderboardResponse>(`/leaderboard${qs(params)}`);
  },

  getPlayerProfile(puuid: string, region?: RegionCode): Promise<PlayerProfileResponse> {
    return request<PlayerProfileResponse>(
      `/players/${encodeURIComponent(puuid)}${qs({ region: region === 'all' ? 'pooled' : region })}`
    );
  },

  getPlayerMatches(
    puuid: string,
    params: {
      role?: string;
      role_status?: string;
      champion?: string;
      page?: number;
      limit?: number;
    } = {}
  ): Promise<PlayerMatchesResponse> {
    return request<PlayerMatchesResponse>(
      `/players/${encodeURIComponent(puuid)}/matches${qs(params)}`
    );
  },

  resolvePlayerIdentity(puuid: string, forceRefresh = true): Promise<Record<string, unknown>> {
    return request<Record<string, unknown>>(
      `/admin/resolve-identity/${encodeURIComponent(puuid)}${qs({ force_refresh: forceRefresh })}`,
      { method: 'POST' }
    );
  },

  getFeaturedMatches(params: {
    type?: 'autofill' | 'upset' | 'sido';
    region?: RegionCode;
    limit?: number;
  }): Promise<FeaturedMatchesResponse> {
    return request<FeaturedMatchesResponse>(`/matches/featured${qs(params)}`);
  },

  getMatchDetail(matchId: string): Promise<MatchDetailResponse> {
    return request<MatchDetailResponse>(`/matches/${encodeURIComponent(matchId)}`);
  },

  predictLobby(payload: SimulatorPredictRequest): Promise<SimulatorPredictResponse> {
    return request<SimulatorPredictResponse>('/simulator/predict', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  optimizeRoles(payload: RoleSwapOptimizeRequest): Promise<RoleSwapOptimizeResponse> {
    return request<RoleSwapOptimizeResponse>('/simulator/optimize-roles', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  getRandomSimulatorMatch(params: {
    min_autofills?: number;
    region?: RegionCode;
  } = {}): Promise<RandomSimulatorMatchResponse> {
    return request<RandomSimulatorMatchResponse>(`/simulator/random-match${qs(params)}`);
  },

  lookupLiveGame(params: {
    region: 'vn2' | 'na1';
    query: string;
  }): Promise<LiveGameLookupResponse> {
    return request<LiveGameLookupResponse>(`/live-game/lookup${qs(params)}`);
  },

  getChampions(params: {
    region?: RegionCode;
    role?: string;
    archetype?: string;
    autofill_only?: boolean;
    min_games?: number;
  }): Promise<ChampionsResponse> {
    return request<ChampionsResponse>(`/champions${qs(params)}`);
  },

  getModelMatrices(params: {
    region?: 'pooled' | 'vn2' | 'na1';
    granularity?: '8x5' | '5x5';
    autofill_only?: boolean;
  }): Promise<ModelMatricesResponse> {
    return request<ModelMatricesResponse>(`/model/matrices${qs(params)}`);
  },

  getModelAblation(params: {
    region?: 'pooled' | 'vn2' | 'na1';
    granularity?: '8x5' | '5x5';
  }): Promise<ModelAblationResponse> {
    return request<ModelAblationResponse>(`/model/ablation${qs(params)}`);
  },
};

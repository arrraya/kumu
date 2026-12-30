import axios from 'axios';
import { Player, Team, Match } from '@/types';

// The deployed backend stays the default, so production and anyone who just
// runs `npm run dev` behave exactly as before. NEXT_PUBLIC_API_URL points the
// app at a local backend instead — without it there was no way to exercise a
// backend change from the UI short of editing this line and remembering to
// put it back, which is how an edited line ends up committed.
const API_URL =
  process.env.NEXT_PUBLIC_API_URL || 'https://kumu-production.up.railway.app';

const api = axios.create({
  baseURL: API_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Normalize backend snake_case player fields to the camelCase the frontend expects.
// The API returns market_value/current_team/performance_index; the Player type uses
// marketValue/currentTeam/performanceIndex. Without this, reads like player.marketValue
// are undefined -> NaN in the UI.
function normalizePlayer(p: any): any {
  if (!p) return p;
  return {
    ...p,
    // NOT `?? 0`. A player whose feed carries no valuation arrived in the
    // UI as zero euros, which a sporting director reads as "worth
    // nothing" rather than "not supplied" - and no component could tell
    // them apart afterwards, because the distinction was destroyed here,
    // one function before any of them saw it.
    marketValue: p.marketValue ?? p.market_value ?? null,
    currentTeam: p.currentTeam ?? p.current_team ?? '',
    performanceIndex: p.performanceIndex ?? p.performance_index ?? null,
    spatial_profile: p.spatial_profile ?? p.spatialProfile ?? null,
  };
}

// Session token. Kept in one place so every call carries it without each
// component having to know about auth at all. Anonymous visitors simply have
// none, and the backend answers them with the public reference data.
const TOKEN_KEY = 'kumu_token';

export const session = {
  get: (): string | null =>
    typeof window === 'undefined' ? null : window.localStorage.getItem(TOKEN_KEY),
  set: (token: string) => window.localStorage.setItem(TOKEN_KEY, token),
  clear: () => window.localStorage.removeItem(TOKEN_KEY),
};

// An expired token does not fail loudly: public endpoints answer it as an
// anonymous visitor, so the app kept showing "Sign out" while the backend no
// longer recognised the user and their own players quietly vanished. The
// response interceptor never caught it, because it only reacts to a 401 and
// public reads never return one. Checking once on load closes that gap.
if (typeof window !== 'undefined' && window.localStorage.getItem(TOKEN_KEY)) {
  fetch(`${API_URL}/api/v1/auth/me`, {
    headers: { Authorization: `Bearer ${window.localStorage.getItem(TOKEN_KEY)}` },
  })
    .then((r) => r.json())
    .then((d) => {
      if (!d?.authenticated) {
        window.localStorage.removeItem(TOKEN_KEY);
        window.dispatchEvent(new Event('kumu-session-expired'));
      }
    })
    .catch(() => {});
}

api.interceptors.request.use((config) => {
  const token = session.get();
  if (token && !(config as any).anonymous) {
    config.headers = config.headers || {};
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Interceptor to handle errors
api.interceptors.response.use(
  (response) => response,
  (error) => {
    // An expired or invalid token should not leave the app in a half-logged-in
    // state where every call fails: drop it and fall back to anonymous, which
    // still shows the public data.
    if (error?.response?.status === 401 && session.get()) {
      session.clear();
    }
    console.error('API Error:', error);
    return Promise.reject(error);
  }
);

// Ids of the public population, filled by players.getReference.
let referenceIds = new Set<string>();

export const apiService = {
  auth: {
    login: async (email: string, password: string) => {
      const response = await api.post('/api/v1/auth/login', { email, password });
      session.set(response.data.access_token);
      return response.data;
    },
    signup: async (payload: {
      organization_name: string;
      email: string;
      password: string;
      full_name?: string;
      allows_aggregate?: boolean;
    }) => {
      const response = await api.post('/api/v1/auth/signup', payload);
      session.set(response.data.access_token);
      return response.data;
    },
    me: async () => (await api.get('/api/v1/auth/me')).data,
    logout: () => session.clear(),
  },
  ingest: {
    // Validation needs no account on purpose: judging whether your data is
    // usable should not require signing up first.
    validate: async (payload: any) =>
      (await api.post('/api/v1/ingest/validate', payload)).data,
    upload: async (payload: any) =>
      (await api.post('/api/v1/ingest/players', payload)).data,
  },
  players: {
    /**
     * The reference population alone, signed in or not.
     *
     * With a session the backend answers a listing with the public set PLUS
     * the caller's own players, unlabelled. That is right for matching and
     * wrong for anything called "the reference population". Asking without
     * the token returns exactly the public set, so nothing here has to guess
     * a player's owner from the prefix of his id.
     */
    getReference: async (): Promise<Player[]> => {
      const response = await api.get('/api/v1/players', { params: { limit: 500 }, anonymous: true } as any);
      const players = (response.data || []).map(normalizePlayer);
      referenceIds = new Set(players.map((p: any) => String(p.id)));
      return players;
    },
    inReference: (id: unknown): boolean => referenceIds.has(String(id)),

    getAll: async (filters?: any): Promise<Player[]> => {
      const response = await api.get('/api/v1/players', { params: filters });
      return (response.data || []).map(normalizePlayer);
    },
    
    getById: async (id: string): Promise<Player> => {
      const response = await api.get(`/api/v1/players/${id}`);
      return normalizePlayer(response.data);
    },
    
    getAnalytics: async (id: string, period: string = 'last_10') => {
      const response = await api.get(`/api/v1/players/${id}/analytics`, {
        params: { period }
      });
      return response.data;
    }
  },
  
  teams: {
    getAll: async (params?: { limit?: number }): Promise<any[]> => {
      const response = await api.get('/api/v1/teams/', {
        params: { limit: params?.limit ?? 100 },
      });
      return (response.data || []).map((t: any) => ({
        ...t,
        teamType: t.team_type ?? t.teamType ?? 'club',
      }));
    },
    
    getById: async (id: string): Promise<Team> => {
      const response = await api.get(`/api/v1/teams/${id}`);
      return response.data;
    }
  },
  
  matches: {
    calculate: async (playerId: string, teamIds: string[]): Promise<Match[]> => {
      const response = await api.post('/api/v1/matches/calculate', {
        player_id: playerId,
        team_ids: teamIds,
        min_score: 60.0
      });
      // Normalize offer field names: backend sends minimum/maximum, frontend expects min/max
      return response.data.map((match: any) => ({
        ...match,
        offer: {
          min: match.offer?.minimum ?? match.offer?.min ?? 0,
          max: match.offer?.maximum ?? match.offer?.max ?? 0,
          recommended: match.offer?.recommended ?? 0,
        },
      }));
    },

    // Club-first. /calculate takes a player and ranks clubs; this takes a
    // club and ranks players, which is the direction a scout works in.
    searchForTeam: async (body: {
      team_id: string
      positions?: string[]
      max_market_value?: number
      min_performance_index?: number
      max_age?: number
      limit?: number
    }) => {
      const response = await api.post('/api/v1/matches/search', body);
      return response.data;
    }
  },
  
  reports: {
    generate: async (playerId: string, teamId: string) => {
      const response = await api.post(`/api/v1/reports/generate`, {
        player_id: playerId,
        team_id: teamId
      });
      return response.data;
    },
    downloadPdf: async (reportId: number, playerName: string = "report") => {
      const response = await api.get(`/api/v1/reports/${reportId}/pdf`, {
        responseType: "blob",
      });
      const url = window.URL.createObjectURL(new Blob([response.data], { type: "application/pdf" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = `scouting_report_${playerName.replace(/ /g, "_")}_${reportId}.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    }
  },

  squads: {
    get: async (teamId: number) => {
      const response = await api.get(`/api/v1/teams/${teamId}/squad`);
      return response.data;
    },
    add: async (teamId: number, playerId: number) => {
      const response = await api.post(`/api/v1/teams/${teamId}/squad/${playerId}`);
      return response.data;
    },
    remove: async (teamId: number, playerId: number) => {
      const response = await api.delete(`/api/v1/teams/${teamId}/squad/${playerId}`);
      return response.data;
    },
    statistics: async (teamId: number) => {
      const response = await api.get(`/api/v1/teams/${teamId}/statistics`);
      return response.data;
    }
  },

  market: {
    list: async (params?: {
      sort?: string; order?: string; position?: string; search?: string; limit?: number;
    }) => {
      const response = await api.get('/api/v1/market/', { params });
      return response.data;
    },
    summary: async () => {
      const response = await api.get('/api/v1/market/summary');
      return response.data;
    },
    detail: async (playerId: number) => {
      const response = await api.get(`/api/v1/market/${playerId}`);
      return response.data;
    }
  }
};

export { apiService as api };

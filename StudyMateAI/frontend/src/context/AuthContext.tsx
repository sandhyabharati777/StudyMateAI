import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { api, getStoredToken, setStoredToken } from '../api/client';
import type { AIStatus, User } from '../types';

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  aiStatus: AIStatus | null;
  refreshUser: () => Promise<void>;
  refreshAiStatus: (verifyLive?: boolean) => Promise<AIStatus | null>;
  login: (email: string, password: string) => Promise<void>;
  register: (name: string, email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue>({
  user: null,
  loading: true,
  aiStatus: null,
  refreshUser: async () => {},
  refreshAiStatus: async () => null,
  login: async () => {},
  register: async () => {},
  logout: () => {},
});

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [aiStatus, setAiStatus] = useState<AIStatus | null>(null);

  const refreshAiStatus = useCallback(async (verifyLive = false) => {
    try {
      const status = await api.get<AIStatus>(`/api/system/ai-status?verify_live=${verifyLive}`);
      setAiStatus(status);
      return status;
    } catch {
      return null;
    }
  }, []);

  const refreshUser = useCallback(async () => {
    const token = getStoredToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await api.get<User>('/api/auth/me');
      setUser(me);
    } catch {
      setStoredToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
    refreshAiStatus(false);
  }, [refreshUser, refreshAiStatus]);

  const login = async (email: string, password: string) => {
    const res = await api.post<{ access_token: string; user: User }>('/api/auth/login', {
      email,
      password,
    });
    setStoredToken(res.access_token);
    setUser(res.user);
  };

  const register = async (name: string, email: string, password: string) => {
    const res = await api.post<{ access_token: string; user: User }>('/api/auth/register', {
      name,
      email,
      password,
    });
    setStoredToken(res.access_token);
    setUser(res.user);
  };

  const logout = () => {
    api.post('/api/auth/logout').catch(() => {});
    setStoredToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider
      value={{ user, loading, aiStatus, refreshUser, refreshAiStatus, login, register, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);

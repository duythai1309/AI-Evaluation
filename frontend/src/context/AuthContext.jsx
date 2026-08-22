import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, onSessionExpired, refreshAccessToken, setAccessToken } from '../utils/api.js';

// status: 'loading' khi đang dựng lại phiên từ cookie refresh.
// Bắt buộc phải có: access token nằm trong RAM nên mất sau mỗi lần F5, không có
// trạng thái này thì mọi lần tải lại trang sẽ nháy sang /login rồi mới quay về.
const AuthContext = createContext({
  status: 'loading',
  user: null,
  login: async () => {},
  logout: async () => {},
  register: async () => {},
  setSession: () => {},
});

export function AuthProvider({ children }) {
  const [status, setStatus] = useState('loading');
  const [user, setUser] = useState(null);

  const setSession = useCallback((data) => {
    setAccessToken(data.access_token);
    setUser(data.user);
    setStatus('authed');
  }, []);

  const clear = useCallback(() => {
    setAccessToken(null);
    setUser(null);
    setStatus('anon');
  }, []);

  // Dựng lại phiên khi mở hoặc tải lại trang
  useEffect(() => {
    let alive = true;
    refreshAccessToken()
      .then((data) => alive && setSession(data))
      .catch(() => alive && clear());
    return () => {
      alive = false;
    };
  }, [setSession, clear]);

  // api.js gọi handler này khi refresh cũng hỏng giữa chừng
  useEffect(() => {
    onSessionExpired(() => clear());
    return () => onSessionExpired(null);
  }, [clear]);

  const login = useCallback(
    async (payload) => setSession(await api.login(payload)),
    [setSession]
  );

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      clear();
    }
  }, [clear]);

  const register = useCallback((payload) => api.register(payload), []);

  const value = useMemo(
    () => ({ status, user, login, logout, register, setSession }),
    [status, user, login, logout, register, setSession]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);

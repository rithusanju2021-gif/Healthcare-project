import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  // User profile lives in React memory only — authenticated via HttpOnly cookie!
  const [user, setUser] = useState(null);
  const [preferences, setPreferences] = useState(null);
  const [guestStatus, setGuestStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [isGuest, setIsGuest] = useState(false);

  const refreshGuestStatus = useCallback(async () => {
    try {
      const data = await apiRequest("/api/guest/status");
      setGuestStatus(data.guest || null);
      return data.guest || null;
    } catch {
      return null;
    }
  }, []);

  const refreshUser = useCallback(async () => {
    try {
      const data = await apiRequest("/api/auth/me");
      setUser(data.user || null);
      setPreferences(data.preferences || null);
      if (data.user) setIsGuest(false);
    } catch {
      setUser(null);
      setPreferences(null);
    } finally {
      await refreshGuestStatus();
      setLoading(false);
    }
  }, [refreshGuestStatus]);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  const login = async (identifier, password, rememberMe = false) => {
    const data = await apiRequest("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ identifier, password, remember_me: Boolean(rememberMe) }),
    });
    setUser(data.user);
    setIsGuest(false);
    await refreshGuestStatus();
    return data.user;
  };

  const adminLogin = async (identifier, password) => {
    const data = await apiRequest("/api/admin/login", {
      method: "POST",
      body: JSON.stringify({ identifier, password }),
    });
    setUser(data.user);
    setIsGuest(false);
    return data.user;
  };

  const register = async (payload) => {
    const data = await apiRequest("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setUser(data.user);
    setIsGuest(false);
    await refreshGuestStatus();
    return data.user;
  };

  const logout = async () => {
    try {
      await apiRequest("/api/auth/logout", { method: "POST" });
    } catch {
      /* ignore */
    }
    setUser(null);
    setPreferences(null);
    setIsGuest(false);
    await refreshGuestStatus();
  };

  const logoutAll = async () => {
    try {
      await apiRequest("/api/auth/logout-all", { method: "POST" });
    } catch {
      /* ignore */
    }
    setUser(null);
    setPreferences(null);
    setIsGuest(false);
    await refreshGuestStatus();
  };

  const continueAsGuest = async () => {
    setUser(null);
    setIsGuest(true);
    try {
      const data = await apiRequest("/api/guest/session", { method: "POST" });
      setGuestStatus(data.guest || null);
      return data.guest;
    } catch (ex) {
      await refreshGuestStatus();
      throw ex;
    }
  };

  const transferGuestChat = async (consentTransfer) => {
    const data = await apiRequest("/api/guest/transfer", {
      method: "POST",
      body: JSON.stringify({ consent_transfer: Boolean(consentTransfer) }),
    });
    await refreshGuestStatus();
    return data;
  };

  const dismissGuestChat = async () => {
    await apiRequest("/api/guest/session", { method: "DELETE" });
    await refreshGuestStatus();
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        preferences,
        guestStatus,
        loading,
        isGuest,
        login,
        adminLogin,
        register,
        logout,
        logoutAll,
        refreshUser,
        refreshGuestStatus,
        setGuestStatus,
        continueAsGuest,
        transferGuestChat,
        dismissGuestChat,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}

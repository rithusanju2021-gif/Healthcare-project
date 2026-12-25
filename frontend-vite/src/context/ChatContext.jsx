import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest } from "../services/api";
import { newSessionId } from "../utils/format";
import { useAuth } from "./AuthContext";

const ChatContext = createContext(null);

export function ChatProvider({ children }) {
  const { user, loading, setGuestStatus } = useAuth();
  // Persists in React memory across page & language switches (never resets chat on language change!)
  const [sessionId, setSessionId] = useState(() => newSessionId());
  const [messages, setMessages] = useState([]);
  const [hydrated, setHydrated] = useState(false);

  const hydrateGuestConversation = useCallback(async () => {
    try {
      const data = await apiRequest("/api/guest/conversation");
      if (data.guest) setGuestStatus(data.guest);
      if (data.session_id && Array.isArray(data.messages) && data.messages.length > 0) {
        setSessionId(data.session_id);
        setMessages(
          data.messages.map((m) => ({
            role: m.role === "assistant" ? "ai" : m.role,
            content: String(m.content || "").split("\n\n*")[0].replace(/\*\*/g, "").trim(),
            emergency: Boolean(m.emergency),
          }))
        );
      }
    } catch {
      /* ignore */
    } finally {
      setHydrated(true);
    }
  }, [setGuestStatus]);

  useEffect(() => {
    if (loading || hydrated) return;
    if (!user) {
      hydrateGuestConversation();
    } else {
      setHydrated(true);
    }
  }, [loading, user, hydrated, hydrateGuestConversation]);

  const addMessage = (msg) => setMessages((prev) => [...prev, msg]);

  const clearChat = async () => {
    setMessages([]);
    setSessionId(newSessionId());
    if (!user) {
      try {
        await apiRequest("/api/guest/session", { method: "DELETE" });
      } catch {
        /* ignore */
      }
    }
  };

  return (
    <ChatContext.Provider value={{ sessionId, setSessionId, messages, setMessages, addMessage, clearChat }}>
      {children}
    </ChatContext.Provider>
  );
}

export function useChat() {
  return useContext(ChatContext);
}

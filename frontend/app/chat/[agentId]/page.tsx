"use client";

import { useParams } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";

import { API, requestJson } from "@/lib/api";

type PublicAgent = {
  id: string;
  name: string;
};

type ChatResponse = {
  reply: string;
  conversationId: string;
};

type UiMessage = {
  role: "user" | "assistant";
  content: string;
};

type ConversationSummary = {
  id: string;
  startedAt: string | null;
  messageCount: number;
  firstMessage: string;
};

type ConversationMessagesPayload = {
  messages: UiMessage[];
};

export default function ChatPage() {
  const params = useParams<{ agentId: string }>();
  const [agent, setAgent] = useState<PublicAgent | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [history, setHistory] = useState<ConversationSummary[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const stored = localStorage.getItem("token");
    if (!stored) {
      setToken(null);
      return;
    }

    async function verifyStoredToken() {
      try {
        await requestJson<{ userId: string }>(`${API.auth}/auth/verify`, {
          headers: { Authorization: `Bearer ${stored}` },
        });
        setToken(stored);
      } catch {
        localStorage.removeItem("token");
        setToken(null);
      }
    }

    void verifyStoredToken();

    if (!params.agentId) {
      return;
    }
    const key = `anon-session-${params.agentId}`;
    const existing = localStorage.getItem(key);
    if (existing) {
      setSessionId(existing);
      return;
    }
    const newId = crypto.randomUUID();
    localStorage.setItem(key, newId);
    setSessionId(newId);
  }, [params.agentId]);

  useEffect(() => {
    if (!params.agentId) {
      return;
    }

    async function loadAgent() {
      const data = await requestJson<PublicAgent>(`${API.agent}/agents/public/${params.agentId}`);
      setAgent(data);
    }

    void loadAgent();
  }, [params.agentId]);

  useEffect(() => {
    if (!token || !params.agentId) {
      setHistory([]);
      return;
    }

    async function loadHistory() {
      setHistoryLoading(true);
      try {
        const data = await requestJson<ConversationSummary[]>(`${API.chat}/conversations/public/${params.agentId}/mine`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        setHistory(data);
      } catch {
        setHistory([]);
      } finally {
        setHistoryLoading(false);
      }
    }

    void loadHistory();
  }, [token, params.agentId]);

  async function openConversation(targetConversationId: string) {
    if (!token) {
      return;
    }

    try {
      const payload = await requestJson<ConversationMessagesPayload>(
        `${API.chat}/conversations/public/${targetConversationId}/messages`,
        {
          headers: { Authorization: `Bearer ${token}` },
        },
      );

      setConversationId(targetConversationId);
      setMessages(payload.messages);
    } catch {
      setMessages((prev) => [...prev, { role: "assistant", content: "Unable to load this conversation." }]);
    }
  }

  async function onSend(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!message.trim() || !params.agentId || loading) {
      return;
    }

    const userInput = message.trim();
    setMessage("");
    setLoading(true);
    setMessages((prev) => [...prev, { role: "user", content: userInput }]);

    try {
      const data = await requestJson<ChatResponse>(`${API.chat}/chat`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : undefined,
        body: JSON.stringify({
          agentId: params.agentId,
          message: userInput,
          conversationId,
          contextMessages: messages.slice(-10),
          sessionId,
        }),
      });

      if (data.conversationId) {
        setConversationId(data.conversationId);
        if (token && params.agentId) {
          try {
            const refreshed = await requestJson<ConversationSummary[]>(`${API.chat}/conversations/public/${params.agentId}/mine`, {
              headers: { Authorization: `Bearer ${token}` },
            });
            setHistory(refreshed);
          } catch {
            // Keep chat flow responsive even if history refresh fails.
          }
        }
      }
      setMessages((prev) => [...prev, { role: "assistant", content: data.reply }]);
    } catch {
      setMessages((prev) => [...prev, { role: "assistant", content: "I am having trouble right now. Please try again." }]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="chat-shell">
      <header className="row" style={{ padding: 14, borderBottom: "1px solid var(--border)" }}>
        <strong>{agent?.name ?? "Agent"}</strong>
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <span className="small">{token ? "Logged in: history saved" : "Anonymous: history not saved"}</span>
          {!token ? (
            <button className="btn-ghost" onClick={() => (window.location.href = "/login")}>Login</button>
          ) : null}
        </div>
      </header>
      {token ? (
        <section style={{ borderBottom: "1px solid var(--border)", padding: 12 }}>
          <p className="small" style={{ marginBottom: 8 }}>
            Your past conversations for this agent
          </p>
          {historyLoading ? <p className="small">Loading conversations...</p> : null}
          {!historyLoading && history.length === 0 ? <p className="small">No saved conversation yet.</p> : null}
          {!historyLoading && history.length > 0 ? (
            <div className="grid" style={{ gap: 8 }}>
              {history.slice(0, 8).map((item) => (
                <button
                  key={item.id}
                  className="btn-ghost"
                  style={{ textAlign: "left" }}
                  onClick={() => void openConversation(item.id)}
                >
                  <strong>{item.startedAt ? new Date(item.startedAt).toLocaleString() : "Conversation"}</strong>
                  <div className="small">{item.messageCount} messages</div>
                  <div className="small">{item.firstMessage || "No preview"}</div>
                </button>
              ))}
            </div>
          ) : null}
        </section>
      ) : null}
      <section className="chat-messages">
        {messages.length === 0 ? <p className="small">Start the conversation.</p> : null}
        {messages.map((item, idx) => (
          <div key={`${item.role}-${idx}`} className={`bubble ${item.role}`}>
            {item.content}
          </div>
        ))}
        {loading ? <div className="bubble assistant">Typing...</div> : null}
      </section>
      <form onSubmit={onSend} className="row" style={{ borderTop: "1px solid var(--border)", padding: 12 }}>
        <input value={message} onChange={(e) => setMessage(e.target.value)} placeholder="Type your message" />
        <button className="btn-primary" disabled={loading || !message.trim()}>
          Send
        </button>
      </form>
    </main>
  );
}

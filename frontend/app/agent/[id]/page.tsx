"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { API, requestJson } from "@/lib/api";

type Analytics = {
  totalConversations: number;
  totalMessages: number;
  lastActivity: string | null;
};

type Conversation = {
  id: string;
  startedAt: string;
  messageCount: number;
  firstMessage: string;
  chatterUserId?: string | null;
  chatterEmail?: string | null;
  visitor?: string | null;
};

type Message = {
  role: "user" | "assistant";
  content: string;
  createdAt: string;
};

export default function AgentDetailPage() {
  const params = useParams<{ id: string }>();
  const [token, setToken] = useState<string | null>(null);
  const [analytics, setAnalytics] = useState<Analytics | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [messages, setMessages] = useState<Record<string, Message[]>>({});
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const headers = useMemo(() => ({ Authorization: `Bearer ${token}` }), [token]);

  useEffect(() => {
    const stored = localStorage.getItem("token");
    if (!stored) {
      window.location.href = "/login";
      return;
    }
    setToken(stored);
  }, []);

  useEffect(() => {
    if (!token || !params.id) {
      return;
    }

    async function load() {
      try {
        const [analyticsData, convos] = await Promise.all([
          requestJson<Analytics>(`${API.agent}/agents/${params.id}/analytics`, { headers }),
          requestJson<Conversation[]>(`${API.chat}/conversations/${params.id}`, { headers }),
        ]);

        setAnalytics(analyticsData);
        setConversations(convos);
        setError(null);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load agent history");
      } finally {
        setLoading(false);
      }
    }

    void load();
  }, [token, params.id, headers]);

  async function toggleMessages(conversationId: string) {
    if (!token || messages[conversationId]) {
      return;
    }

    try {
      const payload = await requestJson<{ messages: Message[] }>(`${API.chat}/conversations/${conversationId}/messages`, {
        headers,
      });

      setMessages((prev) => ({ ...prev, [conversationId]: payload.messages }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conversation messages");
    }
  }

  async function refreshData() {
    if (!token || !params.id) {
      return;
    }
    setLoading(true);
    try {
      const [analyticsData, convos] = await Promise.all([
        requestJson<Analytics>(`${API.agent}/agents/${params.id}/analytics`, { headers }),
        requestJson<Conversation[]>(`${API.chat}/conversations/${params.id}`, { headers }),
      ]);
      setAnalytics(analyticsData);
      setConversations(convos);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to refresh");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="container grid" style={{ gap: 20 }}>
      <div className="row">
        <h1 style={{ margin: 0 }}>Agent Detail</h1>
        <Link href="/dashboard" className="btn-ghost">
          Back
        </Link>
      </div>

      {error ? <div className="card">{error}</div> : null}
      <button className="btn-ghost" onClick={() => void refreshData()} disabled={loading}>
        {loading ? "Loading..." : "Refresh"}
      </button>

      <section className="card grid grid-3">
        <div>
          <p className="small">Total Conversations</p>
          <h2>{analytics?.totalConversations ?? 0}</h2>
        </div>
        <div>
          <p className="small">Total Messages</p>
          <h2>{analytics?.totalMessages ?? 0}</h2>
        </div>
        <div>
          <p className="small">Last Activity</p>
          <h2 style={{ fontSize: 16 }}>{analytics?.lastActivity ? new Date(analytics.lastActivity).toLocaleString() : "-"}</h2>
        </div>
      </section>

      <section className="grid" style={{ gap: 10 }}>
        <h2>Conversations</h2>
        {conversations.length === 0 ? <div className="card">No conversations yet.</div> : null}
        {conversations.map((conversation) => (
          <article key={conversation.id} className="card grid" style={{ gap: 8 }}>
            <div className="row">
              <div>
                <strong>{new Date(conversation.startedAt).toLocaleString()}</strong>
                <p className="small">{conversation.messageCount} messages</p>
                <p className="small">
                  User: {conversation.chatterEmail ?? "anonymous/unknown"}
                </p>
                <p className="small">Visitor: {conversation.visitor ?? "n/a"}</p>
              </div>
              <button className="btn-ghost" onClick={() => void toggleMessages(conversation.id)}>
                {messages[conversation.id] ? "Loaded" : "Load messages"}
              </button>
            </div>
            <p className="small">{conversation.firstMessage}</p>
            {messages[conversation.id]?.map((message, idx) => (
              <div key={`${conversation.id}-${idx}`} className={`bubble ${message.role}`}>
                {message.content}
              </div>
            ))}
          </article>
        ))}
      </section>
    </main>
  );
}

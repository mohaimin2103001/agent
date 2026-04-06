"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { API, requestJson } from "@/lib/api";

type Profile = {
  userId: string;
  email: string;
  role: "user" | "admin";
};

type AdminAgent = {
  id: string;
  name: string;
  ownerUserId: string;
  model: string;
  createdAt: string | null;
  analytics: {
    totalConversations: number;
    totalMessages: number;
    lastActivity: string | null;
  };
};

type AdminConversation = {
  conversationId: string;
  agentId: string;
  startedAt: string | null;
  chatterUserId: string | null;
  chatterEmail: string | null;
  visitor: string | null;
  messageCount: number;
  messages: Array<{ role: string; content: string; createdAt: string | null }>;
};

type AdminUser = {
  id: string;
  email: string;
  role: "user" | "admin";
  createdAt: string | null;
};

export default function AdminPage() {
  const [token, setToken] = useState<string | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [agents, setAgents] = useState<AdminAgent[]>([]);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [activity, setActivity] = useState<AdminConversation[]>([]);
  const [error, setError] = useState<string | null>(null);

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
    if (!token) {
      return;
    }

    async function load() {
      try {
        const me = await requestJson<Profile>(`${API.auth}/auth/verify`, { headers });
        setProfile(me);
        if (me.role !== "admin") {
          setError("Admin access required.");
          return;
        }

        const [agentData, activityData, usersData] = await Promise.all([
          requestJson<AdminAgent[]>(`${API.agent}/admin/agents`, { headers }),
          requestJson<AdminConversation[]>(`${API.chat}/admin/activity`, { headers }),
          requestJson<AdminUser[]>(`${API.auth}/auth/users`, { headers }),
        ]);

        setAgents(agentData);
        setActivity(activityData);
        setUsers(usersData);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load admin data");
      }
    }

    void load();
  }, [token, headers]);

  if (error) {
    return (
      <main className="container grid" style={{ gap: 16 }}>
        <div className="row">
          <h1 style={{ margin: 0 }}>Admin Monitor</h1>
          <Link href="/dashboard" className="btn-ghost">
            Back
          </Link>
        </div>
        <div className="card">{error}</div>
      </main>
    );
  }

  return (
    <main className="container grid" style={{ gap: 16 }}>
      <div className="row">
        <h1 style={{ margin: 0 }}>Admin Monitor</h1>
        <Link href="/dashboard" className="btn-ghost">
          Back
        </Link>
      </div>

      <section className="card grid" style={{ gap: 10 }}>
        <h2 style={{ margin: 0 }}>Admin Identity</h2>
        <div className="small">{profile ? `${profile.email} (${profile.role})` : "Loading..."}</div>
      </section>

      <section className="card grid" style={{ gap: 10 }}>
        <h2 style={{ margin: 0 }}>All Agents Overview</h2>
        {agents.length === 0 ? <div className="small">No agents found.</div> : null}
        {agents.map((agent) => (
          <div key={agent.id} className="card" style={{ padding: 12 }}>
            <div className="row">
              <strong>{agent.name}</strong>
              <span className="badge">{agent.model}</span>
            </div>
            <p className="small" style={{ marginTop: 6 }}>
              Agent: {agent.id}
            </p>
            <p className="small">Owner User: {agent.ownerUserId}</p>
            <p className="small">
              Conversations: {agent.analytics.totalConversations} | Messages: {agent.analytics.totalMessages}
            </p>
          </div>
        ))}
      </section>

      <section className="card grid" style={{ gap: 10 }}>
        <h2 style={{ margin: 0 }}>Users</h2>
        {users.length === 0 ? <div className="small">No users found.</div> : null}
        {users.map((user) => (
          <div key={user.id} className="card" style={{ padding: 12 }}>
            <div className="row">
              <strong>{user.email}</strong>
              <span className="badge">{user.role}</span>
            </div>
            <p className="small" style={{ marginTop: 6 }}>
              User ID: {user.id}
            </p>
            <p className="small">Created: {user.createdAt ? new Date(user.createdAt).toLocaleString() : "-"}</p>
          </div>
        ))}
      </section>

      <section className="card grid" style={{ gap: 10 }}>
        <h2 style={{ margin: 0 }}>Recent Activity</h2>
        {activity.length === 0 ? <div className="small">No tracked activity yet.</div> : null}
        {activity.map((row) => (
          <article key={row.conversationId} className="card" style={{ padding: 12 }}>
            <p className="small">Conversation: {row.conversationId}</p>
            <p className="small">Agent: {row.agentId}</p>
            <p className="small">
              Actor: {row.chatterEmail ?? "unknown"} | Visitor: {row.visitor ?? "n/a"} | Messages: {row.messageCount}
            </p>
            {row.messages.map((message, idx) => (
              <div key={`${row.conversationId}-${idx}`} className={`bubble ${message.role === "assistant" ? "assistant" : "user"}`}>
                {message.content}
              </div>
            ))}
          </article>
        ))}
      </section>
    </main>
  );
}

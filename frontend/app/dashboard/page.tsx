"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { Toast } from "@/components/toast";
import { API, requestJson } from "@/lib/api";

type Agent = {
  id: string;
  name: string;
  system_prompt: string;
  temperature: number;
  model: string;
  webhook_url?: string | null;
  created_at?: string;
};

type AgentListData = { agents: Agent[] };
type ApiKeyData = { hasKey: boolean; createdAt?: string | null };
type CreateAgentData = { agent: Agent };
type ApiKeyCreateData = { key: string };
type WebhookTestData = {
  success: boolean;
  statusCode: number | null;
  message: string;
  destination: string;
};
type ProviderState = { status: "up" | "down" | "rate_limited"; detail: string };
type ProviderHealth = { openrouter: ProviderState; gemini: ProviderState };
type AuthProfile = { userId: string; email: string; role: "user" | "admin" };

const MODELS = [
  { label: "OpenAI gpt-oss-120b", value: "openai/gpt-oss-120b" },
  { label: "Google Gemini 2.0 Flash", value: "google/gemini-2.0-flash" },
];

export default function DashboardPage() {
  const [token, setToken] = useState<string | null>(null);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [keyInfo, setKeyInfo] = useState<ApiKeyData>({ hasKey: false });
  const [newRawKey, setNewRawKey] = useState<string>("");
  const [providerHealth, setProviderHealth] = useState<ProviderHealth | null>(null);
  const [profile, setProfile] = useState<AuthProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [embedAgentId, setEmbedAgentId] = useState<string | null>(null);
  const [embedTag, setEmbedTag] = useState<string>("");
  const [testingWebhookByAgent, setTestingWebhookByAgent] = useState<Record<string, boolean>>({});
  const [toast, setToast] = useState<{ message: string; type: "success" | "error" } | null>(null);

  const [name, setName] = useState("");
  const [systemPrompt, setSystemPrompt] = useState("You are a helpful assistant.");
  const [temperature, setTemperature] = useState(0.7);
  const [model, setModel] = useState(MODELS[0].value);
  const [webhookUrl, setWebhookUrl] = useState("");

  const authHeaders = useMemo(() => ({ Authorization: `Bearer ${token}` }), [token]);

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
        const [agentPayload, keyPayload, me] = await Promise.all([
          requestJson<AgentListData>(`${API.agent}/agents`, { headers: authHeaders }),
          requestJson<ApiKeyData>(`${API.agent}/apikeys`, { headers: authHeaders }),
          requestJson<AuthProfile>(`${API.auth}/auth/verify`, { headers: authHeaders }),
        ]);
        setAgents(agentPayload.agents);
        setKeyInfo(keyPayload);
        setProfile(me);
      } catch (error) {
        const message = error instanceof Error ? error.message : "Failed to load dashboard";
        setToast({ message, type: "error" });
      } finally {
        setLoading(false);
      }
    }

    void load();
  }, [token, authHeaders]);

  useEffect(() => {
    if (!token) {
      return;
    }

    async function loadProviderHealth() {
      try {
        const health = await requestJson<ProviderHealth>(`${API.chat}/health/providers`);
        setProviderHealth(health);
      } catch {
        setProviderHealth(null);
      }
    }

    void loadProviderHealth();
  }, [token]);

  async function createAgent() {
    if (!token) {
      return;
    }
    setSaving(true);

    try {
      const payload = await requestJson<CreateAgentData>(`${API.agent}/agents`, {
        method: "POST",
        headers: authHeaders,
        body: JSON.stringify({
          name,
          system_prompt: systemPrompt,
          temperature,
          model,
          webhook_url: webhookUrl || null,
        }),
      });

      setAgents((prev) => [payload.agent, ...prev]);
      setName("");
      setSystemPrompt("You are a helpful assistant.");
      setTemperature(0.7);
      setModel(MODELS[0].value);
      setWebhookUrl("");
      setToast({ message: "Agent created", type: "success" });
    } catch (error) {
      const message = error instanceof Error ? error.message : "Could not create agent";
      setToast({ message, type: "error" });
    } finally {
      setSaving(false);
    }
  }

  async function deleteAgent(agentId: string) {
    if (!token) {
      return;
    }

    try {
      await fetch(`${API.agent}/agents/${agentId}`, {
        method: "DELETE",
        headers: authHeaders,
      });
      setAgents((prev) => prev.filter((agent) => agent.id !== agentId));
      setToast({ message: "Agent deleted", type: "success" });
    } catch {
      setToast({ message: "Could not delete agent", type: "error" });
    }
  }

  async function generateApiKey() {
    if (!token) {
      return;
    }

    try {
      const payload = await requestJson<ApiKeyCreateData>(`${API.agent}/apikeys`, {
        method: "POST",
        headers: authHeaders,
      });
      setNewRawKey(payload.key);
      setKeyInfo({ hasKey: true, createdAt: new Date().toISOString() });
      setToast({ message: "API key generated. Copy it now.", type: "success" });
    } catch (error) {
      const message = error instanceof Error ? error.message : "API key generation failed";
      setToast({ message, type: "error" });
    }
  }

  async function testWebhook(agentId: string) {
    if (!token) {
      return;
    }

    setTestingWebhookByAgent((prev) => ({ ...prev, [agentId]: true }));
    try {
      const result = await requestJson<WebhookTestData>(`${API.agent}/agents/${agentId}/webhook-test`, {
        method: "POST",
        headers: authHeaders,
      });

      if (result.success) {
        setToast({
          message: `Webhook success (${result.statusCode ?? "n/a"}) to ${result.destination}`,
          type: "success",
        });
      } else {
        setToast({
          message: `Webhook failed (${result.statusCode ?? "n/a"}): ${result.message}`,
          type: "error",
        });
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : "Webhook test failed";
      setToast({ message, type: "error" });
    } finally {
      setTestingWebhookByAgent((prev) => ({ ...prev, [agentId]: false }));
    }
  }

  function openEmbedTag(agentId: string) {
    const origin = typeof window !== "undefined" ? window.location.origin : "http://localhost:3100";
    const tag = `<script src="${origin}/embed-agent.js" data-agent-id="${agentId}" data-title="Chat with us"><\/script>`;
    setEmbedAgentId(agentId);
    setEmbedTag(tag);
  }

  async function copyEmbedTag() {
    if (!embedTag) {
      return;
    }
    try {
      await navigator.clipboard.writeText(embedTag);
      setToast({ message: "Embed tag copied", type: "success" });
    } catch {
      setToast({ message: "Could not copy tag", type: "error" });
    }
  }

  if (loading) {
    return <main className="container">Loading dashboard...</main>;
  }

  function statusTone(status: ProviderState["status"]): string {
    if (status === "up") {
      return "#7cf2b3";
    }
    if (status === "rate_limited") {
      return "#ffd479";
    }
    return "#ff8d9a";
  }

  return (
    <main className="container grid" style={{ gap: 22 }}>
      <section className="card">
        <div className="row">
          <h1 style={{ margin: 0 }}>Dashboard</h1>
          <div className="row" style={{ justifyContent: "flex-end" }}>
            {profile?.role === "admin" ? (
              <Link className="btn-ghost" href="/admin">
                Admin Monitor
              </Link>
            ) : null}
            <button className="btn-ghost" onClick={() => (window.location.href = "/login")}>Logout</button>
          </div>
        </div>
        <p className="small">Create agents, rotate API keys, and monitor conversations.</p>
      </section>

      <section className="card grid" style={{ gap: 8 }}>
        <h2 style={{ margin: 0 }}>Provider Health</h2>
        {!providerHealth ? <p className="small">Provider health unavailable.</p> : null}
        {providerHealth ? (
          <>
            <div className="row">
              <span>OpenRouter</span>
              <span style={{ color: statusTone(providerHealth.openrouter.status), textTransform: "capitalize" }}>
                {providerHealth.openrouter.status.replace("_", " ")} ({providerHealth.openrouter.detail})
              </span>
            </div>
            <div className="row">
              <span>Gemini</span>
              <span style={{ color: statusTone(providerHealth.gemini.status), textTransform: "capitalize" }}>
                {providerHealth.gemini.status.replace("_", " ")} ({providerHealth.gemini.detail})
              </span>
            </div>
          </>
        ) : null}
      </section>

      <section className="card grid">
        <h2 style={{ margin: 0 }}>API Key</h2>
        <p className="small">{keyInfo.hasKey ? "An API key is active." : "No API key yet."}</p>
        <button className="btn-primary" onClick={generateApiKey}>Generate / Rotate API Key</button>
        {newRawKey ? <input value={newRawKey} readOnly onFocus={(e) => e.currentTarget.select()} /> : null}
      </section>

      <section className="card grid" style={{ gap: 12 }}>
        <h2 style={{ margin: 0 }}>Create Agent</h2>
        <input placeholder="Agent name" value={name} onChange={(e) => setName(e.target.value)} />
        <textarea value={systemPrompt} onChange={(e) => setSystemPrompt(e.target.value)} />
        <label className="small">Temperature: {temperature.toFixed(1)}</label>
        <input
          type="range"
          min={0}
          max={1}
          step={0.1}
          value={temperature}
          onChange={(e) => setTemperature(Number(e.target.value))}
        />
        <select value={model} onChange={(e) => setModel(e.target.value)}>
          {MODELS.map((item) => (
            <option value={item.value} key={item.value}>
              {item.label}
            </option>
          ))}
        </select>
        <input
          placeholder="Webhook URL (optional)"
          value={webhookUrl}
          onChange={(e) => setWebhookUrl(e.target.value)}
        />
        <button className="btn-primary" onClick={createAgent} disabled={saving || !name.trim()}>
          {saving ? "Saving..." : "Create Agent"}
        </button>
      </section>

      <section>
        <h2>Your Agents</h2>
        {agents.length === 0 ? (
          <div className="card">No agents yet. Create your first one above.</div>
        ) : (
          <div className="grid grid-3">
            {agents.map((agent) => (
              <article key={agent.id} className="card grid agent-card" style={{ gap: 10 }}>
                <div className="row agent-card-header">
                  <h3 style={{ margin: 0 }}>{agent.name}</h3>
                  <span className="badge">{agent.model}</span>
                </div>
                <p className="small" style={{ margin: 0 }}>
                  {agent.system_prompt.slice(0, 120)}
                </p>
                <div className="agent-card-actions">
                  <Link className="btn-ghost" href={`/agent/${agent.id}`}>
                    Open
                  </Link>
                  <Link className="btn-ghost" href={`/chat/${agent.id}`}>
                    Chat
                  </Link>
                  <button
                    className="btn-ghost"
                    onClick={() => void testWebhook(agent.id)}
                    disabled={Boolean(testingWebhookByAgent[agent.id])}
                  >
                    {testingWebhookByAgent[agent.id] ? "Testing..." : "Test Webhook"}
                  </button>
                  <button className="btn-ghost" onClick={() => openEmbedTag(agent.id)}>
                    HTML Tag
                  </button>
                  <button className="btn-danger" onClick={() => void deleteAgent(agent.id)}>
                    Delete
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      {embedAgentId ? (
        <section className="card grid" style={{ gap: 10 }}>
          <div className="row">
            <h2 style={{ margin: 0 }}>Embed HTML Tag</h2>
            <button className="btn-ghost" onClick={() => setEmbedAgentId(null)}>
              Close
            </button>
          </div>
          <p className="small">
            Paste this inside the body section of any website page. It will show a floating chat button for this agent.
          </p>
          <textarea value={embedTag} readOnly rows={4} onFocus={(e) => e.currentTarget.select()} />
          <button className="btn-primary" onClick={() => void copyEmbedTag()}>
            Copy Tag
          </button>
        </section>
      ) : null}

      {toast ? <Toast message={toast.message} type={toast.type} onClose={() => setToast(null)} /> : null}
    </main>
  );
}

"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";

import { Toast } from "@/components/toast";
import { API, requestJson } from "@/lib/api";

type AuthData = { token: string };

export default function SignupPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [toast, setToast] = useState<{ message: string; type: "success" | "error" } | null>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);

    try {
      const data = await requestJson<AuthData>(`${API.auth}/auth/signup`, {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });

      localStorage.setItem("token", data.token);
      setToast({ message: "Account created", type: "success" });
      router.push("/dashboard");
    } catch (error) {
      const message = error instanceof Error ? error.message : "Signup failed";
      setToast({ message, type: "error" });
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="form-wrap card">
      <h1>Create Account</h1>
      <p className="small">Set up your workspace for embeddable AI agents.</p>
      <form onSubmit={onSubmit} className="grid" style={{ marginTop: 14 }}>
        <input type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} required />
        <input
          type="password"
          placeholder="Password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          minLength={6}
        />
        <button className="btn-primary" disabled={loading}>
          {loading ? "Creating..." : "Sign Up"}
        </button>
      </form>
      <p className="small" style={{ marginTop: 12 }}>
        Already have an account? <Link href="/login">Login</Link>
      </p>
      {toast ? <Toast message={toast.message} type={toast.type} onClose={() => setToast(null)} /> : null}
    </main>
  );
}

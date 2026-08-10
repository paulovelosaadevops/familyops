"use client";

import { useEffect, useState } from "react";

type ApiHealth = {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  database: "connected";
};

type ConnectionState = "checking" | "online" | "offline";

const apiUrl =
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000/api/v1";

export default function Home() {
  const [connectionState, setConnectionState] =
    useState<ConnectionState>("checking");
  const [health, setHealth] = useState<ApiHealth | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    async function checkApi() {
      try {
        const response = await fetch(`${apiUrl}/health`, {
          signal: controller.signal,
          cache: "no-store",
        });

        if (!response.ok) {
          throw new Error(`A API respondeu com status ${response.status}.`);
        }

        const data: ApiHealth = await response.json();

        setHealth(data);
        setConnectionState("online");
      } catch (error) {
        if (error instanceof Error && error.name === "AbortError") {
          return;
        }

        setHealth(null);
        setConnectionState("offline");
      }
    }

    void checkApi();

    return () => controller.abort();
  }, []);

  const statusLabel = {
    checking: "Verificando serviços",
    online: "Todos os serviços estão disponíveis",
    offline: "Não foi possível acessar a API",
  }[connectionState];

  return (
    <main className="page-shell">
      <div className="ambient ambient-one" />
      <div className="ambient ambient-two" />

      <section className="content">
        <header className="brand">
          <div className="brand-mark" aria-hidden="true">
            F
          </div>

          <div>
            <p className="brand-name">FamilyOps</p>
            <p className="brand-description">
              O sistema operacional da sua família
            </p>
          </div>
        </header>

        <div className="hero">
          <p className="eyebrow">FUNDAÇÃO TÉCNICA</p>

          <h1>
            A rotina da sua família,
            <span> organizada em um só lugar.</span>
          </h1>

          <p className="hero-description">
            Tarefas, compromissos, dependentes e informações importantes em um
            espaço familiar privado e compartilhado.
          </p>
        </div>

        <article className="status-card">
          <div className="status-heading">
            <div
              className={`status-indicator status-indicator-${connectionState}`}
              aria-hidden="true"
            />

            <div>
              <p className="status-title">Estado do sistema</p>
              <p className="status-message">{statusLabel}</p>
            </div>
          </div>

          <div className="status-grid">
            <div className="status-item">
              <span>Aplicação web</span>
              <strong>Disponível</strong>
            </div>

            <div className="status-item">
              <span>API</span>
              <strong>
                {connectionState === "checking"
                  ? "Verificando"
                  : connectionState === "online"
                    ? health?.service
                    : "Indisponível"}
              </strong>
            </div>

            <div className="status-item">
              <span>PostgreSQL</span>
              <strong>
                {connectionState === "online" &&
                health?.database === "connected"
                  ? "Conectado"
                  : connectionState === "checking"
                    ? "Verificando"
                    : "Sem conexão"}
              </strong>
            </div>

            <div className="status-item">
              <span>Versão da API</span>
              <strong>{health?.version ?? "—"}</strong>
            </div>
          </div>
        </article>

        <footer>
          Nenhum dado fictício foi carregado. A plataforma está pronta para
          receber a autenticação real.
        </footer>
      </section>
    </main>
  );
}
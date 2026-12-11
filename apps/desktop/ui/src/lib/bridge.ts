export type CoreHealth = {
  ok: boolean;
  detail: string;
};

export type ToolMetadata = {
  name: string;
  risk: string;
  category: string;
  platforms?: string[];
};

export type BridgeInfo = {
  ok: boolean;
  service: string;
  version: string;
  autonomy: string;
  workspace: string;
  tools: number;
  code?: boolean;
};

export type SessionInfo = {
  session_id: string;
  title: string;
  created_at: number;
  updated_at: number;
  message_count: number;
};

export type SessionMessage = {
  id: string;
  role: string;
  content: string;
  ts: number;
};

export type SessionDetail = {
  session: SessionInfo;
  messages: SessionMessage[];
};

export type DirEntry = {
  name: string;
  path: string;
  type: "file" | "dir" | "link" | "other";
  size: number;
  mtime: number;
};

export type DirListing = {
  path: string;
  entries: DirEntry[];
  truncated: boolean;
};

/**
 * Contrato da ponte entre a UI e o composition root Python.
 *
 * A execução sempre passa pelo AgentCore/PolicyEngine/auditoria do lado Python;
 * a UI recebe apenas metadados e resultados JSON.
 */
export interface DesktopCoreBridge {
  health(): Promise<CoreHealth>;
  info(): Promise<BridgeInfo>;
  listTools(): Promise<readonly ToolMetadata[]>;
  runTool(name: string, args?: Record<string, unknown>): Promise<unknown>;
  listSessions(): Promise<readonly SessionInfo[]>;
  createSession(title?: string): Promise<SessionInfo>;
  loadSession(sessionId: string): Promise<SessionDetail>;
  appendMessage(
    sessionId: string,
    role: string,
    content: string,
  ): Promise<SessionMessage>;
  renameSession(sessionId: string, title: string): Promise<SessionInfo>;
  deleteSession(sessionId: string): Promise<void>;
}

export type BridgeLocation = {
  url: string;
  token: string;
};

export const BRIDGE_PENDING =
  "Ponte não configurada. Inicie `python -m apps.desktop.bridge` e defina " +
  "VITE_MAUXSI_BRIDGE_URL/VITE_MAUXSI_BRIDGE_TOKEN (ou use o app Tauri com " +
  "MAUXSI_BRIDGE_URL/MAUXSI_BRIDGE_TOKEN). Nenhuma ferramenta é executada sem ponte.";

let resolveError: string | null = null;

export function getBridgeResolveError(): string | null {
  return resolveError;
}

function isTauriRuntime(): boolean {
  const alvo = window as unknown as {
    __TAURI_INTERNALS__?: unknown;
    __TAURI__?: unknown;
  };
  return Boolean(alvo.__TAURI_INTERNALS__ || alvo.__TAURI__);
}

function parseJson(texto: string): unknown {
  if (!texto) {
    return null;
  }
  try {
    return JSON.parse(texto);
  } catch {
    return null;
  }
}

export function createHttpBridge(url: string, token: string): DesktopCoreBridge {
  const base = url.replace(/\/+$/, "");

  async function request<T>(path: string, init?: RequestInit): Promise<T> {
    const headers: Record<string, string> = {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      ...(init?.headers as Record<string, string> | undefined),
    };
    const resposta = await fetch(`${base}${path}`, {
      ...init,
      headers,
      cache: "no-store",
    });
    const texto = await resposta.text();
    const corpo = parseJson(texto);
    if (!resposta.ok) {
      const detalhe =
        corpo && typeof (corpo as { error?: unknown }).error === "string"
          ? String((corpo as { error: string }).error)
          : resposta.statusText;
      throw new Error(`HTTP ${resposta.status}: ${detalhe || "falha"}`);
    }
    return corpo as T;
  }

  function jsonBody(body: unknown): RequestInit {
    return { method: "POST", body: JSON.stringify(body ?? {}) };
  }

  return {
    async health(): Promise<CoreHealth> {
      const resposta = await request<{ ok: boolean; service?: string }>("/health");
      return {
        ok: Boolean(resposta.ok),
        detail: resposta.service ?? "mauxSI bridge",
      };
    },

    async info(): Promise<BridgeInfo> {
      return request<BridgeInfo>("/info");
    },

    async listTools(): Promise<readonly ToolMetadata[]> {
      const resposta = await request<{ tools: ToolMetadata[] }>("/tools");
      return resposta.tools;
    },

    async runTool(
      name: string,
      args?: Record<string, unknown>,
    ): Promise<unknown> {
      const resposta = await request<{ ok: boolean; result: unknown }>(
        "/run",
        jsonBody({ name, args: args ?? {} }),
      );
      return resposta.result;
    },

    async listSessions(): Promise<readonly SessionInfo[]> {
      const resposta = await request<{ sessions: SessionInfo[] }>("/sessions");
      return resposta.sessions;
    },

    async createSession(title?: string): Promise<SessionInfo> {
      const resposta = await request<{ session: SessionInfo }>(
        "/sessions",
        jsonBody({ title }),
      );
      return resposta.session;
    },

    async loadSession(sessionId: string): Promise<SessionDetail> {
      const resposta = await request<SessionDetail>(
        `/sessions/${encodeURIComponent(sessionId)}`,
      );
      return resposta;
    },

    async appendMessage(
      sessionId: string,
      role: string,
      content: string,
    ): Promise<SessionMessage> {
      const resposta = await request<{ message: SessionMessage }>(
        `/sessions/${encodeURIComponent(sessionId)}/messages`,
        jsonBody({ role, content }),
      );
      return resposta.message;
    },

    async renameSession(sessionId: string, title: string): Promise<SessionInfo> {
      const resposta = await request<{ session: SessionInfo }>(
        `/sessions/${encodeURIComponent(sessionId)}`,
        {
          method: "PATCH",
          body: JSON.stringify({ title }),
        },
      );
      return resposta.session;
    },

    async deleteSession(sessionId: string): Promise<void> {
      await request<{ ok: boolean }>(
        `/sessions/${encodeURIComponent(sessionId)}`,
        { method: "DELETE" },
      );
    },
  };
}

/**
 * Resolve a ponte em ordem de prioridade:
 * 1. `window.__MAUXSI_BRIDGE__` (injeção do shell);
 * 2. variáveis Vite (desenvolvimento no navegador);
 * 3. comando Tauri `bridge_config` (app empacotado).
 */
export async function resolveBridge(): Promise<DesktopCoreBridge | null> {
  const injetado = (window as unknown as { __MAUXSI_BRIDGE__?: BridgeLocation })
    .__MAUXSI_BRIDGE__;
  if (injetado?.url && injetado?.token) {
    return createHttpBridge(injetado.url, injetado.token);
  }

  const envUrl = import.meta.env.VITE_MAUXSI_BRIDGE_URL as string | undefined;
  const envToken = import.meta.env.VITE_MAUXSI_BRIDGE_TOKEN as string | undefined;
  if (envUrl && envToken) {
    return createHttpBridge(envUrl, envToken);
  }

  try {
    const { invoke } = await import("@tauri-apps/api/core");
    const config = await invoke<BridgeLocation>("bridge_config");
    if (config?.url && config?.token) {
      return createHttpBridge(config.url, config.token);
    }
  } catch (erro) {
    // Fora do Tauri ou comando ainda não configurado.
    if (isTauriRuntime()) {
      resolveError =
        erro instanceof Error ? erro.message : String(erro);
    }
  }
  return null;
}

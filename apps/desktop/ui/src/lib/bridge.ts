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

/**
 * Contrato da ponte entre a UI e o composition root Python.
 *
 * A execução sempre passa pelo AgentCore/PolicyEngine/auditoria do lado Python;
 * a UI recebe apenas metadados e resultados JSON.
 */
export interface DesktopCoreBridge {
  health(): Promise<CoreHealth>;
  listTools(): Promise<readonly ToolMetadata[]>;
  runTool(name: string, args?: Record<string, unknown>): Promise<unknown>;
}

export type BridgeLocation = {
  url: string;
  token: string;
};

export const BRIDGE_PENDING =
  "Ponte não configurada. Inicie `python -m apps.desktop.bridge` e defina " +
  "VITE_MAUXSI_BRIDGE_URL/VITE_MAUXSI_BRIDGE_TOKEN (ou use o app Tauri com " +
  "MAUXSI_BRIDGE_URL/MAUXSI_BRIDGE_TOKEN). Nenhuma ferramenta é executada sem ponte.";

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

  return {
    async health(): Promise<CoreHealth> {
      const resposta = await request<{ ok: boolean; service?: string }>("/health");
      return {
        ok: Boolean(resposta.ok),
        detail: resposta.service ?? "mauxSI bridge",
      };
    },

    async listTools(): Promise<readonly ToolMetadata[]> {
      const resposta = await request<{ tools: ToolMetadata[] }>("/tools");
      return resposta.tools;
    },

    async runTool(
      name: string,
      args?: Record<string, unknown>,
    ): Promise<unknown> {
      const resposta = await request<{ ok: boolean; result: unknown }>("/run", {
        method: "POST",
        body: JSON.stringify({ name, args: args ?? {} }),
      });
      return resposta.result;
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
  } catch {
    // Fora do Tauri ou comando ainda não configurado.
  }
  return null;
}

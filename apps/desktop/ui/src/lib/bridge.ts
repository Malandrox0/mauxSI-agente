export type CoreHealth = {
  ok: boolean;
  detail: string;
};

export type ToolMetadata = {
  name: string;
  risk: string;
  category: string;
};

/**
 * Contrato da ponte entre a UI e o composition root Python.
 *
 * P9.1 entrega apenas o contrato. A implementação real (REST/WebSocket local
 * com autorização) entra na P9.8; até lá `bridge` é `null` e a UI não executa
 * nenhuma ferramenta.
 */
export interface DesktopCoreBridge {
  health(): Promise<CoreHealth>;
  listTools(): Promise<readonly ToolMetadata[]>;
  runTool(name: string, args?: Record<string, unknown>): Promise<unknown>;
}

export const bridge: DesktopCoreBridge | null = null;

export const BRIDGE_PENDING =
  "Integração com o núcleo Python entra na P9.8. Nenhuma ferramenta é executada nesta tela.";

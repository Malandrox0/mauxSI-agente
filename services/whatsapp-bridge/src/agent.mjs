const DEFAULT_CORE = "http://127.0.0.1:8765";
const DEFAULT_AGENT_TIMEOUT = 120_000;

function loopback(url) {
  try {
    const parsed = new URL(url);
    return (
      (parsed.protocol === "http:" || parsed.protocol === "https:") &&
      ["127.0.0.1", "localhost", "::1", "[::1]"].includes(parsed.hostname)
    );
  } catch {
    return false;
  }
}

export function helpText(mode) {
  return [
    `mauxSI no WhatsApp (ponte ${mode})`,
    "• mauxsi <ordem>: conversa ou tarefa",
    "• /status: nucleo, agente e rascunhos",
    "• /ler <caminho> | /listar <pasta> | /buscar <texto> [pasta]",
    "• /ferramenta <nome> {json}: chama uma ferramenta do nucleo",
    "• /rascunho <chat> <texto> | /rascunhos | /aprovar <id> | /cancelar <id>",
    "• /reagir <emoji> | /botoes <texto> | <op1> | <op2> | /audio <texto>",
    "Escrita, execucao e exclusao continuam exigindo aprovacao no app.",
    "Tudo para terceiros e rascunho: nada sai sem aprovacao do dono.",
  ].join("\n");
}

export class AgentClient {
  constructor({ coreUrl = DEFAULT_CORE, agentUrl = "", timeout = DEFAULT_AGENT_TIMEOUT } = {}) {
    this.coreUrl = loopback(coreUrl) ? coreUrl.replace(/\/+$/, "") : DEFAULT_CORE;
    this.agentUrl = loopback(agentUrl) ? agentUrl.replace(/\/+$/, "") : "";
    this.timeout = timeout;
  }

  get hasAgent() {
    return Boolean(this.agentUrl);
  }

  async coreTool(name, args) {
    try {
      const resp = await fetch(`${this.coreUrl}/tool`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tool: name, args, approve: false }),
        signal: AbortSignal.timeout(30_000),
      });
      const json = await resp.json().catch(() => ({}));
      if (json.ok) return String(json.output ?? "(sem saida)");
      const erro = String(json.error ?? `HTTP ${resp.status}`);
      if (erro.includes("approval_required")) {
        return "Essa acao exige aprovacao no app. Abra o mauxSI para confirmar.";
      }
      return `Erro: ${erro}`;
    } catch {
      return "Nucleo parado. Abra o mauxSI no aparelho e toque em Iniciar nucleo.";
    }
  }

  async ask({ text, chatId, history = [] }) {
    if (!this.agentUrl) {
      return (
        "Nenhum modelo conectado nesta ponte. Abra o mauxSI e carregue um GGUF " +
        "ou configure MAUXSI_AGENT_URL para um agente local em 127.0.0.1."
      );
    }
    try {
      const resp = await fetch(`${this.agentUrl}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          chat_id: chatId,
          text,
          history: history.slice(-20),
          persona: "mini-mauricio",
        }),
        signal: AbortSignal.timeout(this.timeout),
      });
      const json = await resp.json().catch(() => ({}));
      if (!resp.ok) return `Nao consegui: ${json.error ?? `HTTP ${resp.status}`}`;
      const resposta = String(json.text ?? json.output ?? "").trim();
      return resposta || "Concluido, mas o agente nao devolveu texto.";
    } catch (erro) {
      return `Nao consegui falar com o agente: ${erro?.message ?? "erro"}`;
    }
  }
}

/**
 * Comandos diretos. Devolve {handled, text}; quando handled=false, o router
 * manda o texto livre para o agente.
 */
export async function handleCommand(text, { agent, statusText }) {
  const limpo = String(text ?? "").trim();
  const lower = limpo.toLowerCase();
  if (!limpo) return { handled: true, text: "" };
  if (lower === "/ajuda" || lower === "ajuda" || lower === "/help") {
    return { handled: true, text: helpText("baileys/cloud") };
  }
  if (lower === "/status" || lower === "status") {
    return { handled: true, text: statusText };
  }
  if (lower.startsWith("/ler ") || lower.startsWith("/read ")) {
    const caminho = limpo.slice(limpo.indexOf(" ") + 1).trim();
    return { handled: true, text: await agent.coreTool("read_file", { path: caminho }) };
  }
  if (lower.startsWith("/listar ") || lower.startsWith("/ls ")) {
    const caminho = limpo.slice(limpo.indexOf(" ") + 1).trim();
    return { handled: true, text: await agent.coreTool("list_dir", { path: caminho }) };
  }
  if (lower.startsWith("/buscar ") || lower.startsWith("/search ")) {
    const resto = limpo.slice(limpo.indexOf(" ") + 1).trim();
    const pattern = resto.split(/\s+/)[0] ?? "";
    const caminho = resto.slice(pattern.length).trim() || ".";
    return { handled: true, text: await agent.coreTool("search_text", { pattern, path: caminho }) };
  }
  if (lower.startsWith("/ferramenta ") || lower.startsWith("/tool ")) {
    const resto = limpo.slice(limpo.indexOf(" ") + 1).trim();
    const nome = resto.split(/\s+/)[0] ?? "";
    const bruto = resto.slice(nome.length).trim() || "{}";
    try {
      return { handled: true, text: await agent.coreTool(nome, JSON.parse(bruto)) };
    } catch {
      return {
        handled: true,
        text: 'JSON invalido. Exemplo: /ferramenta list_dir {"path":"."}',
      };
    }
  }
  return { handled: false, text: limpo };
}

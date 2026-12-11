import {
  DraftStore,
  draftNotice,
  extractDirectives,
  isDirect,
  isOwner,
  pickReaction,
  routeDecision,
  splitText,
  stripPrefix,
} from "./policy.mjs";
import { handleCommand } from "./agent.mjs";

/**
 * Roteador de eventos: mensagem -> agente -> resposta (direta ou rascunho).
 *
 * Nunca envia para terceiro sem aprovacao. `fromMe` e sempre ignorado, para
 * o bridge jamais responder como se fosse o dono. Reacoes do dono em um
 * aviso de rascunho (👍/❤️) aprovam o envio.
 */
export class Router {
  constructor({ config, transport, agent, drafts, notifyOwner, log = () => {} }) {
    this.config = config;
    this.transport = transport;
    this.agent = agent;
    this.drafts = drafts instanceof DraftStore ? drafts : new DraftStore(drafts);
    this.notifyOwner = notifyOwner;
    this.log = log;
    this.histories = new Map();
    this.noticeToDraft = new Map();
    this.pendingReactions = new Map();
  }

  history(chatId) {
    let lista = this.histories.get(chatId);
    if (!lista) {
      lista = [];
      this.histories.set(chatId, lista);
    }
    return lista;
  }

  remember(chatId, role, content) {
    const lista = this.history(chatId);
    lista.push({ role, content });
    while (lista.length > 30) lista.shift();
  }

  statusText() {
    const st = typeof this.transport.status === "function" ? this.transport.status() : {};
    const pendentes = this.drafts.list().length;
    return [
      this.config.enabled ? "ligado" : "desligado",
      `transporte: ${st.mode ?? this.config.mode}`,
      `conexao: ${st.connected ? "conectada" : "desconectada"}`,
      `dono: ${this.config.owner || "nao definido (terceiros viram rascunho)"}`,
      `agente: ${this.agent.hasAgent ? "configurado" : "sem modelo"}`,
      `rascunhos pendentes: ${pendentes}`,
    ].join("\n");
  }

  async onReaction(event) {
    if (event.fromMe) return;
    const dono = isOwner(this.config, event.senderId || event.chatId);
    if (dono) {
      const draftId = this.noticeToDraft.get(event.messageId);
      if (draftId && (event.emoji === "👍" || event.emoji === "❤️")) {
        const resultado = await this.approveDraft(draftId, "owner");
        this.notifyOwner?.(
          resultado.ok
            ? `Rascunho ${draftId} aprovado e enviado.`
            : `Falha ao aprovar ${draftId}: ${resultado.error}`,
        );
        return;
      }
    }
    this.pendingReactions.set(event.chatId, `${event.emoji} em ${event.messageId}`);
    this.remember(event.chatId, "user", `[reacao recebida: ${event.emoji}]`);
  }

  async handle(event) {
    if (!this.config.enabled) return;
    if (event.kind === "reaction") {
      await this.onReaction(event);
      return;
    }
    if (event.kind !== "message") return;
    if (event.fromMe) return; // nunca responde pelo dono
    if (!event.chatId || event.chatId.endsWith("@broadcast") || event.chatId === "status@broadcast") {
      return;
    }

    const decisao = routeDecision(this.config, { jid: event.chatId, text: event.text });
    if (decisao.action === "ignore") return;
    const direto = decisao.action === "direct" || isDirect(this.config, event.chatId);

    const bruto = stripPrefix(this.config, event.text);
    if (!bruto && (event.attachments ?? []).length === 0) return;

    // Comandos sao do dono. Terceiro pode conversar, mas nao executar ferramenta.
    if (!direto && bruto.trimStart().startsWith("/")) {
      await this.createDraft(event, "Comando direto so pode ser usado pelo dono do mauxSI.");
      return;
    }

    const especial = await this.handleSpecial(event, bruto, direto);
    if (especial) return;

    let resposta = "";
    const cmd = await handleCommand(bruto, {
      agent: this.agent,
      statusText: this.statusText(),
    });
    if (cmd.handled) {
      resposta = cmd.text;
    } else {
      const anexos = await this.prepareAttachments(event);
      const contexto = [];
      if (event.quoteId) contexto.push(`[respondendo a mensagem ${event.quoteId}]`);
      const reacao = this.pendingReactions.get(event.chatId);
      if (reacao) {
        contexto.push(`[reacao do usuario: ${reacao}]`);
        this.pendingReactions.delete(event.chatId);
      }
      if (anexos.length) contexto.push(anexos.join("\n"));
      if (bruto) contexto.push(bruto);
      resposta = await this.agent.ask({
        text: contexto.join("\n"),
        chatId: event.chatId,
        history: this.history(event.chatId),
      });
    }

    const { text, reaction, buttons } = extractDirectives(resposta);
    const final = text || resposta;
    if (!final && !reaction) return;

    if (!direto) {
      await this.createDraft(event, final, { buttons, kind: "text" });
      return;
    }

    this.remember(event.chatId, "user", bruto);
    this.remember(event.chatId, "assistant", final);

    if (reaction && event.id) {
      await this.transport.sendReaction(event.chatId, event.id, reaction).catch(() => {});
    }
    if (this.config.autoReaction && !reaction) {
      const auto = pickReaction(bruto);
      if (auto && event.id) {
        await this.transport.sendReaction(event.chatId, event.id, auto).catch(() => {});
      }
    }

    if (buttons.length) {
      await this.sendButtons(event.chatId, final, buttons, event.id);
    } else {
      await this.sendText(event.chatId, final, event.id);
    }
  }

  async handleSpecial(event, bruto, direto) {
    const lower = bruto.trim().toLowerCase();
    if (lower === "/rascunhos" || lower === "/pendentes") {
      if (!direto) return false;
      const lista = this.drafts.list();
      await this.sendText(
        event.chatId,
        lista.length
          ? lista
              .slice(0, 8)
              .map((d) => `${d.id} · ${d.chat_name}\n${String(d.text).slice(0, 180)}`)
              .join("\n\n")
          : "Nenhum rascunho pendente.",
        event.id,
      );
      return true;
    }
    if (lower.startsWith("/rascunho ")) {
      if (!direto) {
        await this.createDraft(event, "So o dono pode criar rascunhos.");
        return true;
      }
      const resto = bruto.slice(bruto.indexOf(" ") + 1).trim();
      const destino = resto.split(/\s+/)[0] ?? "";
      const texto = resto.slice(destino.length).trim();
      if (!destino || !texto) {
        await this.sendText(event.chatId, "Use: /rascunho <numero ou chat> <texto>", event.id);
        return true;
      }
      const draft = this.drafts.create({
        chatId: destino,
        chatName: destino,
        text: texto,
        quoteId: "",
      });
      await this.sendText(
        event.chatId,
        `Rascunho ${draft.id} guardado para ${destino}. Aprove com /aprovar ${draft.id}.`,
        event.id,
      );
      return true;
    }
    if (lower.startsWith("/aprovar ") || lower.startsWith("/enviar ")) {
      if (!direto) {
        await this.createDraft(event, "So o dono pode aprovar rascunhos.");
        return true;
      }
      const id = bruto.split(/\s+/)[1] ?? "";
      const resultado = await this.approveDraft(id, "owner");
      await this.sendText(
        event.chatId,
        resultado.ok ? `Rascunho ${id} enviado.` : `Nao enviei: ${resultado.error}`,
        event.id,
      );
      return true;
    }
    if (lower.startsWith("/cancelar ") || lower.startsWith("/descartar ")) {
      if (!direto) return true;
      const id = bruto.split(/\s+/)[1] ?? "";
      const ok = this.drafts.setStatus(id, "cancelled");
      await this.sendText(
        event.chatId,
        ok ? `Rascunho ${id} cancelado.` : `Rascunho ${id} nao existe.`,
        event.id,
      );
      return true;
    }
    if (lower.startsWith("/reagir ")) {
      if (!direto) return true;
      const emoji = bruto.slice(bruto.indexOf(" ") + 1).trim().slice(0, 8);
      if (emoji && event.quoteId) {
        await this.transport.sendReaction(event.chatId, event.quoteId, emoji).catch(() => {});
      }
      return true;
    }
    if (lower.startsWith("/botoes ")) {
      const partes = bruto
        .slice(bruto.indexOf(" ") + 1)
        .split("|")
        .map((s) => s.trim())
        .filter(Boolean);
      if (partes.length < 2) {
        await this.sendText(event.chatId, "Use: /botoes <texto> | <opcao 1> | <opcao 2>", event.id);
        return true;
      }
      if (direto) {
        await this.sendButtons(event.chatId, partes[0], partes.slice(1, 4), event.id);
      } else {
        await this.createDraft(event, partes[0], { buttons: partes.slice(1, 4) });
      }
      return true;
    }
    if (lower.startsWith("/audio ") || lower.startsWith("/voz ")) {
      const texto = bruto.slice(bruto.indexOf(" ") + 1).trim();
      if (!texto) {
        await this.sendText(event.chatId, "Use: /audio <texto>", event.id);
        return true;
      }
      if (!direto) {
        await this.createDraft(event, texto, { kind: "audio" });
        return true;
      }
      const resultado = await this.transport.sendVoice?.(event.chatId, texto, event.id);
      if (!resultado?.ok) {
        await this.sendText(event.chatId, texto, event.id);
      }
      return true;
    }
    if (lower === "/perfil") {
      await this.sendText(
        event.chatId,
        "Foto do mini Mauricio: http://127.0.0.1:8770/profile.png (a ponte precisa estar ligada).",
        event.id,
      );
      return true;
    }
    return false;
  }

  async createDraft(event, text, { buttons = [], kind = "text", mediaPath = "" } = {}) {
    if (!String(text ?? "").trim() && !mediaPath) return;
    const draft = this.drafts.create({
      chatId: event.chatId,
      chatName: event.chatName || event.chatId,
      text,
      quoteId: event.id,
      kind,
      mediaPath,
      buttons,
    });
    const aviso = draftNotice(draft);
    try {
      const envio = await this.notifyOwner?.(aviso);
      if (envio?.messageId) this.noticeToDraft.set(envio.messageId, draft.id);
    } catch {
      // sem aviso: o rascunho continua no arquivo
    }
    this.log(`rascunho ${draft.id} para ${event.chatId}`);
  }

  async approveDraft(id, by) {
    if (by !== "owner") return { ok: false, error: "aprovacao so pelo dono" };
    const draft = this.drafts.get(id);
    if (!draft) return { ok: false, error: "rascunho nao encontrado" };
    if (draft.status !== "pending") {
      return { ok: false, error: `rascunho ja foi ${draft.status}` };
    }
    try {
      let resultado;
      if (draft.media_path) {
        resultado = await this.transport.sendMediaFile(
          draft.chat_id,
          draft.media_path,
          draft.kind,
          draft.text,
          draft.quote_id,
        );
      } else if (draft.buttons?.length) {
        resultado = await this.sendButtons(
          draft.chat_id,
          draft.text,
          draft.buttons,
          draft.quote_id,
        );
      } else {
        resultado = await this.sendText(draft.chat_id, draft.text, draft.quote_id);
      }
      if (resultado?.ok !== false) {
        this.drafts.setStatus(id, "sent");
        return { ok: true, messageId: resultado?.messageId ?? "" };
      }
      this.drafts.setStatus(id, "failed");
      return { ok: false, error: resultado?.error ?? "falha no envio" };
    } catch (erro) {
      return { ok: false, error: erro?.message ?? "falha no envio" };
    }
  }

  async prepareAttachments(event) {
    const linhas = [];
    for (const anexo of event.attachments ?? []) {
      let local = "";
      try {
        local = (await this.transport.downloadAttachment?.(anexo)) ?? "";
      } catch {
        local = "";
      }
      linhas.push(
        `[anexo ${anexo.kind}: ${anexo.filename || anexo.kind} | arquivo: ${
          local || "(nao baixado)"
        }${anexo.caption ? ` | legenda: ${anexo.caption}` : ""}]`,
      );
    }
    return linhas;
  }

  async sendText(chatId, text, quoteId = "") {
    const partes = splitText(text);
    let ultimo = { ok: true };
    for (const parte of partes) {
      ultimo = await this.transport.sendText(chatId, parte, { quoteId });
      if (ultimo?.ok === false) return ultimo;
    }
    return ultimo;
  }

  async sendButtons(chatId, text, buttons, quoteId = "") {
    try {
      return await this.transport.sendButtons(chatId, { text, buttons, quoteId });
    } catch {
      return this.sendText(chatId, text + "\n" + buttons.map((b) => "• " + b).join("\n"), quoteId);
    }
  }
}

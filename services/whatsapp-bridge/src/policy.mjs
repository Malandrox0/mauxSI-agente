import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";

export const PREFIX = "mauxsi";

export function digits(value) {
  return String(value ?? "").replace(/\D+/g, "");
}

export function jidNumber(jid) {
  return String(jid ?? "").split("@")[0].split(":")[0];
}

export function sameNumber(a, b) {
  const da = digits(a);
  const db = digits(b);
  if (!da || !db) return false;
  const ca = da.replace(/^0+/, "");
  const cb = db.replace(/^0+/, "");
  if (ca === cb) return true;
  if (ca.length >= 10 && cb.length >= 10) {
    return ca.endsWith(cb) || cb.endsWith(ca);
  }
  return false;
}

export function isOwner(config, jid) {
  if (!config.owner) return false;
  if (sameNumber(config.owner, jidNumber(jid))) return true;
  return String(config.owner).trim().toLowerCase() === String(jid).trim().toLowerCase();
}

export function isAllowlisted(config, jid) {
  const alvo = String(jid ?? "").trim().toLowerCase();
  const numero = jidNumber(jid);
  return (config.allowlist ?? []).some((item) => {
    const bruto = String(item ?? "").trim().toLowerCase();
    return bruto === alvo || sameNumber(bruto, numero);
  });
}

export function isDirect(config, jid) {
  return isOwner(config, jid) || isAllowlisted(config, jid);
}

/**
 * Decide o que fazer com uma mensagem que chegou.
 * - "ignore": nao e para o mauxSI (sem prefixo e sem chat autorizado);
 * - "direct": resposta pode ir na hora (dono ou chat autorizado);
 * - "draft": resposta vira rascunho e espera aprovacao do dono.
 */
export function routeDecision(config, { jid, text }) {
  if (!jid) return { action: "ignore", reason: "sem chat" };
  if (isDirect(config, jid)) return { action: "direct" };
  const prefixo = String(config.prefix || PREFIX).toLowerCase();
  const corpo = String(text ?? "").trimStart().toLowerCase();
  if (corpo.startsWith(prefixo) || corpo.startsWith("/")) {
    return { action: "draft", reason: "terceiro com prefixo" };
  }
  return { action: "ignore", reason: "sem prefixo" };
}

export function stripPrefix(config, text) {
  const bruto = String(text ?? "").trim();
  const prefixo = String(config.prefix || PREFIX);
  if (bruto.toLowerCase().startsWith(prefixo.toLowerCase())) {
    return bruto.slice(prefixo.length).replace(/^[\s:,]+/, "").trim();
  }
  return bruto;
}

export function pickReaction(text) {
  const t = String(text ?? "").toLowerCase();
  if (/(obrigad|valeu|gratid|te amo|carinho|saudade|abra[cç])/.test(t)) return "❤️";
  if (/(haha|kkk|rsrs|engra[cç]|piada|rindo)/.test(t)) return "😂";
  if (/(beleza|combinado|fechado|confirmo|confirmado|pode ser|certo)/.test(t)) return "👍";
  if (/(conclu|termin|pronto|finaliz|deu certo)/.test(t)) return "✅";
  if (/(triste|problema|erro|falhou|quebrou)/.test(t)) return "😕";
  return "";
}

/** Extrai [[reagir:X]] e [[botoes:a|b]] do texto do agente. */
export function extractDirectives(raw) {
  let text = String(raw ?? "");
  let reaction = "";
  let buttons = [];
  const reReaction = /\[\[\s*reagir\s*:\s*([^\]\s]{1,8})\s*\]\]/gi;
  const reButtons = /\[\[\s*botoes?\s*:\s*([^\]]+)\]\]/gi;
  const rm = reReaction.exec(text);
  if (rm) reaction = rm[1];
  const bm = reButtons.exec(text);
  if (bm) {
    buttons = bm[1].split("|").map((s) => s.trim()).filter(Boolean).slice(0, 3);
  }
  text = text.replace(reReaction, "").replace(reButtons, "").trim();
  return { text, reaction, buttons };
}

export function splitText(text, limit = 3500) {
  const limpo = String(text ?? "").trim();
  if (!limpo) return [];
  if (limpo.length <= limit) return [limpo];
  const partes = [];
  let resto = limpo;
  while (resto.length > limit) {
    let corte = resto.lastIndexOf("\n", limit);
    if (corte < limit / 2) corte = resto.lastIndexOf(" ", limit);
    if (corte < limit / 2) corte = limit;
    partes.push(resto.slice(0, corte).trim());
    resto = resto.slice(corte).trim();
  }
  if (resto) partes.push(resto);
  return partes;
}

export class DraftStore {
  constructor(file) {
    this.file = file;
    this.items = [];
    this.load();
  }

  load() {
    try {
      const raw = fs.readFileSync(this.file, "utf8");
      const data = JSON.parse(raw);
      this.items = Array.isArray(data) ? data : [];
    } catch {
      this.items = [];
    }
  }

  save() {
    try {
      fs.mkdirSync(path.dirname(this.file), { recursive: true });
      fs.writeFileSync(this.file, JSON.stringify(this.items.slice(-200), null, 2));
    } catch {
      // sem persistencia: continua em memoria
    }
  }

  create({ chatId, chatName, text, quoteId = "", kind = "text", mediaPath = "", buttons = [] }) {
    const item = {
      id: "r" + crypto.randomBytes(4).toString("hex"),
      chat_id: chatId,
      chat_name: chatName || chatId,
      text: String(text ?? ""),
      quote_id: quoteId,
      kind,
      media_path: mediaPath,
      buttons,
      created_at: Date.now(),
      status: "pending",
    };
    this.items.push(item);
    while (this.items.length > 200) this.items.shift();
    this.save();
    return item;
  }

  list(includeDone = false) {
    return this.items
      .filter((item) => includeDone || item.status === "pending")
      .slice()
      .sort((a, b) => b.created_at - a.created_at);
  }

  get(id) {
    return this.items.find((item) => item.id === id) ?? null;
  }

  setStatus(id, status) {
    const item = this.get(id);
    if (!item) return null;
    item.status = status;
    this.save();
    return item;
  }

  remove(id) {
    const antes = this.items.length;
    this.items = this.items.filter((item) => item.id !== id);
    if (this.items.length !== antes) this.save();
    return this.items.length !== antes;
  }
}

export function draftNotice(draft) {
  return (
    `Rascunho ${draft.id} para ${draft.chat_name}:\n` +
    `${String(draft.text ?? "").replace(/\s+/g, " ").slice(0, 320)}\n\n` +
    `Responda /aprovar ${draft.id} ou /cancelar ${draft.id}.`
  );
}

import crypto from "node:crypto";
import path from "node:path";
import fsp from "node:fs/promises";
import { synthesize } from "./tts.mjs";

const GRAPH = "https://graph.facebook.com";

function digits(value) {
  return String(value ?? "").replace(/\D+/g, "");
}

export class CloudTransport {
  constructor({ config, dataDir, onEvent, log = () => {} }) {
    this.config = config;
    this.cloud = config.cloud ?? {};
    this.onEvent = onEvent;
    this.log = log;
    this.mediaDir = path.join(dataDir, "media-cloud");
    this.ttsDir = path.join(dataDir, "voice");
  }

  get mode() {
    return "cloud";
  }

  ready() {
    return Boolean(this.cloud.phoneNumberId && this.cloud.token);
  }

  status() {
    return {
      mode: "cloud",
      connected: this.ready(),
      qr: false,
      error: this.ready() ? "" : "Cloud API sem phoneNumberId/token",
    };
  }

  endpoint(suffix) {
    const versao = String(this.cloud.version || "v23.0").trim();
    return `${GRAPH}/${versao}/${String(this.cloud.phoneNumberId).trim()}/${suffix}`;
  }

  async request(url, { method = "GET", body, headers = {} } = {}) {
    if (!String(url).startsWith("https://")) throw new Error("Cloud API so fala HTTPS");
    const resp = await fetch(url, {
      method,
      headers: {
        Authorization: `Bearer ${this.cloud.token}`,
        Accept: "application/json",
        "User-Agent": "mauxsi-pc/1.15",
        ...headers,
      },
      body,
      signal: AbortSignal.timeout(45_000),
    });
    const texto = await resp.text();
    let json = {};
    try {
      json = texto ? JSON.parse(texto) : {};
    } catch {
      json = {};
    }
    if (!resp.ok) {
      const msg = json?.error?.message ?? texto.slice(0, 240) ?? `HTTP ${resp.status}`;
      throw new Error(msg);
    }
    return json;
  }

  async postMessage(payload) {
    return this.request(this.endpoint("messages"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  }

  async sendText(chatId, text, { quoteId = "" } = {}) {
    if (!this.ready()) return { ok: false, error: "Cloud API nao configurada" };
    const destino = digits(chatId);
    if (!destino) return { ok: false, error: "destino invalido" };
    const payload = {
      messaging_product: "whatsapp",
      recipient_type: "individual",
      to: destino,
      type: "text",
      text: { preview_url: true, body: String(text) },
    };
    if (quoteId) payload.context = { message_id: quoteId };
    try {
      const json = await this.postMessage(payload);
      return { ok: true, messageId: json?.messages?.[0]?.id ?? "" };
    } catch (erro) {
      return { ok: false, error: erro?.message ?? "falha ao enviar" };
    }
  }

  async sendReaction(chatId, messageId, emoji) {
    if (!this.ready()) return { ok: false, error: "Cloud API nao configurada" };
    if (!messageId) return { ok: false, error: "mensagem invalida" };
    try {
      const json = await this.postMessage({
        messaging_product: "whatsapp",
        recipient_type: "individual",
        to: digits(chatId),
        type: "reaction",
        reaction: { message_id: messageId, emoji: String(emoji) },
      });
      return { ok: true, messageId: json?.messages?.[0]?.id ?? "" };
    } catch (erro) {
      return { ok: false, error: erro?.message ?? "falha ao reagir" };
    }
  }

  async sendButtons(chatId, { text, buttons = [], quoteId = "" }) {
    if (!this.ready()) return { ok: false, error: "Cloud API nao configurada" };
    const opcoes = buttons.slice(0, 3);
    if (!opcoes.length) return this.sendText(chatId, text, { quoteId });
    const payload = {
      messaging_product: "whatsapp",
      recipient_type: "individual",
      to: digits(chatId),
      type: "interactive",
      interactive: {
        type: "button",
        body: { text: String(text).slice(0, 1024) },
        action: {
          buttons: opcoes.map((titulo, indice) => ({
            type: "reply",
            reply: { id: "opt_" + indice, title: String(titulo).slice(0, 20) },
          })),
        },
      },
    };
    if (quoteId) payload.context = { message_id: quoteId };
    try {
      const json = await this.postMessage(payload);
      return { ok: true, messageId: json?.messages?.[0]?.id ?? "" };
    } catch (erro) {
      return { ok: false, error: erro?.message ?? "falha ao enviar botoes" };
    }
  }

  mimeOf(filename, fallback = "application/octet-stream") {
    const ext = String(filename ?? "").split(".").pop().toLowerCase();
    const mapa = {
      jpg: "image/jpeg",
      jpeg: "image/jpeg",
      png: "image/png",
      webp: "image/webp",
      ogg: "audio/ogg",
      opus: "audio/ogg",
      mp3: "audio/mpeg",
      wav: "audio/wav",
      m4a: "audio/mp4",
      mp4: "video/mp4",
      pdf: "application/pdf",
      txt: "text/plain",
    };
    return mapa[ext] ?? fallback;
  }

  async upload(buffer, mime, filename) {
    const form = new FormData();
    form.append("messaging_product", "whatsapp");
    form.append("type", mime);
    form.append("file", new Blob([buffer], { type: mime }), filename);
    const json = await this.request(this.endpoint("media"), {
      method: "POST",
      body: form,
    });
    return json?.id ?? "";
  }

  async sendMedia(chatId, { buffer, kind, mime, filename, caption = "", quoteId = "" }) {
    if (!this.ready()) return { ok: false, error: "Cloud API nao configurada" };
    const tipo = ["image", "audio", "video", "document"].includes(kind) ? kind : "document";
    try {
      const mediaId = await this.upload(buffer, mime, filename);
      if (!mediaId) return { ok: false, error: "upload sem id" };
      const objeto = { id: mediaId };
      if (caption && tipo !== "audio") objeto.caption = String(caption).slice(0, 1000);
      if (tipo === "document") objeto.filename = filename;
      const payload = {
        messaging_product: "whatsapp",
        recipient_type: "individual",
        to: digits(chatId),
        type: tipo,
        [tipo]: objeto,
      };
      if (quoteId) payload.context = { message_id: quoteId };
      const json = await this.postMessage(payload);
      return { ok: true, messageId: json?.messages?.[0]?.id ?? "" };
    } catch (erro) {
      return { ok: false, error: erro?.message ?? "falha ao enviar midia" };
    }
  }

  async sendMediaFile(chatId, file, kind, caption = "", quoteId = "") {
    try {
      const buffer = await fsp.readFile(file);
      const mime = this.mimeOf(file, kind === "image" ? "image/jpeg" : "application/octet-stream");
      return this.sendMedia(chatId, {
        buffer,
        kind,
        mime: kind === "audio" ? mime : mime,
        filename: path.basename(file),
        caption,
        quoteId,
      });
    } catch (erro) {
      return { ok: false, error: erro?.message ?? "arquivo indisponivel" };
    }
  }

  async sendVoice(chatId, text, quoteId = "") {
    const voz = await synthesize(text, this.ttsDir);
    if (!voz) return { ok: false, error: "TTS indisponivel neste PC" };
    const buffer = await fsp.readFile(voz.file).catch(() => null);
    if (!buffer) return { ok: false, error: "falha ao gerar voz" };
    return this.sendMedia(chatId, {
      buffer,
      kind: "audio",
      mime: voz.mime,
      filename: voz.filename,
      quoteId,
    });
  }

  async downloadAttachment(anexo) {
    const id = anexo?.ref?.mediaId;
    if (!id || !this.ready()) return "";
    const meta = await this.request(this.endpoint(id));
    if (!meta?.url) return "";
    const resp = await fetch(meta.url, {
      headers: {
        Authorization: `Bearer ${this.cloud.token}`,
        "User-Agent": "mauxsi-pc/1.15",
      },
      signal: AbortSignal.timeout(60_000),
    });
    if (!resp.ok) return "";
    const buffer = Buffer.from(await resp.arrayBuffer());
    await fsp.mkdir(this.mediaDir, { recursive: true });
    const ext = this.mimeOf(anexo.filename, "bin").split("/").pop() || "bin";
    const destino = path.join(this.mediaDir, String(id).replace(/[^A-Za-z0-9_-]/g, "_") + "." + ext);
    await fsp.writeFile(destino, buffer);
    return destino;
  }

  verifySignature(raw, header) {
    const segredo = this.cloud.appSecret ?? "";
    if (!segredo) return false;
    const valor = String(header ?? "");
    if (!valor.toLowerCase().startsWith("sha256=")) return false;
    const esperado = Buffer.from(valor.slice(7).toLowerCase(), "hex");
    const calculado = crypto.createHmac("sha256", segredo).update(raw).digest();
    if (esperado.length !== calculado.length) return false;
    return crypto.timingSafeEqual(esperado, calculado);
  }

  verifyChallenge(query) {
    const modo = query.get("hub.mode") ?? "";
    const token = query.get("hub.verify_token") ?? "";
    const desafio = query.get("hub.challenge") ?? "";
    if (!this.ready() || !this.cloud.verifyToken) return null;
    if (modo !== "subscribe") return null;
    const a = Buffer.from(token);
    const b = Buffer.from(this.cloud.verifyToken);
    if (a.length !== b.length) return null;
    if (!crypto.timingSafeEqual(a, b)) return null;
    return desafio;
  }

  async handlePost(raw, signature) {
    if (!this.verifySignature(raw, signature)) return { ok: false, status: 403 };
    let payload;
    try {
      payload = JSON.parse(raw.toString("utf8"));
    } catch {
      return { ok: false, status: 400 };
    }
    const eventos = this.parseEvents(payload);
    for (const evento of eventos) {
      try {
        await this.onEvent(evento);
      } catch {
        // um evento ruim nao derruba o webhook
      }
    }
    return { ok: true, status: 200 };
  }

  parseEvents(payload) {
    const eventos = [];
    const nomes = new Map();
    for (const entry of payload?.entry ?? []) {
      for (const change of entry?.changes ?? []) {
        const value = change?.value ?? {};
        for (const contato of value.contacts ?? []) {
          if (contato?.wa_id) nomes.set(contato.wa_id, contato?.profile?.name ?? contato.wa_id);
        }
        for (const msg of value.messages ?? []) {
          const from = msg.from;
          if (!from) continue;
          if (msg.type === "reaction") {
            const alvo = msg.reaction?.message_id;
            if (alvo) {
              eventos.push({
                kind: "reaction",
                chatId: from,
                senderId: from,
                senderName: nomes.get(from) ?? from,
                messageId: alvo,
                emoji: msg.reaction?.emoji ?? "",
                fromMe: false,
              });
            }
            continue;
          }
          let text = "";
          const attachments = [];
          if (msg.type === "text") text = msg.text?.body ?? "";
          else if (msg.type === "button") text = msg.button?.text ?? "";
          else if (msg.type === "interactive") {
            text =
              msg.interactive?.button_reply?.title ??
              msg.interactive?.list_reply?.title ??
              msg.interactive?.button_reply?.id ??
              "";
          } else if (["image", "audio", "video", "document", "sticker"].includes(msg.type)) {
            const obj = msg[msg.type] ?? {};
            text = obj.caption ?? "";
            attachments.push({
              kind: msg.type === "sticker" ? "image" : msg.type,
              mime: obj.mime_type ?? "",
              filename: obj.filename ?? "",
              caption: obj.caption ?? "",
              size: Number(obj.file_size ?? 0),
              ref: { mediaId: obj.id },
            });
          } else if (msg.type === "location") {
            text = `Localizacao: ${msg.location?.latitude}, ${msg.location?.longitude} ${msg.location?.name ?? ""}`;
          }

          if (!text && !attachments.length) continue;
          eventos.push({
            kind: "message",
            id: msg.id,
            chatId: from,
            chatName: nomes.get(from) ?? from,
            senderId: from,
            senderName: nomes.get(from) ?? from,
            text: String(text).trim(),
            quoteId: msg.context?.id ?? "",
            attachments,
            isGroup: false,
            fromMe: false,
            timestamp: Number(msg.timestamp ?? 0) * 1000 || Date.now(),
          });
        }
      }
    }
    return eventos;
  }

  async start() {}

  async stop() {}
}

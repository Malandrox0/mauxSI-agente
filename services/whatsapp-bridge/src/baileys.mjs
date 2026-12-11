import path from "node:path";
import fs from "node:fs";
import fsp from "node:fs/promises";
import { synthesize } from "./tts.mjs";

const SILENT = (() => {
  const logger = {
    level: "silent",
    trace() {},
    debug() {},
    info() {},
    warn() {},
    error() {},
    fatal() {},
    child() {
      return logger;
    },
  };
  return logger;
})();

function unwrap(message) {
  if (!message) return null;
  if (message.ephemeralMessage?.message) return unwrap(message.ephemeralMessage.message);
  if (message.viewOnceMessage?.message) return unwrap(message.viewOnceMessage.message);
  if (message.viewOnceMessageV2?.message) return unwrap(message.viewOnceMessageV2.message);
  if (message.documentWithCaptionMessage?.message) {
    return unwrap(message.documentWithCaptionMessage.message);
  }
  return message;
}

function toJid(chatId) {
  const valor = String(chatId ?? "").trim();
  if (!valor) return "";
  if (valor.includes("@")) return valor;
  return valor.replace(/\D+/g, "") + "@s.whatsapp.net";
}

function extFor(mime, fallback) {
  const mapa = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "audio/ogg": "ogg",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/mp4": "m4a",
    "video/mp4": "mp4",
    "application/pdf": "pdf",
  };
  return mapa[String(mime ?? "").toLowerCase()] ?? fallback;
}

/**
 * Transporte Baileys (protocolo WhatsApp Web multi-dispositivo).
 * Nao usa API interna do WhatsApp nem root; pareia por QR code.
 */
export class BaileysTransport {
  constructor({ config, dataDir, onEvent, log = () => {} }) {
    this.config = config;
    this.dataDir = dataDir;
    this.onEvent = onEvent;
    this.log = log;
    this.sock = null;
    this.baileys = null;
    this.connected = false;
    this.qr = "";
    this.qrTerminal = "";
    this.lastError = "";
    this.stopping = false;
    this.messages = new Map();
    this.authDir = path.join(dataDir, "baileys-auth");
    this.mediaDir = path.join(dataDir, "media");
    this.ttsDir = path.join(dataDir, "voice");
  }

  get mode() {
    return "baileys";
  }

  status() {
    return {
      mode: "baileys",
      connected: this.connected,
      qr: Boolean(this.qr),
      error: this.lastError,
    };
  }

  async start() {
    if (this.sock) return;
    this.stopping = false;
    try {
      this.baileys = await import("@whiskeysockets/baileys");
    } catch {
      this.lastError =
        "Baileys nao instalado. Rode `npm install` em services/whatsapp-bridge.";
      this.log(this.lastError);
      return;
    }
    const b = this.baileys;
    const makeWASocket = b.default ?? b.makeWASocket;
    const { useMultiFileAuthState, DisconnectReason, fetchLatestBaileysVersion } = b;
    if (typeof makeWASocket !== "function") {
      this.lastError = "Versao do Baileys sem makeWASocket.";
      return;
    }
    await fsp.mkdir(this.authDir, { recursive: true });
    await fsp.mkdir(this.mediaDir, { recursive: true });
    const { state, saveCreds } = await useMultiFileAuthState(this.authDir);
    let version;
    try {
      const info = await fetchLatestBaileysVersion();
      version = info?.version;
    } catch {
      version = undefined;
    }
    const sock = makeWASocket({
      version,
      auth: state,
      printQRInTerminal: false,
      syncFullHistory: false,
      markOnlineOnConnect: false,
      logger: SILENT,
      browser: ["mauxSI", "Chrome", "1.0.0"],
    });
    this.sock = sock;
    sock.ev.on("creds.update", saveCreds);
    sock.ev.on("connection.update", async (update) => {
      const { connection, lastDisconnect, qr } = update;
      if (qr) {
        this.qr = qr;
        try {
          const qrcode = await import("qrcode-terminal");
          const terminal = qrcode.default ?? qrcode;
          terminal.generate(qr, { small: true }, (ascii) => {
            this.qrTerminal = ascii;
            this.log("QR code pronto. Abra o WhatsApp > Dispositivos conectados > Conectar dispositivo.\n" + ascii);
          });
        } catch {
          this.log("QR code pronto (qrcode-terminal nao instalado). GET /qr devolve o texto.");
        }
      }
      if (connection === "open") {
        this.connected = true;
        this.qr = "";
        this.lastError = "";
        this.log("Baileys conectado.");
      }
      if (connection === "close") {
        this.connected = false;
        const codigo = lastDisconnect?.error?.output?.statusCode;
        if (this.stopping) return;
        if (codigo === DisconnectReason?.loggedOut) {
          this.lastError = "Sessao encerrada. Gere um novo QR.";
          this.sock = null;
          return;
        }
        this.lastError = "Conexao caiu; tentando de novo em 5s.";
        this.sock = null;
        setTimeout(() => {
          if (!this.stopping) this.start().catch(() => {});
        }, 5000);
      }
    });
    sock.ev.on("messages.upsert", async (payload) => {
      if (payload?.type && payload.type !== "notify") return;
      for (const msg of payload?.messages ?? []) {
        try {
          if (msg?.key?.id) {
            this.messages.set(msg.key.id, msg);
            if (this.messages.size > 600) {
              const primeiro = this.messages.keys().next().value;
              this.messages.delete(primeiro);
            }
          }
          const eventos = this.normalize(msg);
          for (const evento of eventos) await this.onEvent(evento);
        } catch {
          // uma mensagem ruim nao derruba o socket
        }
      }
    });
  }

  normalize(msg) {
    const eventos = [];
    if (!msg?.message || !msg.key) return eventos;
    const chatId = msg.key.remoteJid;
    if (!chatId) return eventos;
    const senderId = msg.key.participant || chatId;
    const conteudo = unwrap(msg.message);
    if (!conteudo) return eventos;

    if (conteudo.reactionMessage) {
      eventos.push({
        kind: "reaction",
        chatId,
        senderId,
        senderName: msg.pushName || senderId,
        messageId: conteudo.reactionMessage.key?.id ?? "",
        emoji: conteudo.reactionMessage.text ?? "",
        fromMe: Boolean(msg.key.fromMe),
      });
      return eventos;
    }
    if (conteudo.protocolMessage) return eventos;

    let text = "";
    if (typeof conteudo.conversation === "string") text = conteudo.conversation;
    if (conteudo.extendedTextMessage?.text) text = conteudo.extendedTextMessage.text;
    if (conteudo.imageMessage?.caption) text = conteudo.imageMessage.caption;
    if (conteudo.videoMessage?.caption) text = conteudo.videoMessage.caption;
    if (conteudo.documentMessage?.caption) text = conteudo.documentMessage.caption;
    if (conteudo.buttonsResponseMessage) {
      text =
        conteudo.buttonsResponseMessage.selectedDisplayText ||
        conteudo.buttonsResponseMessage.selectedButtonId ||
        "";
    }
    if (conteudo.listResponseMessage) {
      text =
        conteudo.listResponseMessage.title ||
        conteudo.listResponseMessage.singleSelectReply?.selectedRowId ||
        "";
    }
    if (conteudo.templateButtonReplyMessage) {
      text = conteudo.templateButtonReplyMessage.selectedDisplayText || "";
    }

    const attachments = [];
    const add = (kind, obj, fallback) => {
      if (!obj) return;
      attachments.push({
        kind,
        mime: obj.mimetype ?? "",
        filename: obj.fileName ?? "",
        caption: obj.caption ?? "",
        size: Number(obj.fileLength ?? 0),
        ref: msg,
      });
      if (!text && obj.caption) text = obj.caption;
      if (!text && fallback) text = fallback;
    };
    add("image", conteudo.imageMessage, "");
    add("video", conteudo.videoMessage, "");
    add("audio", conteudo.audioMessage, "");
    add("document", conteudo.documentMessage, "");
    add("sticker", conteudo.stickerMessage, "");

    const contexto =
      conteudo.extendedTextMessage?.contextInfo ||
      conteudo.imageMessage?.contextInfo ||
      conteudo.videoMessage?.contextInfo ||
      conteudo.documentMessage?.contextInfo ||
      conteudo.audioMessage?.contextInfo ||
      {};

    eventos.push({
      kind: "message",
      id: msg.key.id,
      chatId,
      chatName: msg.pushName || chatId.split("@")[0],
      senderId,
      senderName: msg.pushName || senderId,
      text: String(text ?? "").trim(),
      quoteId: contexto.stanzaId ?? "",
      attachments,
      isGroup: chatId.endsWith("@g.us"),
      fromMe: Boolean(msg.key.fromMe),
      timestamp: Number(msg.messageTimestamp ?? 0) * 1000 || Date.now(),
    });
    return eventos;
  }

  quoted(chatId, quoteId) {
    if (!quoteId) return undefined;
    const cache = this.messages.get(quoteId);
    if (cache?.key && cache?.message) {
      return { key: cache.key, message: cache.message };
    }
    return {
      key: { remoteJid: chatId, id: quoteId, fromMe: false },
      message: { conversation: " " },
    };
  }

  async sendText(chatId, text, { quoteId = "" } = {}) {
    if (!this.sock) return { ok: false, error: "Baileys desconectado" };
    try {
      const enviada = await this.sock.sendMessage(
        toJid(chatId),
        { text: String(text) },
        quoteId ? { quoted: this.quoted(toJid(chatId), quoteId) } : undefined,
      );
      if (enviada?.key?.id) this.messages.set(enviada.key.id, enviada);
      return { ok: true, messageId: enviada?.key?.id ?? "" };
    } catch (erro) {
      return { ok: false, error: erro?.message ?? "falha ao enviar" };
    }
  }

  async sendReaction(chatId, messageId, emoji) {
    if (!this.sock) return { ok: false, error: "Baileys desconectado" };
    try {
      const jid = toJid(chatId);
      await this.sock.sendMessage(jid, {
        react: {
          text: String(emoji),
          key: { remoteJid: jid, id: messageId, fromMe: false },
        },
      });
      return { ok: true };
    } catch (erro) {
      return { ok: false, error: erro?.message ?? "falha ao reagir" };
    }
  }

  async downloadAttachment(anexo) {
    if (!this.sock || !anexo?.ref) return "";
    const { downloadMediaMessage } = this.baileys ?? {};
    if (typeof downloadMediaMessage !== "function") return "";
    const buffer = await downloadMediaMessage(
      anexo.ref,
      "buffer",
      {},
      { logger: SILENT, reuploadRequest: this.sock.updateMediaMessage },
    );
    if (!buffer?.length) return "";
    await fsp.mkdir(this.mediaDir, { recursive: true });
    const id = anexo.ref?.key?.id ?? String(Date.now());
    const destino = path.join(
      this.mediaDir,
      String(id).replace(/[^A-Za-z0-9_-]/g, "_") + "." + extFor(anexo.mime, "bin"),
    );
    await fsp.writeFile(destino, buffer);
    return destino;
  }

  async sendMedia(chatId, { buffer, kind, mime, filename, caption = "", ptt = false, quoteId = "" }) {
    if (!this.sock) return { ok: false, error: "Baileys desconectado" };
    const jid = toJid(chatId);
    const objeto =
      kind === "image"
        ? { image: buffer, caption }
        : kind === "audio"
          ? { audio: buffer, mimetype: mime || "audio/wav", ptt: Boolean(ptt) }
          : kind === "video"
            ? { video: buffer, caption, mimetype: mime || "video/mp4" }
            : {
                document: buffer,
                mimetype: mime || "application/octet-stream",
                fileName: filename || "arquivo",
                caption,
              };
    try {
      const enviada = await this.sock.sendMessage(
        jid,
        objeto,
        quoteId ? { quoted: this.quoted(jid, quoteId) } : undefined,
      );
      if (enviada?.key?.id) this.messages.set(enviada.key.id, enviada);
      return { ok: true, messageId: enviada?.key?.id ?? "" };
    } catch (erro) {
      return { ok: false, error: erro?.message ?? "falha ao enviar midia" };
    }
  }

  async sendMediaFile(chatId, file, kind, caption = "", quoteId = "") {
    try {
      const buffer = await fsp.readFile(file);
      return await this.sendMedia(chatId, {
        buffer,
        kind,
        mime: kind === "audio" ? "audio/wav" : undefined,
        filename: path.basename(file),
        caption,
        ptt: kind === "audio",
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
      ptt: true,
      quoteId,
    });
  }

  async sendButtons(chatId, { text, buttons = [], quoteId = "" }) {
    if (!this.sock) return { ok: false, error: "Baileys desconectado" };
    const jid = toJid(chatId);
    try {
      const enviada = await this.sock.sendMessage(
        jid,
        {
          text,
          footer: "mauxSI",
          buttons: buttons.slice(0, 3).map((titulo, indice) => ({
            buttonId: "opt_" + indice,
            buttonText: { displayText: String(titulo).slice(0, 20) },
            type: 1,
          })),
          headerType: 1,
        },
        quoteId ? { quoted: this.quoted(jid, quoteId) } : undefined,
      );
      if (enviada?.key?.id) this.messages.set(enviada.key.id, enviada);
      return { ok: true, messageId: enviada?.key?.id ?? "" };
    } catch {
      // Alguns servidores recusam botoes; cai para texto com opcoes.
      return this.sendText(jid, text + "\n" + buttons.map((b) => "• " + b).join("\n"), { quoteId });
    }
  }

  async logout() {
    try {
      await this.sock?.logout?.();
    } catch {}
    this.sock = null;
    this.connected = false;
    try {
      await fsp.rm(this.authDir, { recursive: true, force: true });
    } catch {}
  }

  async stop() {
    this.stopping = true;
    try {
      this.sock?.end?.(undefined);
    } catch {}
    this.sock = null;
    this.connected = false;
  }
}

export { toJid };

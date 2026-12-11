import http from "node:http";
import fs from "node:fs";
import fsp from "node:fs/promises";
import path from "node:path";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";
import { AgentClient } from "./agent.mjs";
import { BaileysTransport } from "./baileys.mjs";
import { CloudTransport } from "./cloud.mjs";
import { DraftStore, isDirect, isOwner } from "./policy.mjs";
import { Router } from "./router.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const MAX_BODY = 16 * 1024 * 1024;

function defaultConfig() {
  return {
    enabled: true,
    mode: "baileys",
    owner: "",
    allowlist: [],
    prefix: "mauxsi",
    autoReaction: true,
    agentUrl: "",
    coreUrl: "http://127.0.0.1:8765",
    port: 8770,
    cloud: {
      phoneNumberId: "",
      token: "",
      verifyToken: "",
      appSecret: "",
      version: "v23.0",
      publicUrl: "",
    },
  };
}

function normalizeConfig(raw, overrides = {}) {
  const base = { ...defaultConfig(), ...(raw ?? {}) };
  base.cloud = { ...defaultConfig().cloud, ...(raw?.cloud ?? {}) };
  base.allowlist = Array.isArray(base.allowlist) ? base.allowlist.map(String) : [];
  base.mode = base.mode === "cloud" ? "cloud" : "baileys";
  base.enabled = base.enabled !== false;
  base.autoReaction = base.autoReaction !== false;
  base.port = Number(process.env.MAUXSI_WA_PORT ?? overrides.port ?? base.port ?? 8770) || 8770;
  if (process.env.MAUXSI_WA_MODE) base.mode = process.env.MAUXSI_WA_MODE === "cloud" ? "cloud" : "baileys";
  if (process.env.MAUXSI_WA_OWNER) base.owner = process.env.MAUXSI_WA_OWNER;
  if (process.env.MAUXSI_AGENT_URL) base.agentUrl = process.env.MAUXSI_AGENT_URL;
  if (process.env.MAUXSI_WA_ALLOWLIST) {
    base.allowlist = process.env.MAUXSI_WA_ALLOWLIST.split(",").map((s) => s.trim()).filter(Boolean);
  }
  return base;
}

export function loadConfig(dataDir, overrides = {}) {
  fs.mkdirSync(dataDir, { recursive: true });
  const arquivo = path.join(dataDir, "config.json");
  let bruto = {};
  try {
    bruto = JSON.parse(fs.readFileSync(arquivo, "utf8"));
  } catch {
    bruto = {};
  }
  const config = normalizeConfig(bruto, overrides);
  if (!bruto.token) {
    config.token = crypto.randomBytes(32).toString("base64url");
  } else {
    config.token = String(bruto.token);
  }
  fs.writeFileSync(arquivo, JSON.stringify(config, null, 2));
  fs.writeFileSync(path.join(dataDir, "token.txt"), config.token + "\n", { mode: 0o600 });
  return config;
}

function saveConfig(dataDir, config) {
  fs.writeFileSync(path.join(dataDir, "config.json"), JSON.stringify(config, null, 2));
}

function json(res, status, payload) {
  const corpo = Buffer.from(JSON.stringify(payload));
  res.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Content-Length": corpo.length,
    "Cache-Control": "no-store",
    "Connection": "close",
  });
  res.end(corpo);
}

function readBody(req, limit = MAX_BODY) {
  return new Promise((resolve, reject) => {
    const partes = [];
    let total = 0;
    req.on("data", (chunk) => {
      total += chunk.length;
      if (total > limit) {
        reject(new Error("corpo grande demais"));
        req.destroy();
        return;
      }
      partes.push(chunk);
    });
    req.on("end", () => resolve(Buffer.concat(partes)));
    req.on("error", reject);
  });
}

function authorized(req, token) {
  const header = req.headers.authorization ?? "";
  let enviado = header.toLowerCase().startsWith("bearer ") ? header.slice(7).trim() : "";
  if (!enviado) enviado = String(req.headers["x-mauxsi-token"] ?? "").trim();
  if (!enviado) return false;
  const a = Buffer.from(enviado);
  const b = Buffer.from(token);
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

function ownerJid(config) {
  const dono = String(config.owner ?? "").trim();
  if (!dono) return "";
  if (dono.includes("@")) return dono;
  const numero = dono.replace(/\D+/g, "");
  return numero ? numero + "@s.whatsapp.net" : dono;
}

export class WhatsAppBridgeServer {
  constructor({ dataDir, config }) {
    this.dataDir = dataDir;
    this.config = config;
    this.server = null;
    this.transport = null;
    this.router = null;
    this.drafts = new DraftStore(path.join(dataDir, "drafts.json"));
    this.agent = new AgentClient({
      coreUrl: config.coreUrl,
      agentUrl: config.agentUrl,
    });
  }

  async start() {
    this.router = new Router({
      config: this.config,
      transport: this.transport,
      agent: this.agent,
      drafts: this.drafts,
      notifyOwner: (texto) => this.notifyOwner(texto),
      log: (msg) => console.log(msg),
    });

    const onEvent = (evento) => this.router.handle(evento);
    if (this.config.mode === "cloud") {
      this.transport = new CloudTransport({
        config: this.config,
        dataDir: this.dataDir,
        onEvent,
        log: (msg) => console.log(msg),
      });
      this.router.transport = this.transport;
    } else {
      this.transport = new BaileysTransport({
        config: this.config,
        dataDir: this.dataDir,
        onEvent,
        log: (msg) => console.log(msg),
      });
      this.router.transport = this.transport;
    }

    this.server = http.createServer((req, res) => {
      this.handle(req, res).catch((erro) => {
        try {
          json(res, 500, { ok: false, error: erro?.message ?? "erro" });
        } catch {}
      });
    });
    this.server.listen(this.config.port, "127.0.0.1", () => {
      console.log(`mauxSI WhatsApp bridge em http://127.0.0.1:${this.config.port}`);
      console.log(`token em ${path.join(this.dataDir, "token.txt")}`);
    });

    if (this.config.enabled) {
      try {
        await this.transport.start();
      } catch (erro) {
        console.log("transporte nao iniciou: " + (erro?.message ?? erro));
      }
    }
  }

  async notifyOwner(texto) {
    const jid = ownerJid(this.config);
    if (!jid) {
      console.log(`[aprovacao] ${texto.replace(/\n+/g, " ").slice(0, 200)}`);
      return null;
    }
    try {
      return await this.transport.sendText(jid, texto);
    } catch {
      return null;
    }
  }

  async handle(req, res) {
    const url = new URL(req.url ?? "/", "http://127.0.0.1");
    const rota = url.pathname.replace(/\/+$/, "") || "/";

    if (rota === "/health") {
      json(res, 200, { ok: true, service: "mauxsi-whatsapp-bridge" });
      return;
    }
    if (rota === "/profile.png" && req.method === "GET") {
      const arquivo = path.join(ROOT, "assets", "mini-mauricio.png");
      try {
        const bytes = await fsp.readFile(arquivo);
        res.writeHead(200, {
          "Content-Type": "image/png",
          "Content-Length": bytes.length,
          "Cache-Control": "no-store",
        });
        res.end(bytes);
      } catch {
        json(res, 404, { ok: false, error: "imagem nao encontrada" });
      }
      return;
    }
    if (rota === "/webhook/whatsapp") {
      if (!(this.transport instanceof CloudTransport)) {
        json(res, 404, { ok: false, error: "modo atual nao e cloud" });
        return;
      }
      if (req.method === "GET") {
        const desafio = this.transport.verifyChallenge(url.searchParams);
        if (desafio === null) {
          json(res, 403, { ok: false });
          return;
        }
        res.writeHead(200, { "Content-Type": "text/plain" });
        res.end(desafio);
        return;
      }
      if (req.method === "POST") {
        let raw;
        try {
          raw = await readBody(req, 2 * 1024 * 1024);
        } catch {
          json(res, 413, { ok: false });
          return;
        }
        const assinatura = req.headers["x-hub-signature-256"] ?? "";
        const resultado = await this.transport.handlePost(raw, assinatura);
        json(res, resultado.status, { ok: resultado.ok });
        return;
      }
      json(res, 405, { ok: false });
      return;
    }

    if (!authorized(req, this.config.token)) {
      json(res, 401, { ok: false, error: "nao autorizado" });
      return;
    }

    if (req.method === "GET" && rota === "/status") {
      const st = this.transport.status();
      json(res, 200, {
        ok: true,
        enabled: this.config.enabled,
        mode: this.config.mode,
        owner: this.config.owner,
        allowlist: this.config.allowlist,
        prefix: this.config.prefix,
        agent: this.agent.hasAgent,
        drafts: this.drafts.list().length,
        ...st,
      });
      return;
    }
    if (req.method === "GET" && rota === "/qr") {
      json(res, 200, {
        ok: true,
        qr: this.transport.qr ?? "",
        terminal: this.transport.qrTerminal ?? "",
      });
      return;
    }
    if (req.method === "GET" && rota === "/drafts") {
      json(res, 200, {
        ok: true,
        drafts: this.drafts.list(url.searchParams.get("all") === "1"),
      });
      return;
    }
    if (req.method === "GET" && rota === "/config") {
      json(res, 200, {
        ok: true,
        config: {
          ...this.config,
          token: undefined,
          cloud: { ...this.config.cloud, token: undefined, appSecret: undefined },
        },
        cloudConfigured: Boolean(this.config.cloud?.phoneNumberId && this.config.cloud?.token),
      });
      return;
    }
    if (req.method === "POST" && rota === "/config") {
      const body = await this.parseJson(req);
      if (!body) return;
      for (const chave of ["owner", "prefix", "agentUrl", "coreUrl"]) {
        if (typeof body[chave] === "string") this.config[chave] = body[chave];
      }
      if (Array.isArray(body.allowlist)) this.config.allowlist = body.allowlist.map(String);
      if (typeof body.autoReaction === "boolean") this.config.autoReaction = body.autoReaction;
      if (typeof body.enabled === "boolean") this.config.enabled = body.enabled;
      saveConfig(this.dataDir, this.config);
      json(res, 200, { ok: true });
      return;
    }

    if (req.method === "POST" && rota === "/send") {
      const body = await this.parseJson(req);
      if (!body) return;
      const chatId = String(body.chat_id ?? "").trim();
      if (!chatId) return json(res, 400, { ok: false, error: "chat_id obrigatorio" });
      if (!isDirect(this.config, chatId)) {
        return json(res, 403, { ok: false, error: "approval_required" });
      }
      const resultado = await this.router.sendText(chatId, body.text, body.quote_id ?? "");
      json(res, resultado?.ok === false ? 502 : 200, resultado);
      return;
    }
    if (req.method === "POST" && rota === "/react") {
      const body = await this.parseJson(req);
      if (!body) return;
      if (!isDirect(this.config, body.chat_id)) {
        return json(res, 403, { ok: false, error: "approval_required" });
      }
      const resultado = await this.transport.sendReaction(
        body.chat_id,
        body.message_id,
        body.emoji,
      );
      json(res, resultado?.ok === false ? 502 : 200, resultado);
      return;
    }
    if (req.method === "POST" && rota === "/buttons") {
      const body = await this.parseJson(req);
      if (!body) return;
      if (!isDirect(this.config, body.chat_id)) {
        return json(res, 403, { ok: false, error: "approval_required" });
      }
      const resultado = await this.router.sendButtons(
        body.chat_id,
        body.text,
        body.buttons ?? [],
        body.quote_id ?? "",
      );
      json(res, resultado?.ok === false ? 502 : 200, resultado);
      return;
    }
    if (req.method === "POST" && rota === "/media") {
      const body = await this.parseJson(req);
      if (!body) return;
      if (!isDirect(this.config, body.chat_id)) {
        return json(res, 403, { ok: false, error: "approval_required" });
      }
      let buffer;
      try {
        buffer = Buffer.from(String(body.base64 ?? ""), "base64");
      } catch {
        return json(res, 400, { ok: false, error: "base64 invalido" });
      }
      if (!buffer.length) return json(res, 400, { ok: false, error: "arquivo vazio" });
      if (buffer.length > 12 * 1024 * 1024) {
        return json(res, 413, { ok: false, error: "arquivo grande" });
      }
      const resultado = await this.transport.sendMedia(body.chat_id, {
        buffer,
        kind: body.kind ?? "document",
        mime: body.mime ?? "application/octet-stream",
        filename: body.filename ?? "arquivo",
        caption: body.text ?? "",
        quoteId: body.quote_id ?? "",
      });
      json(res, resultado?.ok === false ? 502 : 200, resultado);
      return;
    }
    if (req.method === "POST" && rota === "/draft") {
      const body = await this.parseJson(req);
      if (!body) return;
      const draft = this.drafts.create({
        chatId: body.chat_id,
        chatName: body.chat_name ?? body.chat_id,
        text: body.text,
        quoteId: body.quote_id ?? "",
        kind: body.kind ?? "text",
        mediaPath: body.media_path ?? "",
        buttons: body.buttons ?? [],
      });
      json(res, 200, { ok: true, draft });
      return;
    }
    if (req.method === "POST" && rota === "/approve") {
      const body = await this.parseJson(req);
      if (!body) return;
      const resultado = await this.router.approveDraft(String(body.id ?? ""), body.by);
      json(res, resultado.ok ? 200 : 403, resultado);
      return;
    }
    if (req.method === "POST" && rota === "/cancel") {
      const body = await this.parseJson(req);
      if (!body) return;
      const item = this.drafts.setStatus(String(body.id ?? ""), "cancelled");
      json(res, item ? 200 : 404, { ok: Boolean(item) });
      return;
    }
    if (req.method === "POST" && rota === "/logout") {
      await this.transport.logout?.();
      json(res, 200, { ok: true });
      return;
    }

    json(res, 404, { ok: false, error: "rota desconhecida" });
  }

  async parseJson(req) {
    let raw;
    try {
      raw = await readBody(req, 2 * 1024 * 1024);
    } catch {
      return null;
    }
    try {
      const payload = JSON.parse(raw.toString("utf8") || "{}");
      return payload && typeof payload === "object" ? payload : null;
    } catch {
      return null;
    }
  }

  async stop() {
    await this.transport?.stop?.();
    await new Promise((resolve) => {
      if (!this.server) return resolve();
      this.server.close(() => resolve());
      this.server.closeAllConnections?.();
      setTimeout(resolve, 1500);
    });
  }
}

export async function startWhatsAppBridge({
  dataDir = path.join(ROOT, "data"),
  port,
  owner,
  mode,
} = {}) {
  fs.mkdirSync(dataDir, { recursive: true });
  const config = loadConfig(dataDir, { port });
  if (port) config.port = Number(port);
  if (owner) config.owner = owner;
  if (mode) config.mode = mode === "cloud" ? "cloud" : "baileys";
  saveConfig(dataDir, config);
  const bridge = new WhatsAppBridgeServer({ dataDir, config });
  await bridge.start();
  return bridge;
}

export { ownerJid, isOwner };

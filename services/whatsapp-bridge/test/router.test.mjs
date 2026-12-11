import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { Router } from "../src/router.mjs";
import { DraftStore } from "../src/policy.mjs";

const OWNER = "5511999999999@s.whatsapp.net";
const AMIGO = "5511777777777@s.whatsapp.net";

class FakeTransport {
  constructor() {
    this.sent = [];
    this.reactions = [];
    this.buttons = [];
    this.connected = true;
  }
  status() {
    return { mode: "test", connected: this.connected };
  }
  async sendText(jid, text, { quoteId = "" } = {}) {
    this.sent.push({ jid, text, quoteId });
    return { ok: true, messageId: "s" + this.sent.length };
  }
  async sendReaction(jid, messageId, emoji) {
    this.reactions.push({ jid, messageId, emoji });
    return { ok: true };
  }
  async sendButtons(jid, payload) {
    this.buttons.push({ jid, ...payload });
    return { ok: true, messageId: "b" + this.buttons.length };
  }
  async downloadAttachment() {
    return "";
  }
}

function montar() {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "mauxsi-router-"));
  const drafts = new DraftStore(path.join(dir, "drafts.json"));
  const transport = new FakeTransport();
  const agent = {
    hasAgent: false,
    coreTool: async () => "ferramenta ok",
    ask: async () => "resposta do agente",
  };
  const avisos = [];
  const router = new Router({
    config: {
      enabled: true,
      owner: "5511999999999",
      allowlist: [],
      prefix: "mauxsi",
      autoReaction: true,
    },
    transport,
    agent,
    drafts,
    notifyOwner: async (texto) => {
      avisos.push(texto);
      return { ok: true, messageId: "notice1" };
    },
  });
  return { router, transport, drafts, avisos, dir };
}

const mensagem = (chatId, text, extra = {}) => ({
  kind: "message",
  id: "m1",
  chatId,
  chatName: chatId.split("@")[0],
  senderId: chatId,
  senderName: "teste",
  text,
  quoteId: "",
  attachments: [],
  isGroup: false,
  fromMe: false,
  ...extra,
});

test("dono recebe resposta direta", async () => {
  const { router, transport, dir } = montar();
  await router.handle(mensagem(OWNER, "oi"));
  assert.equal(transport.sent.length, 1);
  assert.equal(transport.sent[0].jid, OWNER);
  assert.equal(transport.sent[0].text, "resposta do agente");
  fs.rmSync(dir, { recursive: true, force: true });
});

test("terceiro vira rascunho e nada e enviado sem aprovacao", async () => {
  const { router, transport, drafts, avisos, dir } = montar();
  await router.handle(mensagem(AMIGO, "mauxsi oi"));
  assert.equal(transport.sent.length, 0);
  assert.equal(drafts.list().length, 1);
  assert.equal(avisos.length, 1);
  assert.match(avisos[0], /Rascunho r/);
  fs.rmSync(dir, { recursive: true, force: true });
});

test("dono aprova por reacao no aviso", async () => {
  const { router, transport, drafts, dir } = montar();
  await router.handle(mensagem(AMIGO, "mauxsi oi"));
  const draft = drafts.list()[0];
  await router.onReaction({
    kind: "reaction",
    chatId: OWNER,
    senderId: OWNER,
    messageId: "notice1",
    emoji: "👍",
    fromMe: false,
  });
  assert.equal(drafts.get(draft.id).status, "sent");
  assert.equal(transport.sent.length, 1);
  assert.equal(transport.sent[0].jid, AMIGO);
  fs.rmSync(dir, { recursive: true, force: true });
});

test("fromMe e mensagem sem prefixo de terceiro sao ignoradas", async () => {
  const { router, transport, drafts, dir } = montar();
  await router.handle(mensagem(OWNER, "resposta nossa", { fromMe: true }));
  await router.handle(mensagem(AMIGO, "oi sem prefixo"));
  assert.equal(transport.sent.length, 0);
  assert.equal(drafts.list().length, 0);
  fs.rmSync(dir, { recursive: true, force: true });
});

test("comando de terceiro nao executa ferramenta", async () => {
  let chamou = false;
  const { router, transport, drafts, dir } = montar();
  router.agent.coreTool = async () => {
    chamou = true;
    return "segredo";
  };
  await router.handle(mensagem(AMIGO, "mauxsi /listar /"));
  assert.equal(chamou, false);
  assert.equal(transport.sent.length, 0);
  assert.equal(drafts.list().length, 1);
  fs.rmSync(dir, { recursive: true, force: true });
});

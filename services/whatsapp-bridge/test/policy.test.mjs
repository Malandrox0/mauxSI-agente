import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import {
  DraftStore,
  digits,
  extractDirectives,
  isDirect,
  jidNumber,
  pickReaction,
  routeDecision,
  sameNumber,
  splitText,
  stripPrefix,
} from "../src/policy.mjs";

const config = {
  owner: "5511999999999",
  allowlist: ["5511888888888@s.whatsapp.net"],
  prefix: "mauxsi",
};

test("numeros e JIDs", () => {
  assert.equal(digits("+55 (11) 99999-9999"), "5511999999999");
  assert.equal(jidNumber("5511999999999@s.whatsapp.net"), "5511999999999");
  assert.equal(sameNumber("5511999999999", "5511999999999@s.whatsapp.net"), true);
  assert.equal(sameNumber("5511999999999", "5511988888888"), false);
});

test("dono e allowlist tem resposta direta; terceiro com prefixo vira rascunho", () => {
  assert.equal(isDirect(config, "5511999999999@s.whatsapp.net"), true);
  assert.equal(isDirect(config, "5511888888888@s.whatsapp.net"), true);
  assert.equal(isDirect(config, "5511777777777@s.whatsapp.net"), false);
  assert.deepEqual(
    routeDecision(config, { jid: "5511999999999@s.whatsapp.net", text: "oi" }),
    { action: "direct" },
  );
  assert.equal(
    routeDecision(config, { jid: "5511777777777@s.whatsapp.net", text: "mauxsi oi" }).action,
    "draft",
  );
  assert.equal(
    routeDecision(config, { jid: "5511777777777@s.whatsapp.net", text: "oi" }).action,
    "ignore",
  );
});

test("prefixo e diretivas", () => {
  assert.equal(stripPrefix(config, "mauxsi: /status"), "/status");
  assert.equal(stripPrefix(config, "mauxsi /status"), "/status");
  assert.equal(stripPrefix(config, "oi"), "oi");
  const r = extractDirectives("Pronto! [[reagir:❤️]] [[botoes:Sim|Não]]");
  assert.equal(r.text, "Pronto!");
  assert.equal(r.reaction, "❤️");
  assert.deepEqual(r.buttons, ["Sim", "Não"]);
});

test("reacao automatica", () => {
  assert.equal(pickReaction("muito obrigado!"), "❤️");
  assert.equal(pickReaction("kkkkk"), "😂");
  assert.equal(pickReaction("combinado"), "👍");
  assert.equal(pickReaction("nada demais"), "");
});

test("quebra de mensagens longas", () => {
  const partes = splitText("a".repeat(8000), 3500);
  assert.equal(partes.length, 3);
  assert.ok(partes.every((parte) => parte.length <= 3500));
});

test("rascunhos persistem e so o dono aprova", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "mauxsi-drafts-"));
  const arquivo = path.join(dir, "drafts.json");
  const store = new DraftStore(arquivo);
  const draft = store.create({
    chatId: "5511777777777@s.whatsapp.net",
    chatName: "Amigo",
    text: "oi",
  });
  assert.equal(store.list().length, 1);
  assert.equal(store.setStatus(draft.id, "sent").status, "sent");
  const recarregado = new DraftStore(arquivo);
  assert.equal(recarregado.get(draft.id).status, "sent");
  assert.equal(recarregado.list().length, 0);
  assert.equal(recarregado.list(true).length, 1);
  fs.rmSync(dir, { recursive: true, force: true });
});

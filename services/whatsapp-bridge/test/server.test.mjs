import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { startWhatsAppBridge } from "../src/server.mjs";

test("ponte sobe em loopback, exige token e barra envio a terceiro", async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "mauxsi-bridge-"));
  const porta = 18771;
  const bridge = await startWhatsAppBridge({
    dataDir: dir,
    port: porta,
    owner: "5511999999999",
    mode: "cloud",
  });
  try {
    const base = `http://127.0.0.1:${porta}`;
    const health = await fetch(`${base}/health`).then((r) => r.json());
    assert.equal(health.ok, true);

    const semToken = await fetch(`${base}/status`);
    assert.equal(semToken.status, 401);

    const token = fs.readFileSync(path.join(dir, "token.txt"), "utf8").trim();
    const headers = { Authorization: `Bearer ${token}`, "Content-Type": "application/json" };

    const status = await fetch(`${base}/status`, { headers }).then((r) => r.json());
    assert.equal(status.mode, "cloud");
    assert.equal(status.owner, "5511999999999");

    const terceiro = await fetch(`${base}/send`, {
      method: "POST",
      headers,
      body: JSON.stringify({ chat_id: "5511777777777", text: "oi" }),
    });
    assert.equal(terceiro.status, 403);
    assert.equal((await terceiro.json()).error, "approval_required");

    const draft = await fetch(`${base}/draft`, {
      method: "POST",
      headers,
      body: JSON.stringify({ chat_id: "5511777777777", text: "rascunho" }),
    }).then((r) => r.json());
    assert.equal(draft.ok, true);

    const lista = await fetch(`${base}/drafts`, { headers }).then((r) => r.json());
    assert.equal(lista.drafts.length, 1);
  } finally {
    await bridge.stop();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

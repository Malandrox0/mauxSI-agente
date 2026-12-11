#!/usr/bin/env node
import path from "node:path";
import { fileURLToPath } from "node:url";
import { startWhatsAppBridge } from "./server.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");

function arg(nome, padrao = "") {
  const indice = process.argv.indexOf(nome);
  if (indice >= 0 && process.argv[indice + 1]) return process.argv[indice + 1];
  return padrao;
}

const dataDir = arg("--data", path.join(ROOT, "data"));
const port = Number(arg("--port", "8770")) || 8770;
const owner = arg("--owner", process.env.MAUXSI_WA_OWNER ?? "");
const mode = arg("--mode", process.env.MAUXSI_WA_MODE ?? "baileys");

const bridge = await startWhatsAppBridge({ dataDir, port, owner, mode });
console.log("Comandos: /status, /qr, /drafts, /approve, /cancel, /logout no HTTP local.");
console.log("Ctrl+C para encerrar.");

let encerrando = false;
async function encerrar() {
  if (encerrando) return;
  encerrando = true;
  console.log("Encerrando ponte...");
  await bridge.stop().catch(() => {});
  process.exit(0);
}
process.on("SIGINT", encerrar);
process.on("SIGTERM", encerrar);

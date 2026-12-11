import { spawn } from "node:child_process";
import fs from "node:fs";
import fsp from "node:fs/promises";
import path from "node:path";

function run(cmd, args, timeout = 60_000) {
  return new Promise((resolve, reject) => {
    const proc = spawn(cmd, args, { windowsHide: true });
    const timer = setTimeout(() => {
      try {
        proc.kill();
      } catch {}
      reject(new Error("tts timeout"));
    }, timeout);
    proc.on("error", (erro) => {
      clearTimeout(timer);
      reject(erro);
    });
    proc.on("close", (code) => {
      clearTimeout(timer);
      if (code === 0) resolve();
      else reject(new Error(`tts exit ${code}`));
    });
  });
}

/**
 * Sintetiza voz no proprio PC, sem servico externo.
 * Windows: System.Speech (SAPI). Linux: espeak-ng/espeak.
 * O texto vai por arquivo, nunca interpolado no comando.
 */
export async function synthesize(text, outDir) {
  const limpo = String(text ?? "").trim();
  if (!limpo) return null;
  await fsp.mkdir(outDir, { recursive: true });
  const stamp = Date.now();
  const textoFile = path.join(outDir, `texto-${stamp}.txt`);
  await fsp.writeFile(textoFile, limpo, "utf8");
  try {
    if (process.platform === "win32") {
      const destino = path.join(outDir, `voz-${stamp}.wav`);
      const script = [
        "Add-Type -AssemblyName System.Speech",
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer",
        `$s.SetOutputToWaveFile('${destino.replace(/'/g, "''")}')`,
        `$s.Speak([IO.File]::ReadAllText('${textoFile.replace(/'/g, "''")}'))`,
        "$s.Dispose()",
      ].join("; ");
      await run("powershell", ["-NoProfile", "-NonInteractive", "-Command", script]);
      if (fs.existsSync(destino) && fs.statSync(destino).size > 44) {
        return { file: destino, mime: "audio/wav", filename: path.basename(destino) };
      }
      return null;
    }
    if (process.platform === "darwin") {
      const destino = path.join(outDir, `voz-${stamp}.aiff`);
      await run("say", ["-f", textoFile, "-o", destino]);
      if (fs.existsSync(destino)) {
        return { file: destino, mime: "audio/aiff", filename: path.basename(destino) };
      }
      return null;
    }
    const destino = path.join(outDir, `voz-${stamp}.wav`);
    const bin = fs.existsSync("/usr/bin/espeak-ng") ? "espeak-ng" : "espeak";
    await run(bin, ["-v", "pt-br", "-f", textoFile, "-w", destino]);
    if (fs.existsSync(destino)) {
      return { file: destino, mime: "audio/wav", filename: path.basename(destino) };
    }
    return null;
  } catch {
    return null;
  } finally {
    await fsp.rm(textoFile, { force: true }).catch(() => {});
  }
}

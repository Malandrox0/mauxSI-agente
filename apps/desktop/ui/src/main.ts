import "./styles.css";
import {
  BRIDGE_PENDING,
  resolveBridge,
  type DesktopCoreBridge,
} from "./lib/bridge";

type ViewName = "chat" | "operar";

let bridge: DesktopCoreBridge | null = null;

function setStatus(text: string): void {
  const alvo = document.querySelector<HTMLElement>("#status-text");
  if (alvo) {
    alvo.textContent = text;
  }
}

function setOutput(text: string): void {
  const alvo = document.querySelector<HTMLElement>("#output");
  if (alvo) {
    alvo.textContent = text;
  }
}

function pretty(value: unknown): string {
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

function selectView(view: ViewName): void {
  document.querySelectorAll<HTMLButtonElement>("[data-view]").forEach((botao) => {
    botao.classList.toggle("active", botao.dataset.view === view);
  });
  document.querySelectorAll<HTMLElement>(".view").forEach((secao) => {
    secao.classList.toggle("active", secao.id === view);
  });
}

document.querySelectorAll<HTMLButtonElement>("[data-view]").forEach((botao) => {
  botao.addEventListener("click", () => {
    const view = botao.dataset.view;
    if (view === "chat" || view === "operar") {
      selectView(view);
    }
  });
});

document
  .querySelector<HTMLButtonElement>("#check-connection")
  ?.addEventListener("click", async () => {
    if (!bridge) {
      setStatus(BRIDGE_PENDING);
      return;
    }
    try {
      const saude = await bridge.health();
      setStatus(
        saude.ok ? `Conectado ✓ — ${saude.detail}` : `Falha: ${saude.detail}`,
      );
    } catch (erro) {
      setStatus(`Falha ao consultar o núcleo: ${String(erro)}`);
    }
  });

document
  .querySelector<HTMLButtonElement>("#list-tools")
  ?.addEventListener("click", async () => {
    if (!bridge) {
      setOutput(BRIDGE_PENDING);
      return;
    }
    try {
      const ferramentas = await bridge.listTools();
      setOutput(
        ferramentas
          .map((item) => `${item.name} — ${item.risk} (${item.category})`)
          .join("\n"),
      );
    } catch (erro) {
      setOutput(`Falha ao listar ferramentas: ${String(erro)}`);
    }
  });

document
  .querySelector<HTMLButtonElement>("#describe-capabilities")
  ?.addEventListener("click", async () => {
    if (!bridge) {
      setOutput(BRIDGE_PENDING);
      return;
    }
    try {
      const resultado = await bridge.runTool("describe_capabilities", {});
      setOutput(pretty(resultado));
    } catch (erro) {
      setOutput(`Falha ao consultar capacidades: ${String(erro)}`);
    }
  });

async function init(): Promise<void> {
  bridge = await resolveBridge();
  setStatus(
    bridge
      ? "Ponte configurada. Use os botões para consultar o núcleo."
      : BRIDGE_PENDING,
  );
}

selectView("chat");
void init();

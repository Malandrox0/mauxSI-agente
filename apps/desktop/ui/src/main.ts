import "./styles.css";
import { BRIDGE_PENDING, bridge } from "./lib/bridge";

type ViewName = "chat" | "operar";

function setStatus(text: string): void {
  const alvo = document.querySelector<HTMLElement>("#status-text");
  if (alvo) {
    alvo.textContent = text;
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

const botaoConexao = document.querySelector<HTMLButtonElement>("#check-connection");
botaoConexao?.addEventListener("click", async () => {
  if (!bridge) {
    setStatus(BRIDGE_PENDING);
    return;
  }
  try {
    const saude = await bridge.health();
    setStatus(saude.ok ? `Conectado ✓ — ${saude.detail}` : `Falha: ${saude.detail}`);
  } catch (erro) {
    setStatus(`Falha ao consultar o núcleo: ${String(erro)}`);
  }
});

selectView("chat");

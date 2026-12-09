import "./styles.css";
import {
  BRIDGE_PENDING,
  getBridgeResolveError,
  resolveBridge,
  type BridgeInfo,
  type DesktopCoreBridge,
  type DirListing,
  type SessionDetail,
  type SessionInfo,
} from "./lib/bridge";

type ViewName = "chat" | "operar";

type ToolRunResult = {
  call_id?: string;
  ok?: boolean;
  output?: unknown;
  error?: string;
};

let bridge: DesktopCoreBridge | null = null;
let info: BridgeInfo | null = null;
let sessions: SessionInfo[] = [];
let currentSessionId: string | null = null;
let currentDir = "";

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

function setReadOutput(text: string): void {
  const alvo = document.querySelector<HTMLElement>("#read-output");
  if (alvo) {
    alvo.textContent = text;
  }
}

function setDirStatus(text: string): void {
  const alvo = document.querySelector<HTMLElement>("#dir-status");
  if (alvo) {
    alvo.textContent = text;
  }
}

function setChatNote(text: string): void {
  const alvo = document.querySelector<HTMLElement>("#chat-note");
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

function formatSize(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) {
    return "";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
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

function renderSessions(): void {
  const lista = document.querySelector<HTMLUListElement>("#session-list");
  if (!lista) {
    return;
  }
  lista.replaceChildren();
  if (sessions.length === 0) {
    const vazio = document.createElement("li");
    vazio.className = "session-empty";
    vazio.textContent = "Nenhuma sessão ainda. Clique em Nova.";
    lista.append(vazio);
    return;
  }
  for (const sessao of sessions) {
    const item = document.createElement("li");
    const botao = document.createElement("button");
    botao.type = "button";
    botao.classList.toggle("active", sessao.session_id === currentSessionId);
    const titulo = document.createElement("span");
    titulo.textContent = sessao.title;
    const meta = document.createElement("span");
    meta.className = "meta";
    const data = new Date(sessao.updated_at * 1000);
    meta.textContent = `${sessao.message_count} msg · ${data.toLocaleString()}`;
    botao.append(titulo, meta);
    botao.addEventListener("click", () => {
      void loadSession(sessao.session_id);
    });
    item.append(botao);
    lista.append(item);
  }
}

function renderMessages(detalhe: SessionDetail): void {
  const alvo = document.querySelector<HTMLElement>("#chat-messages");
  if (!alvo) {
    return;
  }
  alvo.replaceChildren();
  for (const mensagem of detalhe.messages) {
    const bloco = document.createElement("div");
    bloco.className = `message role-${mensagem.role}`;
    const papel = document.createElement("span");
    papel.className = "role";
    papel.textContent = mensagem.role;
    const conteudo = document.createElement("div");
    conteudo.className = "message-text";
    conteudo.textContent = mensagem.content;
    bloco.append(papel, conteudo);
    alvo.append(bloco);
  }
  alvo.scrollTop = alvo.scrollHeight;
}

async function refreshSessions(): Promise<void> {
  if (!bridge) {
    return;
  }
  sessions = [...(await bridge.listSessions())];
  if (!currentSessionId && sessions.length > 0) {
    currentSessionId = sessions[0].session_id;
  }
  renderSessions();
  if (currentSessionId) {
    await loadSession(currentSessionId);
  }
}

async function loadSession(sessionId: string): Promise<void> {
  if (!bridge) {
    return;
  }
  currentSessionId = sessionId;
  renderSessions();
  try {
    const detalhe = await bridge.loadSession(sessionId);
    renderMessages(detalhe);
    setChatNote(
      "Histórico local. Nenhum modelo configurado: a resposta do assistente " +
        "entra na P9.4–P9.7.",
    );
  } catch (erro) {
    setChatNote(`Falha ao carregar a sessão: ${String(erro)}`);
  }
}

async function createSession(): Promise<void> {
  if (!bridge) {
    setChatNote(BRIDGE_PENDING);
    return;
  }
  const titulo = window.prompt("Título da nova sessão:", "Nova sessão");
  if (titulo === null) {
    return;
  }
  try {
    const criada = await bridge.createSession(titulo);
    currentSessionId = criada.session_id;
    await refreshSessions();
    await loadSession(criada.session_id);
  } catch (erro) {
    setChatNote(`Falha ao criar sessão: ${String(erro)}`);
  }
}

async function renameSession(): Promise<void> {
  if (!bridge || !currentSessionId) {
    setChatNote("Selecione uma sessão para renomear.");
    return;
  }
  const atual = sessions.find((s) => s.session_id === currentSessionId);
  const titulo = window.prompt("Novo título:", atual?.title ?? "Nova sessão");
  if (titulo === null) {
    return;
  }
  try {
    await bridge.renameSession(currentSessionId, titulo);
    await refreshSessions();
  } catch (erro) {
    setChatNote(`Falha ao renomear: ${String(erro)}`);
  }
}

async function deleteSession(): Promise<void> {
  if (!bridge || !currentSessionId) {
    setChatNote("Selecione uma sessão para apagar.");
    return;
  }
  if (!window.confirm("Apagar esta sessão e todo o histórico local dela?")) {
    return;
  }
  try {
    await bridge.deleteSession(currentSessionId);
    currentSessionId = null;
    document.querySelector<HTMLElement>("#chat-messages")?.replaceChildren();
    await refreshSessions();
    if (!sessions.some((s) => s.session_id === currentSessionId)) {
      currentSessionId = null;
      setChatNote("Nenhuma sessão selecionada. Crie uma para começar.");
    }
  } catch (erro) {
    setChatNote(`Falha ao apagar: ${String(erro)}`);
  }
}

async function sendMessage(): Promise<void> {
  if (!bridge) {
    setChatNote(BRIDGE_PENDING);
    return;
  }
  const entrada = document.querySelector<HTMLTextAreaElement>("#chat-input");
  const texto = entrada?.value.trim() ?? "";
  if (!texto) {
    return;
  }
  if (!currentSessionId) {
    try {
      const criada = await bridge.createSession("Nova sessão");
      currentSessionId = criada.session_id;
    } catch (erro) {
      setChatNote(`Falha ao criar sessão: ${String(erro)}`);
      return;
    }
  }
  try {
    await bridge.appendMessage(currentSessionId, "user", texto);
    if (entrada) {
      entrada.value = "";
    }
    await refreshSessions();
    await loadSession(currentSessionId);
  } catch (erro) {
    setChatNote(`Falha ao salvar mensagem: ${String(erro)}`);
  }
}

async function listDirectory(path: string): Promise<void> {
  if (!bridge) {
    setDirStatus(BRIDGE_PENDING);
    return;
  }
  try {
    const resultado = (await bridge.runTool("list_dir", {
      path,
    })) as ToolRunResult;
    if (resultado && resultado.ok === false) {
      setDirStatus(`Listagem negada: ${resultado.error ?? "motivo desconhecido"}`);
      return;
    }
    const listagem = resultado?.output as DirListing | undefined;
    if (!listagem || !Array.isArray(listagem.entries)) {
      setDirStatus("Resposta de list_dir inesperada.");
      return;
    }
    currentDir = listagem.path;
    const campo = document.querySelector<HTMLInputElement>("#dir-path");
    if (campo) {
      campo.value = currentDir;
    }
    renderEntries(listagem);
    setDirStatus(
      `${listagem.entries.length} entrada(s)${listagem.truncated ? " (truncado)" : ""}.`,
    );
  } catch (erro) {
    setDirStatus(`Falha ao listar: ${String(erro)}`);
  }
}

function renderEntries(listagem: DirListing): void {
  const alvo = document.querySelector<HTMLUListElement>("#dir-entries");
  if (!alvo) {
    return;
  }
  alvo.replaceChildren();
  if (listagem.entries.length === 0) {
    const vazio = document.createElement("li");
    vazio.className = "entry-empty";
    vazio.textContent = "Pasta vazia.";
    alvo.append(vazio);
    return;
  }
  for (const entrada of listagem.entries) {
    const item = document.createElement("li");
    const tipo = document.createElement("span");
    tipo.className = "entry-kind";
    tipo.textContent =
      entrada.type === "dir" ? "dir" : entrada.type === "file" ? "arq" : entrada.type;
    const botao = document.createElement("button");
    botao.type = "button";
    botao.textContent = entrada.name;
    botao.title = entrada.path;
    if (entrada.type === "dir") {
      botao.setAttribute("aria-label", `Abrir pasta ${entrada.name}`);
    } else {
      botao.setAttribute("aria-label", `Ler arquivo ${entrada.name}`);
    }
    botao.addEventListener("click", () => {
      if (entrada.type === "dir") {
        void listDirectory(entrada.path);
      } else if (entrada.type === "file") {
        void readFileFromWorkspace(entrada.path);
      }
    });
    const tamanho = document.createElement("span");
    tamanho.className = "entry-size";
    tamanho.textContent =
      entrada.type === "file" ? formatSize(entrada.size) : "";
    item.append(tipo, botao, tamanho);
    alvo.append(item);
  }
}

async function readFileFromWorkspace(pathArg?: string): Promise<void> {
  if (!bridge) {
    setReadOutput(BRIDGE_PENDING);
    return;
  }
  const entrada = document.querySelector<HTMLInputElement>("#read-path");
  const caminho = (pathArg ?? entrada?.value ?? "").trim();
  if (!caminho) {
    setReadOutput(
      "Informe um caminho absoluto de um arquivo dentro do workspace.",
    );
    return;
  }
  if (entrada && pathArg) {
    entrada.value = caminho;
  }
  try {
    const resultado = (await bridge.runTool("read_file", {
      path: caminho,
      max_bytes: 100_000,
    })) as ToolRunResult;
    if (resultado && resultado.ok === false) {
      setReadOutput(`Leitura negada: ${resultado.error ?? "motivo desconhecido"}`);
      return;
    }
    const conteudo = resultado?.output;
    setReadOutput(
      typeof conteudo === "string" ? conteudo : pretty(conteudo ?? resultado),
    );
  } catch (erro) {
    setReadOutput(`Falha ao ler o arquivo: ${String(erro)}`);
  }
}

function goUp(): void {
  if (!bridge) {
    return;
  }
  const base = info?.workspace ?? currentDir;
  if (!currentDir || currentDir === base) {
    void listDirectory(base);
    return;
  }
  const pai = currentDir.replace(/[\\/][^\\/]+$/, "");
  if (!pai || pai.length < base.length) {
    void listDirectory(base);
    return;
  }
  void listDirectory(pai);
}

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

document
  .querySelector<HTMLButtonElement>("#read-file")
  ?.addEventListener("click", () => {
    void readFileFromWorkspace();
  });

document
  .querySelector<HTMLInputElement>("#read-path")
  ?.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter") {
      evento.preventDefault();
      void readFileFromWorkspace();
    }
  });

document
  .querySelector<HTMLButtonElement>("#list-dir")
  ?.addEventListener("click", () => {
    const campo = document.querySelector<HTMLInputElement>("#dir-path");
    void listDirectory(campo?.value.trim() || currentDir || info?.workspace || "");
  });

document
  .querySelector<HTMLInputElement>("#dir-path")
  ?.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter") {
      evento.preventDefault();
      const campo = document.querySelector<HTMLInputElement>("#dir-path");
      void listDirectory(campo?.value.trim() || currentDir);
    }
  });

document
  .querySelector<HTMLButtonElement>("#dir-up")
  ?.addEventListener("click", () => goUp());

document
  .querySelector<HTMLButtonElement>("#new-session")
  ?.addEventListener("click", () => {
    void createSession();
  });

document
  .querySelector<HTMLButtonElement>("#rename-session")
  ?.addEventListener("click", () => {
    void renameSession();
  });

document
  .querySelector<HTMLButtonElement>("#delete-session")
  ?.addEventListener("click", () => {
    void deleteSession();
  });

document
  .querySelector<HTMLButtonElement>("#send-message")
  ?.addEventListener("click", () => {
    void sendMessage();
  });

document
  .querySelector<HTMLTextAreaElement>("#chat-input")
  ?.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter" && !evento.shiftKey) {
      evento.preventDefault();
      void sendMessage();
    }
  });

async function init(): Promise<void> {
  selectView("chat");
  bridge = await resolveBridge();
  if (!bridge) {
    const detalhe = getBridgeResolveError();
    const mensagem = detalhe
      ? `${BRIDGE_PENDING}\n\nDetalhe do shell: ${detalhe}`
      : BRIDGE_PENDING;
    setStatus(mensagem);
    setChatNote(mensagem);
    return;
  }
  try {
    info = await bridge.info();
    const alvo = document.querySelector<HTMLElement>("#workspace-path");
    if (alvo) {
      alvo.textContent = info.workspace;
    }
    currentDir = info.workspace;
    const campo = document.querySelector<HTMLInputElement>("#dir-path");
    if (campo) {
      campo.value = currentDir;
    }
    const saude = await bridge.health();
    setStatus(
      saude.ok ? `Conectado ✓ — ${saude.detail}` : `Falha: ${saude.detail}`,
    );
    await refreshSessions();
    await listDirectory(currentDir);
  } catch (erro) {
    setStatus(`Falha ao inicializar a UI: ${String(erro)}`);
  }
}

void init();

import { NanoOrb } from "./orb";
import type {
  BridgeInfo,
  DesktopCoreBridge,
  DirListing,
  ToolMetadata,
} from "./lib/bridge";

type CodeMode = "task" | "command";
type EntryKind = "user" | "agent" | "tool" | "note" | "error";
type EntryStatus = "ok" | "err" | "run";

type CodeEntry = {
  id: string;
  kind: EntryKind;
  title: string;
  body: string;
  meta?: string;
  status?: EntryStatus;
  pre?: string;
};

type CodeTask = {
  id: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  cwd: string;
  entries: CodeEntry[];
};

type ToolRun = {
  call_id?: string;
  ok?: boolean;
  output?: unknown;
  error?: string;
};

type CommandOutput = {
  command: string;
  cwd: string;
  exit_code: number;
  stdout: string;
  stderr: string;
  duration_ms: number;
  timed_out: boolean;
};

type WriteOutput = {
  path: string;
  bytes: number;
  created: boolean;
  append: boolean;
};

type DirOutput = DirListing;

type SearchOutput = {
  path: string;
  pattern: string;
  matches: Array<{ path: string; line: number; text: string }>;
  truncated: boolean;
  files_scanned: number;
};

type Step =
  | { kind: "list"; path: string }
  | { kind: "read"; path: string }
  | { kind: "search"; pattern: string; path: string }
  | { kind: "write"; path: string; content: string }
  | { kind: "mkdir"; path: string }
  | { kind: "run"; command: string }
  | { kind: "note"; text: string };

const STORAGE_KEY = "mauxsi.code.tasks.v1";
const MODE_KEY = "mauxsi.code.mode";
const MAX_TASKS = 24;
const MAX_ENTRIES = 80;
const MAX_STORED_TEXT = 20_000;

function query<T extends HTMLElement>(seletor: string): T | null {
  return document.querySelector<T>(seletor);
}

function novoId(): string {
  const alvo = globalThis.crypto as Crypto | undefined;
  if (alvo && typeof alvo.randomUUID === "function") {
    return alvo.randomUUID();
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
}

function agora(): number {
  return Date.now();
}

function corta(texto: string, limite: number): string {
  if (texto.length <= limite) {
    return texto;
  }
  return `${texto.slice(0, limite)}\n... [truncado]`;
}

function b64url(texto: string): string {
  const bytes = new TextEncoder().encode(texto);
  let binario = "";
  const bloco = 0x2000;
  for (let inicio = 0; inicio < bytes.length; inicio += bloco) {
    binario += String.fromCharCode(...bytes.subarray(inicio, inicio + bloco));
  }
  return btoa(binario)
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");
}

function ehAbsoluto(caminho: string): boolean {
  return (
    /^[A-Za-z]:[\\/]/.test(caminho) ||
    caminho.startsWith("\\\\") ||
    caminho.startsWith("/")
  );
}

function juntarCaminho(base: string, caminho: string): string {
  if (!caminho) {
    return base;
  }
  if (ehAbsoluto(caminho)) {
    return caminho;
  }
  const separador = base.includes("\\") ? "\\" : "/";
  return `${base.replace(/[\\/]+$/, "")}${separador}${caminho}`;
}

function formatarDuracao(ms: number): string {
  if (!Number.isFinite(ms) || ms < 0) {
    return "";
  }
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

function formatarHora(ts: number): string {
  try {
    return new Date(ts).toLocaleTimeString();
  } catch {
    return "";
  }
}

function textoPlano(valor: unknown, limite = MAX_STORED_TEXT): string {
  try {
    if (typeof valor === "string") {
      return corta(valor, limite);
    }
    const bruto = JSON.stringify(valor, null, 2);
    return corta(typeof bruto === "string" ? bruto : String(valor), limite);
  } catch {
    return corta(String(valor), limite);
  }
}

function normalizarTarefa(valor: unknown): CodeTask | null {
  if (!valor || typeof valor !== "object") {
    return null;
  }
  const bruto = valor as Partial<CodeTask>;
  if (
    typeof bruto.id !== "string" ||
    typeof bruto.title !== "string" ||
    !Array.isArray(bruto.entries)
  ) {
    return null;
  }
  const entradas: CodeEntry[] = [];
  for (const item of bruto.entries) {
    if (!item || typeof item !== "object") {
      continue;
    }
    const entrada = item as Partial<CodeEntry>;
    if (
      typeof entrada.id !== "string" ||
      typeof entrada.kind !== "string" ||
      typeof entrada.title !== "string" ||
      typeof entrada.body !== "string"
    ) {
      continue;
    }
    entradas.push({
      id: entrada.id,
      kind: entrada.kind as EntryKind,
      title: entrada.title,
      body: entrada.body,
      meta: typeof entrada.meta === "string" ? entrada.meta : undefined,
      status:
        entrada.status === "ok" || entrada.status === "err" || entrada.status === "run"
          ? entrada.status
          : undefined,
      pre: typeof entrada.pre === "string" ? entrada.pre : undefined,
    });
  }
  return {
    id: bruto.id,
    title: bruto.title,
    createdAt:
      typeof bruto.createdAt === "number" ? bruto.createdAt : agora(),
    updatedAt:
      typeof bruto.updatedAt === "number" ? bruto.updatedAt : agora(),
    cwd: typeof bruto.cwd === "string" ? bruto.cwd : "",
    entries: entradas.slice(-MAX_ENTRIES),
  };
}

export class CodeView {
  private bridge: DesktopCoreBridge | null = null;
  private info: BridgeInfo | null = null;
  private workspace = "";
  private cwd = "";
  private tools: readonly ToolMetadata[] = [];
  private tasks: CodeTask[] = [];
  private currentTaskId: string | null = null;
  private mode: CodeMode = "task";
  private orb: NanoOrb | null = null;
  private pronto = false;
  private ultimoResultado = "Nada executado ainda.";

  constructor() {
    const canvas = query<HTMLCanvasElement>("#code-orb");
    if (canvas) {
      this.orb = new NanoOrb(canvas);
    }
    const modoSalvo = this.lerModo();
    this.mode = modoSalvo;
    this.carregarTarefas();
    this.ligarEventos();
    this.renderModo();
    this.renderTarefas();
    this.renderFerramentas();
    this.renderTranscript();
  }

  setBridge(bridge: DesktopCoreBridge, info: BridgeInfo): void {
    this.bridge = bridge;
    this.info = info;
    this.workspace = info.workspace;
    if (!this.cwd) {
      this.cwd = this.workspace;
    }
    this.pronto = true;
    const autonomia = query("#code-autonomy");
    if (autonomia) {
      autonomia.textContent = `autonomia ${info.autonomy}`;
    }
    const workspaceEl = query("#code-workspace");
    if (workspaceEl) {
      workspaceEl.textContent = "workspace local";
      workspaceEl.title = info.workspace;
    }
    this.renderCwd();
    this.renderFerramentas();
    void this.carregarFerramentas();
    void this.atualizarArquivos();
  }

  setTheme(): void {
    this.orb?.setTheme();
  }

  start(): void {
    this.orb?.refresh();
    this.renderCwd();
    if (this.pronto) {
      void this.atualizarArquivos();
    }
    query<HTMLTextAreaElement>("#code-input")?.focus();
  }

  stop(): void {
    this.orb?.stop();
  }

  /** API curta usada pelos testes de CDP. */
  debug(): Record<string, unknown> {
    return {
      workspace: this.workspace,
      cwd: this.cwd,
      mode: this.mode,
      tasks: this.tasks.length,
      current: this.currentTaskId,
      entries: this.currentTask()?.entries.length ?? 0,
      last: this.ultimoResultado,
      autonomy: this.info?.autonomy ?? "",
      code: this.info?.code ?? null,
    };
  }

  async executarComando(command: string): Promise<void> {
    if (!this.bridge || !command.trim()) {
      return;
    }
    const tarefa = this.garantirTarefa();
    this.adicionarEntrada(tarefa, {
      kind: "user",
      title: "comando",
      body: command,
    });
    await this.executarFerramenta(
      "run_command",
      {
        command_b64: b64url(command),
        cwd: this.cwd || this.workspace,
        timeout_seconds: 300,
      },
      { titulo: "run_command", detalhe: command },
    );
  }

  private lerModo(): CodeMode {
    try {
      return localStorage.getItem(MODE_KEY) === "command" ? "command" : "task";
    } catch {
      return "task";
    }
  }

  private salvarModo(): void {
    try {
      localStorage.setItem(MODE_KEY, this.mode);
    } catch {
      // sem localStorage: vale só nesta sessão
    }
  }

  private carregarTarefas(): void {
    try {
      const bruto = localStorage.getItem(STORAGE_KEY);
      if (!bruto) {
        return;
      }
      const lista = JSON.parse(bruto) as unknown;
      if (!Array.isArray(lista)) {
        return;
      }
      const tarefas: CodeTask[] = [];
      for (const item of lista) {
        const tarefa = normalizarTarefa(item);
        if (tarefa) {
          tarefas.push(tarefa);
        }
      }
      this.tasks = tarefas.slice(-MAX_TASKS);
      this.currentTaskId = this.tasks.at(-1)?.id ?? null;
    } catch {
      this.tasks = [];
    }
  }

  private persistir(): void {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(this.tasks.slice(-MAX_TASKS)));
    } catch {
      // armazenamento cheio/indisponível: mantém em memória
    }
  }

  private ligarEventos(): void {
    query<HTMLButtonElement>("#code-send")?.addEventListener("click", () => {
      void this.enviar();
    });
    query<HTMLTextAreaElement>("#code-input")?.addEventListener("keydown", (evento) => {
      if (evento.key === "Enter" && !evento.shiftKey) {
        evento.preventDefault();
        void this.enviar();
      }
    });
    query<HTMLButtonElement>("#code-new-task")?.addEventListener("click", () => {
      const titulo = window.prompt("Título da tarefa:", "Nova tarefa");
      if (titulo !== null) {
        this.criarTarefa(titulo.trim() || "Nova tarefa");
      }
    });
    query<HTMLButtonElement>("#code-clear")?.addEventListener("click", () => {
      const tarefa = this.currentTask();
      if (!tarefa) {
        return;
      }
      if (!window.confirm("Limpar a conversa desta tarefa?")) {
        return;
      }
      tarefa.entries = [];
      tarefa.updatedAt = agora();
      this.persistir();
      this.renderTranscript();
    });
    query<HTMLButtonElement>("#code-refresh")?.addEventListener("click", () => {
      void this.atualizarArquivos();
    });
    document.querySelectorAll<HTMLButtonElement>("[data-code-mode]").forEach((botao) => {
      botao.addEventListener("click", () => {
        const modo = botao.dataset.codeMode;
        if (modo === "task" || modo === "command") {
          this.mode = modo;
          this.salvarModo();
          this.renderModo();
        }
      });
    });
    document.querySelectorAll<HTMLButtonElement>("[data-code-quick]").forEach((botao) => {
      botao.addEventListener("click", () => {
        const acao = botao.dataset.codeQuick;
        const entrada = query<HTMLTextAreaElement>("#code-input");
        if (!entrada) {
          return;
        }
        if (acao === "list") {
          this.mode = "task";
          entrada.value = "listar";
        } else if (acao === "read") {
          this.mode = "task";
          entrada.value = "ler ";
        } else if (acao === "search") {
          this.mode = "task";
          entrada.value = "buscar ";
        } else if (acao === "write") {
          this.mode = "task";
          entrada.value = "escrever arquivo.txt :: conteúdo";
        } else if (acao === "run") {
          this.mode = "command";
          entrada.value = "git status";
        }
        this.renderModo();
        entrada.focus();
        entrada.setSelectionRange(entrada.value.length, entrada.value.length);
      });
    });
  }

  private renderModo(): void {
    document.querySelectorAll<HTMLButtonElement>("[data-code-mode]").forEach((botao) => {
      botao.classList.toggle("active", botao.dataset.codeMode === this.mode);
    });
    const dica = query("#code-hint");
    if (dica) {
      dica.textContent =
        this.mode === "command"
          ? "O texto vira um comando no PowerShell, com cwd no workspace."
          : "Ex.: listar, ler src/main.ts, buscar TODO, escrever nota.txt :: oi, rodar npm test";
    }
    const botao = query<HTMLButtonElement>("#code-send");
    if (botao) {
      botao.textContent = this.mode === "command" ? "Rodar comando" : "Executar tarefa";
    }
  }

  private renderCwd(): void {
    const alvo = query("#code-cwd");
    if (alvo) {
      alvo.textContent = this.cwd || this.workspace || "workspace";
      alvo.title = this.cwd || this.workspace;
    }
    const lado = query("#code-side-path");
    if (lado) {
      lado.textContent = this.cwd || this.workspace || "";
    }
    const tarefa = this.currentTask();
    if (tarefa && this.cwd) {
      tarefa.cwd = this.cwd;
    }
  }

  private renderFerramentas(): void {
    const lista = query<HTMLUListElement>("#code-tools");
    const contagem = query("#code-tool-count");
    if (contagem) {
      contagem.textContent = String(this.tools.length);
    }
    if (!lista) {
      return;
    }
    lista.replaceChildren();
    for (const ferramenta of this.tools) {
      const item = document.createElement("li");
      item.textContent = ferramenta.name;
      item.title = `${ferramenta.category} · risco ${ferramenta.risk}`;
      lista.append(item);
    }
  }

  private async carregarFerramentas(): Promise<void> {
    if (!this.bridge) {
      return;
    }
    try {
      this.tools = await this.bridge.listTools();
      this.renderFerramentas();
    } catch {
      // status da ponte já aparece no painel principal
    }
  }

  private renderTarefas(): void {
    const lista = query<HTMLUListElement>("#code-task-list");
    if (!lista) {
      return;
    }
    lista.replaceChildren();
    if (this.tasks.length === 0) {
      const vazio = document.createElement("li");
      vazio.className = "session-empty";
      vazio.textContent = "Nenhuma tarefa ainda.";
      lista.append(vazio);
      return;
    }
    for (const tarefa of [...this.tasks].reverse()) {
      const item = document.createElement("li");
      const botao = document.createElement("button");
      botao.type = "button";
      botao.classList.toggle("active", tarefa.id === this.currentTaskId);
      const titulo = document.createElement("span");
      titulo.textContent = tarefa.title;
      const meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent = `${tarefa.entries.length} passo(s) · ${formatarHora(tarefa.updatedAt)}`;
      botao.append(titulo, meta);
      botao.addEventListener("click", () => {
        this.currentTaskId = tarefa.id;
        this.cwd = tarefa.cwd || this.cwd;
        this.renderTarefas();
        this.renderCwd();
        this.renderTranscript();
        void this.atualizarArquivos();
      });
      item.append(botao);
      lista.append(item);
    }
  }

  private currentTask(): CodeTask | null {
    if (!this.currentTaskId) {
      return null;
    }
    return this.tasks.find((tarefa) => tarefa.id === this.currentTaskId) ?? null;
  }

  private criarTarefa(titulo: string): CodeTask {
    const tarefa: CodeTask = {
      id: novoId(),
      title: titulo || "Nova tarefa",
      createdAt: agora(),
      updatedAt: agora(),
      cwd: this.cwd || this.workspace,
      entries: [],
    };
    this.tasks.push(tarefa);
    this.tasks = this.tasks.slice(-MAX_TASKS);
    this.currentTaskId = tarefa.id;
    this.persistir();
    this.renderTarefas();
    this.renderTranscript();
    return tarefa;
  }

  private garantirTarefa(): CodeTask {
    return this.currentTask() ?? this.criarTarefa("Nova tarefa");
  }

  private adicionarEntrada(
    tarefa: CodeTask,
    entrada: Omit<CodeEntry, "id">,
  ): CodeEntry {
    const completa: CodeEntry = { id: novoId(), ...entrada };
    tarefa.entries.push(completa);
    tarefa.entries = tarefa.entries.slice(-MAX_ENTRIES);
    tarefa.updatedAt = agora();
    if (tarefa.title === "Nova tarefa" && completa.kind === "user") {
      tarefa.title = corta(completa.body.trim(), 42).replace(/\s+/g, " ");
      this.renderTarefas();
    }
    this.persistir();
    this.renderTranscript();
    return completa;
  }

  private atualizarEntrada(
    entrada: CodeEntry,
    mudancas: Partial<CodeEntry>,
  ): void {
    Object.assign(entrada, mudancas);
    const tarefa = this.currentTask();
    if (tarefa) {
      tarefa.updatedAt = agora();
    }
    this.persistir();
    this.renderTranscript();
    this.renderTarefas();
  }

  private renderTranscript(): void {
    const alvo = query<HTMLElement>("#code-transcript");
    if (!alvo) {
      return;
    }
    alvo.replaceChildren();
    const tarefa = this.currentTask();
    if (!tarefa || tarefa.entries.length === 0) {
      return;
    }
    for (const entrada of tarefa.entries) {
      alvo.append(this.renderEntrada(entrada));
    }
    alvo.scrollTop = alvo.scrollHeight;
  }

  private renderEntrada(entrada: CodeEntry): HTMLElement {
    const bloco = document.createElement("div");
    bloco.className = `code-entry ${entrada.kind}`;
    const cabecalho = document.createElement("div");
    cabecalho.className = "entry-role";
    const titulo = document.createElement("span");
    titulo.textContent = entrada.title;
    cabecalho.append(titulo);
    if (entrada.meta) {
      const meta = document.createElement("span");
      meta.textContent = entrada.meta;
      cabecalho.append(meta);
    }
    if (entrada.status) {
      const status = document.createElement("span");
      status.className = `code-status ${entrada.status}`;
      status.textContent =
        entrada.status === "run" ? "rodando" : entrada.status === "ok" ? "ok" : "erro";
      cabecalho.append(status);
    }
    bloco.append(cabecalho);
    if (entrada.body) {
      const corpo = document.createElement("div");
      corpo.className = "entry-body";
      corpo.textContent = entrada.body;
      bloco.append(corpo);
    }
    if (entrada.pre) {
      const pre = document.createElement("pre");
      pre.textContent = entrada.pre;
      bloco.append(pre);
    }
    return bloco;
  }

  private renderResultado(texto: string): void {
    this.ultimoResultado = texto;
    const alvo = query("#code-result");
    if (alvo) {
      alvo.textContent = texto;
    }
  }

  private async enviar(): Promise<void> {
    const entrada = query<HTMLTextAreaElement>("#code-input");
    const texto = entrada?.value.trim() ?? "";
    if (!texto) {
      return;
    }
    if (!this.bridge) {
      this.adicionarEntrada(this.garantirTarefa(), {
        kind: "error",
        title: "ponte",
        body: "Ponte não configurada; nenhuma ferramenta foi executada.",
      });
      return;
    }
    if (entrada) {
      entrada.value = "";
    }
    if (this.mode === "command") {
      await this.executarComando(texto);
      return;
    }
    await this.executarTarefa(texto);
  }

  private async executarTarefa(texto: string): Promise<void> {
    const tarefa = this.garantirTarefa();
    this.adicionarEntrada(tarefa, { kind: "user", title: "tarefa", body: texto });
    const passos = this.planejar(texto);
    if (passos.length === 0) {
      this.adicionarEntrada(tarefa, {
        kind: "note",
        title: "sem plano",
        body:
          "Ainda não há modelo de linguagem configurado para interpretar texto livre. " +
          "Use o modo Comando ou um dos atalhos: listar, ler, buscar, escrever, rodar.",
      });
      return;
    }
    this.adicionarEntrada(tarefa, {
      kind: "agent",
      title: "plano local",
      body: passos.map((passo, indice) => `${indice + 1}. ${this.rotuloPasso(passo)}`).join("\n"),
      meta: `${passos.length} passo(s)`,
    });
    for (const passo of passos) {
      if (passo.kind === "note") {
        this.adicionarEntrada(tarefa, {
          kind: "note",
          title: "nota",
          body: passo.text,
        });
        continue;
      }
      try {
        await this.executarPasso(passo);
      } catch {
        // o erro já virou entrada de ferramenta; interrompe o plano
        break;
      }
    }
  }

  private planejar(texto: string): Step[] {
    const limpo = texto.trim();
    if (!limpo) {
      return [];
    }
    const comando = limpo.match(/^[$!`]\s*(.+)$/);
    if (comando) {
      return [{ kind: "run", command: comando[1].trim() }];
    }
    const listar = limpo.match(/^(?:listar|ls|dir|list)\b\s*(.*)$/i);
    if (listar) {
      const alvo = listar[1].trim();
      return [{ kind: "list", path: alvo ? juntarCaminho(this.cwd, alvo) : this.cwd }];
    }
    const ler = limpo.match(/^(?:ler|cat|abrir|open|read)\s+(.+)$/i);
    if (ler) {
      return [{ kind: "read", path: juntarCaminho(this.cwd, ler[1].trim()) }];
    }
    const buscar = limpo.match(/^(?:buscar|grep|procurar|search)\s+(.+)$/i);
    if (buscar) {
      let padrao = buscar[1].trim();
      let alvo = this.cwd;
      const em = padrao.match(/^(.*?)\s+(?:em|in)\s+(.+)$/i);
      if (em) {
        padrao = em[1].trim();
        alvo = juntarCaminho(this.cwd, em[2].trim());
      }
      return [{ kind: "search", pattern: padrao, path: alvo }];
    }
    const escrever = limpo.match(
      /^(?:escrever|criar|write|touch)\s+(.+?)(?:\s*::\s*([\s\S]*))?$/i,
    );
    if (escrever) {
      const alvo = escrever[1].trim();
      let conteudo = escrever[2];
      if (conteudo === undefined) {
        conteudo = window.prompt(`Conteúdo de ${alvo}:`, "") ?? "";
      }
      return [
        {
          kind: "write",
          path: juntarCaminho(this.cwd, alvo),
          content: conteudo,
        },
      ];
    }
    const diretorio = limpo.match(/^(?:mkdir|pasta|criar pasta)\s+(.+)$/i);
    if (diretorio) {
      return [{ kind: "mkdir", path: juntarCaminho(this.cwd, diretorio[1].trim()) }];
    }
    const rodar = limpo.match(/^(?:rodar|run|executar|exec|comando|cmd)\s+(.+)$/i);
    if (rodar) {
      return [{ kind: "run", command: rodar[1].trim() }];
    }
    if (
      /^(git|npm|npx|pnpm|yarn|node|python|py|pip|cargo|rustc|dotnet|go|pytest|make|docker|powershell|pwsh|where|winget)\b/i.test(
        limpo,
      )
    ) {
      return [{ kind: "run", command: limpo }];
    }
    return [];
  }

  private rotuloPasso(passo: Step): string {
    switch (passo.kind) {
      case "list":
        return `listar ${passo.path}`;
      case "read":
        return `ler ${passo.path}`;
      case "search":
        return `buscar "${passo.pattern}" em ${passo.path}`;
      case "write":
        return `escrever ${passo.path} (${passo.content.length} caractere(s))`;
      case "mkdir":
        return `criar diretório ${passo.path}`;
      case "run":
        return `rodar ${passo.command}`;
      default:
        return passo.text;
    }
  }

  private async executarPasso(passo: Step): Promise<void> {
    switch (passo.kind) {
      case "list":
        await this.executarFerramenta(
          "list_dir",
          { path: passo.path, max_entries: 500 },
          { titulo: "list_dir", detalhe: passo.path },
        );
        return;
      case "read":
        await this.executarFerramenta(
          "read_file",
          { path: passo.path, max_bytes: 100000 },
          { titulo: "read_file", detalhe: passo.path },
        );
        return;
      case "search":
        await this.executarFerramenta(
          "search_text",
          { path: passo.path, pattern: passo.pattern, max_matches: 100 },
          { titulo: "search_text", detalhe: `${passo.pattern} em ${passo.path}` },
        );
        return;
      case "write":
        await this.executarFerramenta(
          "write_file",
          { path: passo.path, content_b64: b64url(passo.content) },
          { titulo: "write_file", detalhe: passo.path },
        );
        return;
      case "mkdir":
        await this.executarFerramenta(
          "make_dir",
          { path: passo.path },
          { titulo: "make_dir", detalhe: passo.path },
        );
        return;
      case "run":
        await this.executarFerramenta(
          "run_command",
          {
            command_b64: b64url(passo.command),
            cwd: this.cwd || this.workspace,
            timeout_seconds: 300,
          },
          { titulo: "run_command", detalhe: passo.command },
        );
        return;
      default:
        return;
    }
  }

  private async executarFerramenta(
    nome: string,
    argumentos: Record<string, unknown>,
    rotulo: { titulo: string; detalhe: string },
  ): Promise<unknown> {
    const tarefa = this.garantirTarefa();
    const entrada = this.adicionarEntrada(tarefa, {
      kind: "tool",
      title: rotulo.titulo,
      body: rotulo.detalhe,
      status: "run",
    });
    this.orb?.pulse(0.85);
    try {
      const resultado = (await this.bridge!.runTool(nome, argumentos)) as ToolRun;
      if (!resultado || resultado.ok === false) {
        throw new Error(resultado?.error || "ferramenta negada");
      }
      const visao = this.descreverResultado(nome, resultado.output);
      this.atualizarEntrada(entrada, {
        status: "ok",
        meta: visao.meta,
        body: visao.body,
        pre: visao.pre,
      });
      this.renderResultado(visao.pre || visao.body || "ok");
      this.orb?.relax();
      return resultado.output;
    } catch (erro) {
      const mensagem = erro instanceof Error ? erro.message : String(erro);
      this.atualizarEntrada(entrada, {
        status: "err",
        meta: "erro",
        body: mensagem,
      });
      this.renderResultado(mensagem);
      this.orb?.relax();
      throw erro;
    }
  }

  private descreverResultado(
    nome: string,
    saida: unknown,
  ): { meta: string; body: string; pre?: string } {
    if (nome === "run_command") {
      const dados = saida as CommandOutput;
      const codigo = Number(dados?.exit_code ?? -1);
      const ok = codigo === 0 && !dados?.timed_out;
      const partes: string[] = [];
      if (dados?.stdout) {
        partes.push(dados.stdout.trimEnd());
      }
      if (dados?.stderr) {
        partes.push(`[stderr]\n${dados.stderr.trimEnd()}`);
      }
      if (dados?.timed_out) {
        partes.push("[timeout] o comando foi encerrado no limite.");
      }
      if (partes.length === 0) {
        partes.push("(sem saída)");
      }
      return {
        meta: `exit ${codigo} · ${formatarDuracao(Number(dados?.duration_ms ?? 0))}${
          ok ? "" : " · falhou"
        }`,
        body: dados?.command ? `$ ${dados.command}` : "",
        pre: corta(partes.join("\n\n"), MAX_STORED_TEXT),
      };
    }
    if (nome === "list_dir") {
      const dados = saida as DirOutput;
      const entradas = Array.isArray(dados?.entries) ? dados.entries : [];
      const linhas = entradas.map(
        (item) =>
          `${item.type === "dir" ? "dir " : "arq "} ${item.name}${
            item.type === "file" ? `  ${item.size} B` : ""
          }`,
      );
      if (typeof dados?.path === "string") {
        this.cwd = dados.path;
        this.renderCwd();
        void this.atualizarArquivos(dados);
      }
      return {
        meta: `${entradas.length} entrada(s)${dados?.truncated ? " · truncado" : ""}`,
        body: dados?.path ? `cwd: ${dados.path}` : "",
        pre: linhas.length > 0 ? linhas.join("\n") : "(vazio)",
      };
    }
    if (nome === "read_file") {
      const texto = typeof saida === "string" ? saida : textoPlano(saida);
      return {
        meta: `${texto.length} caractere(s)`,
        body: "conteúdo lido",
        pre: corta(texto, MAX_STORED_TEXT),
      };
    }
    if (nome === "search_text") {
      const dados = saida as SearchOutput;
      const matches = Array.isArray(dados?.matches) ? dados.matches : [];
      const linhas = matches.map(
        (item: { path: string; line: number; text: string }) =>
          `${item.path}:${item.line}: ${item.text}`,
      );
      return {
        meta: `${matches.length} ocorrência(s) · ${dados?.files_scanned ?? 0} arquivo(s)`,
        body: dados?.pattern ? `padrão: ${dados.pattern}` : "",
        pre: linhas.length > 0 ? corta(linhas.join("\n"), MAX_STORED_TEXT) : "(nenhuma ocorrência)",
      };
    }
    if (nome === "write_file") {
      const dados = saida as WriteOutput;
      const linha = `${dados?.created ? "criado" : "atualizado"} ${dados?.path ?? ""} (${dados?.bytes ?? 0} B)`;
      this.registrarAlteracao(dados?.path ?? "", dados?.created ? "add" : "edit");
      void this.atualizarArquivos();
      return { meta: `${dados?.bytes ?? 0} B`, body: linha };
    }
    if (nome === "make_dir") {
      const dados = saida as { path?: string; created?: boolean };
      this.registrarAlteracao(dados?.path ?? "", "dir");
      void this.atualizarArquivos();
      return {
        meta: dados?.created ? "criado" : "existente",
        body: dados?.path ?? "",
      };
    }
    return { meta: "ok", body: textoPlano(saida) };
  }

  private registrarAlteracao(caminho: string, tipo: "add" | "edit" | "dir"): void {
    const lista = query<HTMLUListElement>("#code-changes");
    if (!lista) {
      return;
    }
    const item = document.createElement("li");
    item.className = tipo === "add" ? "change-add" : "";
    const horario = new Date().toLocaleTimeString();
    item.textContent = `${tipo === "dir" ? "dir" : tipo === "add" ? "+" : "~"} ${caminho} · ${horario}`;
    lista.prepend(item);
    while (lista.children.length > 12) {
      lista.lastElementChild?.remove();
    }
  }

  private async atualizarArquivos(jaCarregado?: DirListing): Promise<void> {
    if (!this.bridge) {
      return;
    }
    const lista = query<HTMLUListElement>("#code-files");
    if (!lista) {
      return;
    }
    try {
      let dados = jaCarregado;
      if (!dados) {
        const resultado = (await this.bridge.runTool("list_dir", {
          path: this.cwd || this.workspace,
          max_entries: 500,
        })) as ToolRun;
        if (!resultado || resultado.ok === false) {
          throw new Error(resultado?.error || "list_dir negado");
        }
        dados = resultado.output as DirListing;
      }
      if (!dados || !Array.isArray(dados.entries)) {
        return;
      }
      this.cwd = dados.path || this.cwd;
      this.renderCwd();
      lista.replaceChildren();
      if (dados.entries.length === 0) {
        const vazio = document.createElement("li");
        vazio.className = "entry-empty";
        vazio.textContent = "Pasta vazia.";
        lista.append(vazio);
        return;
      }
      for (const entrada of dados.entries) {
        const item = document.createElement("li");
        const tipo = document.createElement("span");
        tipo.className = "entry-kind";
        tipo.textContent = entrada.type === "dir" ? "dir" : "arq";
        const botao = document.createElement("button");
        botao.type = "button";
        botao.textContent = entrada.name;
        botao.title = entrada.path;
        botao.addEventListener("click", () => {
          if (entrada.type === "dir") {
            this.cwd = entrada.path;
            this.renderCwd();
            void this.atualizarArquivos();
          } else if (entrada.type === "file") {
            const tarefa = this.garantirTarefa();
            this.adicionarEntrada(tarefa, {
              kind: "user",
              title: "abrir",
              body: entrada.path,
            });
            void this.executarFerramenta(
              "read_file",
              { path: entrada.path, max_bytes: 100000 },
              { titulo: "read_file", detalhe: entrada.path },
            );
          }
        });
        item.append(tipo, botao);
        lista.append(item);
      }
    } catch (erro) {
      lista.replaceChildren();
      const falha = document.createElement("li");
      falha.className = "entry-empty";
      falha.textContent = erro instanceof Error ? erro.message : String(erro);
      lista.append(falha);
    }
  }
}

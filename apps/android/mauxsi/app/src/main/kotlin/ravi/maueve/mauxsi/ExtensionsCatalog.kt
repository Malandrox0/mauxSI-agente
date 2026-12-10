package ravi.maueve.mauxsi

/**
 * Catalogo da aba Extensoes (Skills | Plugins | Conectores).
 *
 * Fonte: pesquisa de 09/12/2026 sobre conectores, plugins e skills do Claude
 * (report.md em research_notes/claude-connectors-plugins-skills-mauxsi-20261209-2359).
 * Regras copiadas do Claude / Claude Code:
 * - skill = procedimento em SKILL.md, carrega tarde (so nome+descricao no inicio);
 *   plugin = pacote que junta skills + agentes + hooks + servidores MCP;
 *   conector = ligacao ao vivo com um servico, via MCP remoto (Streamable HTTP).
 * - ligar != instalar; desligar != desinstalar.
 * - leitura = Always allow; escrita = Needs approval; apagar/publicar = Always ask.
 * - selos de confianca: Built-in / Verificado / Comunidade / Personalizado.
 * - Tool access: Auto por padrao; On demand a partir de 10 itens ativos.
 *
 * Tudo aqui e DADO declarativo: nenhum item executa codigo so por estar
 * listado. Instalar uma skill/plugin cria um manifesto JSON validado pelo
 * ExtensionStore (ferramentas so do KNOWN_TOOLS, endpoint so HTTPS/local).
 * Conector nao executa nada sem teste e aprovacao explicita.
 *
 * Nao ha servidor MCP por stdio no Android (o celular nao dispara
 * subprocessos): conectores MCP sao sempre Streamable HTTP (ver McpClient).
 */
enum class ExtensionKind { SKILL, PLUGIN, CONNECTOR }

enum class ExtensionTrust { BUILTIN, VERIFIED, COMMUNITY, CUSTOM }

enum class PermissionLevel(val label: String) {
    ALWAYS_ALLOW("Sempre permitir"),
    NEEDS_APPROVAL("Pedir aprovacao"),
    ALWAYS_ASK("Perguntar sempre"),
    BLOCKED("Bloqueado")
}

data class ExtensionItem(
    val id: String,
    val kind: ExtensionKind,
    val name: String,
    val description: String,
    val version: String,
    val author: String,
    val trust: ExtensionTrust,
    val category: String,
    /** Frases/gatilhos que fazem o agente lembrar desta extensao. */
    val triggers: List<String>,
    /** O que ela adiciona (skills, comandos, ferramentas MCP, LSP). */
    val adds: List<String>,
    /** Ferramentas de leitura (sempre permitidas quando ligada). */
    val readTools: List<String>,
    /** Ferramentas de escrita (sempre pedem aprovacao). */
    val writeTools: List<String>,
    /** Custo "sempre ligado" em tokens/sessao (estimativa, ~100 por descricao). */
    val alwaysOnTokens: Int,
    /** Ligada por padrao no modo vibecoding (primeira execucao). */
    val defaultOn: Boolean,
    /** true quando o item executa codigo de terceiros (hooks, MCP, binario). */
    val runsCode: Boolean,
    /** Instrucoes curtas embutidas no manifesto quando instalada. */
    val instructions: String,
    /** URL de referencia do conector/servidor (DADO, nao executado). */
    val url: String = ""
) {
    val trustLabel: String
        get() = when (trust) {
            ExtensionTrust.BUILTIN -> "Embutido"
            ExtensionTrust.VERIFIED -> "Verificado"
            ExtensionTrust.COMMUNITY -> "Comunidade"
            ExtensionTrust.CUSTOM -> "Personalizado"
        }
    val kindLabel: String
        get() = when (kind) {
            ExtensionKind.SKILL -> "Skill"
            ExtensionKind.PLUGIN -> "Plugin"
            ExtensionKind.CONNECTOR -> "Conector"
        }
}

object ExtensionsCatalog {

    /** A partir de ~10 itens ativos, o acesso a ferramentas vira On demand. */
    const val TOOL_ACCESS_THRESHOLD = 10

    fun toolAccess(activeCount: Int): String =
        if (activeCount >= TOOL_ACCESS_THRESHOLD) "On demand" else "Auto"

    /** Soma do custo "sempre ligado" dos itens ativos. */
    fun alwaysOnTokens(items: List<ExtensionItem>): Int = items.sumOf { it.alwaysOnTokens }

    val items: List<ExtensionItem> = listOf(
        ExtensionItem(
            id = "skill:frontend-design",
            kind = ExtensionKind.SKILL,
            name = "frontend-design",
            description = "Empurra a interface para longe dos padroes prontos: layout, tipografia e cor com cara propria.",
            version = "1",
            author = "anthropics/skills",
            trust = ExtensionTrust.VERIFIED,
            category = "Design",
            triggers = listOf("melhore o visual", "deixe a tela bonita", "design da interface"),
            adds = listOf("skill frontend-design"),
            readTools = listOf("read_file", "search_text"),
            writeTools = listOf("write_file"),
            alwaysOnTokens = 100,
            defaultOn = true,
            runsCode = false,
            instructions = "Ao criar ou revisar uma tela, proponha um visual proprio (sem cara de template): " +
                "hierarquia clara, uma cor de destaque e espacamento generoso. Explique em uma frase o que mudou."
        ),
        ExtensionItem(
            id = "skill:webapp-testing",
            kind = ExtensionKind.SKILL,
            name = "webapp-testing",
            description = "Verifica o app rodando (navegador/E2E) antes de dizer que esta pronto.",
            version = "1",
            author = "anthropics/skills",
            trust = ExtensionTrust.VERIFIED,
            category = "Revisao",
            triggers = listOf("teste o app", "confira se funciona", "verifique na tela"),
            adds = listOf("skill webapp-testing"),
            readTools = listOf("read_file", "search_text"),
            writeTools = listOf(),
            alwaysOnTokens = 100,
            defaultOn = true,
            runsCode = false,
            instructions = "Antes de declarar uma tela pronta, descreva como ela seria verificada " +
                "rodando (o que abrir, o que clicar, o que deveria aparecer) e o que falhou, se falhar."
        ),
        ExtensionItem(
            id = "skill:code-review",
            kind = ExtensionKind.SKILL,
            name = "code-review",
            description = "Revisa o codigo antes de commitar: erros, riscos e o que pode quebrar.",
            version = "1",
            author = "embutido",
            trust = ExtensionTrust.BUILTIN,
            category = "Revisao",
            triggers = listOf("revise o codigo", "tem algum erro", "revise antes de enviar"),
            adds = listOf("skill code-review"),
            readTools = listOf("read_file", "search_text"),
            writeTools = listOf(),
            alwaysOnTokens = 100,
            defaultOn = true,
            runsCode = false,
            instructions = "Ao revisar, liste primeiro o que pode quebrar em execucao, depois estilo. " +
                "Nunca aprove codigo que voce nao leu."
        ),
        ExtensionItem(
            id = "skill:run",
            kind = ExtensionKind.SKILL,
            name = "run",
            description = "Lanca e dirige o app: o laco construir -> ver rodando -> corrigir.",
            version = "1",
            author = "embutido",
            trust = ExtensionTrust.BUILTIN,
            category = "Construir",
            triggers = listOf("rode o app", "inicie o projeto", "execute e veja"),
            adds = listOf("skill run"),
            readTools = listOf("list_dir", "read_file"),
            writeTools = listOf("run_command"),
            alwaysOnTokens = 100,
            defaultOn = true,
            runsCode = false,
            instructions = "Para rodar o app, use os comandos do projeto e mostre a saida real. " +
                "Se falhar, leia o erro antes de tentar de novo."
        ),
        ExtensionItem(
            id = "skill:verify",
            kind = ExtensionKind.SKILL,
            name = "verify",
            description = "Confirma que a mudanca faz o que deveria fazer, com evidencia.",
            version = "1",
            author = "embutido",
            trust = ExtensionTrust.BUILTIN,
            category = "Revisao",
            triggers = listOf("confirme que funciona", "prove que mudou", "verifique a mudanca"),
            adds = listOf("skill verify"),
            readTools = listOf("read_file", "search_text"),
            writeTools = listOf(),
            alwaysOnTokens = 100,
            defaultOn = true,
            runsCode = false,
            instructions = "Nunca declare pronto sem evidencia: cite o arquivo, o trecho ou a " +
                "saida que prova que a mudanca funcionou."
        ),
        ExtensionItem(
            id = "skill:doctor",
            kind = ExtensionKind.SKILL,
            name = "doctor",
            description = "Checagem de setup (nucleo, provedor, modelo). Manual: nao carrega sozinho.",
            version = "1",
            author = "embutido",
            trust = ExtensionTrust.BUILTIN,
            category = "Construir",
            triggers = listOf("verifique o setup", "diagnostico", "o que falta configurar"),
            adds = listOf("skill doctor"),
            readTools = listOf("list_dir", "read_file"),
            writeTools = listOf(),
            alwaysOnTokens = 0,
            defaultOn = false,
            runsCode = false,
            instructions = "Ao diagnosticar, confira nesta ordem: nucleo local, provedor, modelo, " +
                "pasta do projeto. Diga o que falta, sem inventar."
        ),
        ExtensionItem(
            id = "skill:docx",
            kind = ExtensionKind.SKILL,
            name = "docx",
            description = "Cria e le documentos Word quando o agente precisa entregar um arquivo.",
            version = "1",
            author = "anthropics/skills",
            trust = ExtensionTrust.VERIFIED,
            category = "Docs",
            triggers = listOf("crie um documento", "exporte em Word", "gere um docx"),
            adds = listOf("skill docx"),
            readTools = listOf("read_file"),
            writeTools = listOf("write_file"),
            alwaysOnTokens = 100,
            defaultOn = true,
            runsCode = false,
            instructions = "Ao entregar um documento, estruture com titulo, secoes curtas e conclusao. " +
                "O arquivo final e gravado pelo nucleo, com aprovacao."
        ),
        ExtensionItem(
            id = "skill:xlsx",
            kind = ExtensionKind.SKILL,
            name = "xlsx",
            description = "Cria e le planilhas quando o agente precisa entregar uma tabela.",
            version = "1",
            author = "anthropics/skills",
            trust = ExtensionTrust.VERIFIED,
            category = "Docs",
            triggers = listOf("crie uma planilha", "exporte em Excel", "gere um xlsx"),
            adds = listOf("skill xlsx"),
            readTools = listOf("read_file"),
            writeTools = listOf("write_file"),
            alwaysOnTokens = 100,
            defaultOn = true,
            runsCode = false,
            instructions = "Ao entregar uma planilha, organize em colunas nomeadas e uma linha por item. " +
                "Nao invente numeros: use so os dados lidos."
        ),
        ExtensionItem(
            id = "skill:pptx",
            kind = ExtensionKind.SKILL,
            name = "pptx",
            description = "Cria apresentacoes quando o agente precisa entregar slides.",
            version = "1",
            author = "anthropics/skills",
            trust = ExtensionTrust.VERIFIED,
            category = "Docs",
            triggers = listOf("crie slides", "faca uma apresentacao", "gere um pptx"),
            adds = listOf("skill pptx"),
            readTools = listOf("read_file"),
            writeTools = listOf("write_file"),
            alwaysOnTokens = 100,
            defaultOn = true,
            runsCode = false,
            instructions = "Ao entregar slides, use um titulo por slide e no maximo 5 pontos por slide."
        ),
        ExtensionItem(
            id = "skill:pdf",
            kind = ExtensionKind.SKILL,
            name = "pdf",
            description = "Le e resume PDFs quando o agente precisa entender um documento.",
            version = "1",
            author = "anthropics/skills",
            trust = ExtensionTrust.VERIFIED,
            category = "Docs",
            triggers = listOf("leia este pdf", "resuma o documento", "o que diz o pdf"),
            adds = listOf("skill pdf"),
            readTools = listOf("read_file", "search_text"),
            writeTools = listOf(),
            alwaysOnTokens = 100,
            defaultOn = true,
            runsCode = false,
            instructions = "Ao resumir um documento, cite a pagina ou o trecho de onde tirou cada fato."
        ),
        ExtensionItem(
            id = "connector:github-read",
            kind = ExtensionKind.CONNECTOR,
            name = "GitHub (leitura)",
            description = "Le arquivos, PRs e issues do GitHub. Escrita (criar PR/issue) pede aprovacao.",
            version = "1",
            author = "claude-plugins-official",
            trust = ExtensionTrust.VERIFIED,
            category = "Codigo",
            triggers = listOf("veja no github", "abra o repositorio", "liste as PRs"),
            adds = listOf("conector GitHub via MCP remoto"),
            readTools = listOf("read_file", "search_text"),
            writeTools = listOf("write_file"),
            alwaysOnTokens = 100,
            defaultOn = true,
            runsCode = false,
            instructions = "Use o GitHub so para ler, salvo quando o usuario pedir uma escrita " +
                "e aprovar. Nunca exponha tokens.",
            url = "https://github.com"
        ),
        ExtensionItem(
            id = "plugin:playwright",
            kind = ExtensionKind.PLUGIN,
            name = "playwright",
            description = "Verifica no navegador o que realmente aparece na tela (E2E).",
            version = "1",
            author = "claude-plugins-official",
            trust = ExtensionTrust.VERIFIED,
            category = "Revisao",
            triggers = listOf("teste no navegador", "abra e confira", "teste E2E"),
            adds = listOf("plugin playwright", "servidor MCP de navegador"),
            readTools = listOf("read_file", "search_text"),
            writeTools = listOf("run_command"),
            alwaysOnTokens = 100,
            defaultOn = true,
            runsCode = true,
            instructions = "Ao verificar no navegador, descreva o que deveria aparecer e o que " +
                "apareceu de fato. Print ou relato, nunca 'parece ok'."
        ),
        ExtensionItem(
            id = "plugin:context7",
            kind = ExtensionKind.PLUGIN,
            name = "context7",
            description = "Docs da versao exata da biblioteca, para o modelo nao inventar APIs.",
            version = "1",
            author = "claude-plugins-official",
            trust = ExtensionTrust.COMMUNITY,
            category = "Codigo",
            triggers = listOf("veja a documentacao", "qual a API desta versao", "docs da biblioteca"),
            adds = listOf("plugin context7", "servidor MCP de docs"),
            readTools = listOf("read_file", "search_text"),
            writeTools = listOf(),
            alwaysOnTokens = 100,
            defaultOn = true,
            runsCode = true,
            instructions = "Antes de usar uma API que voce nao conhece, consulte a documentacao " +
                "da versao do projeto. Nao invente assinaturas."
        ),
        ExtensionItem(
            id = "plugin:commit-commands",
            kind = ExtensionKind.PLUGIN,
            name = "commit-commands",
            description = "Comandos de commit, push e PR. Push e manual: nunca automatico.",
            version = "1",
            author = "claude-plugins-official",
            trust = ExtensionTrust.VERIFIED,
            category = "Codigo",
            triggers = listOf("faca commit", "envie para o github", "abra um PR"),
            adds = listOf("plugin commit-commands"),
            readTools = listOf("read_file", "search_text"),
            writeTools = listOf("run_command"),
            alwaysOnTokens = 100,
            defaultOn = true,
            runsCode = true,
            instructions = "Commit e push so com pedido e aprovacao do usuario, um de cada vez. " +
                "Nunca envie codigo sem revisar o diff."
        ),
        // --- Discover (desligado por padrao) --------------------------------
        ExtensionItem(
            id = "plugin:typescript-lsp",
            kind = ExtensionKind.PLUGIN,
            name = "typescript-lsp",
            description = "Diagnostico e ir-para-definicao em TypeScript. So vale se o projeto for TS.",
            version = "1",
            author = "claude-plugins-official",
            trust = ExtensionTrust.VERIFIED,
            category = "Codigo",
            triggers = listOf("erro de typescript", "onde esta definido"),
            adds = listOf("plugin typescript-lsp", "servidor de linguagem"),
            readTools = listOf("read_file", "search_text"),
            writeTools = listOf(),
            alwaysOnTokens = 100,
            defaultOn = false,
            runsCode = true,
            instructions = "Use o servidor de linguagem para diagnosticar erros de tipos antes de corrigir."
        ),
        ExtensionItem(
            id = "plugin:pyright-lsp",
            kind = ExtensionKind.PLUGIN,
            name = "pyright-lsp",
            description = "Diagnostico e ir-para-definicao em Python. So vale se o projeto for Python.",
            version = "1",
            author = "claude-plugins-official",
            trust = ExtensionTrust.VERIFIED,
            category = "Codigo",
            triggers = listOf("erro de python", "onde esta definido"),
            adds = listOf("plugin pyright-lsp", "servidor de linguagem"),
            readTools = listOf("read_file", "search_text"),
            writeTools = listOf(),
            alwaysOnTokens = 100,
            defaultOn = false,
            runsCode = true,
            instructions = "Use o servidor de linguagem para diagnosticar erros de tipos antes de corrigir."
        ),
        ExtensionItem(
            id = "skill:skill-creator",
            kind = ExtensionKind.SKILL,
            name = "skill-creator",
            description = "Ferramenta pro: escrever e medir as proprias skills.",
            version = "1",
            author = "anthropics/skills",
            trust = ExtensionTrust.VERIFIED,
            category = "Pro",
            triggers = listOf("crie uma skill", "escreva um SKILL.md"),
            adds = listOf("skill skill-creator"),
            readTools = listOf("read_file"),
            writeTools = listOf("write_file"),
            alwaysOnTokens = 100,
            defaultOn = false,
            runsCode = false,
            instructions = "Uma skill boa tem nome curto, descricao com o que faz e quando usar, " +
                "passos numerados e exemplos. Menos de 500 linhas."
        ),
        ExtensionItem(
            id = "skill:mcp-builder",
            kind = ExtensionKind.SKILL,
            name = "mcp-builder",
            description = "Ferramenta pro: construir servidores MCP.",
            version = "1",
            author = "anthropics/skills",
            trust = ExtensionTrust.VERIFIED,
            category = "Pro",
            triggers = listOf("crie um servidor MCP", "exponha ferramentas por MCP"),
            adds = listOf("skill mcp-builder"),
            readTools = listOf("read_file"),
            writeTools = listOf("write_file"),
            alwaysOnTokens = 100,
            defaultOn = false,
            runsCode = false,
            instructions = "Um servidor MCP expoe tools/list e tools/call por Streamable HTTP. " +
                "No Android, nada de stdio."
        ),
        ExtensionItem(
            id = "connector:vercel",
            kind = ExtensionKind.CONNECTOR,
            name = "Vercel",
            description = "Deploy e logs do projeto na Vercel. Desligado ate o usuario conectar.",
            version = "1",
            author = "claude-plugins-official",
            trust = ExtensionTrust.VERIFIED,
            category = "Deploy",
            triggers = listOf("publique na vercel", "veja os logs do deploy"),
            adds = listOf("conector Vercel via MCP remoto"),
            readTools = listOf("read_file"),
            writeTools = listOf("run_command"),
            alwaysOnTokens = 100,
            defaultOn = false,
            runsCode = false,
            instructions = "Deploy so com pedido e aprovacao do usuario.",
            url = "https://vercel.com"
        ),
        ExtensionItem(
            id = "connector:supabase",
            kind = ExtensionKind.CONNECTOR,
            name = "Supabase",
            description = "Banco e auth do projeto no Supabase. Desligado ate o usuario conectar.",
            version = "1",
            author = "claude-plugins-official",
            trust = ExtensionTrust.VERIFIED,
            category = "Deploy",
            triggers = listOf("veja o banco", "consulte o supabase"),
            adds = listOf("conector Supabase via MCP remoto"),
            readTools = listOf("read_file"),
            writeTools = listOf("run_command"),
            alwaysOnTokens = 100,
            defaultOn = false,
            runsCode = false,
            instructions = "Nunca exponha chaves de servico. Leitura primeiro; escrita so aprovada.",
            url = "https://supabase.com"
        ),
        ExtensionItem(
            id = "connector:figma",
            kind = ExtensionKind.CONNECTOR,
            name = "Figma",
            description = "Le designs do Figma. So vale se o usuario desenha no Figma.",
            version = "1",
            author = "claude-plugins-official",
            trust = ExtensionTrust.VERIFIED,
            category = "Design",
            triggers = listOf("veja o design no figma", "importe o layout"),
            adds = listOf("conector Figma via MCP remoto"),
            readTools = listOf("read_file"),
            writeTools = listOf(),
            alwaysOnTokens = 100,
            defaultOn = false,
            runsCode = false,
            instructions = "Use o Figma so como referencia de design; o codigo final e do projeto.",
            url = "https://figma.com"
        ),
        ExtensionItem(
            id = "connector:slack",
            kind = ExtensionKind.CONNECTOR,
            name = "Slack",
            description = "Le e envia mensagens do Slack do time. Desligado ate conectar.",
            version = "1",
            author = "claude-plugins-official",
            trust = ExtensionTrust.VERIFIED,
            category = "Time",
            triggers = listOf("veja o slack", "mande no slack"),
            adds = listOf("conector Slack via MCP remoto"),
            readTools = listOf("read_file"),
            writeTools = listOf("run_command"),
            alwaysOnTokens = 100,
            defaultOn = false,
            runsCode = false,
            instructions = "Enviar mensagem so com pedido e aprovacao do usuario.",
            url = "https://slack.com"
        ),
        ExtensionItem(
            id = "connector:linear",
            kind = ExtensionKind.CONNECTOR,
            name = "Linear",
            description = "Issues e tarefas do Linear. Desligado ate conectar.",
            version = "1",
            author = "claude-plugins-official",
            trust = ExtensionTrust.VERIFIED,
            category = "Time",
            triggers = listOf("veja as issues", "crie uma tarefa no linear"),
            adds = listOf("conector Linear via MCP remoto"),
            readTools = listOf("read_file"),
            writeTools = listOf("run_command"),
            alwaysOnTokens = 100,
            defaultOn = false,
            runsCode = false,
            instructions = "Criar ou mudar issue so com aprovacao.",
            url = "https://linear.app"
        ),
        ExtensionItem(
            id = "connector:notion",
            kind = ExtensionKind.CONNECTOR,
            name = "Notion",
            description = "Le e escreve paginas do Notion. Desligado ate conectar.",
            version = "1",
            author = "claude-plugins-official",
            trust = ExtensionTrust.VERIFIED,
            category = "Produtividade",
            triggers = listOf("veja no notion", "salve no notion"),
            adds = listOf("conector Notion via MCP remoto"),
            readTools = listOf("read_file"),
            writeTools = listOf("write_file"),
            alwaysOnTokens = 100,
            defaultOn = false,
            runsCode = false,
            instructions = "Escrever no Notion so com aprovacao.",
            url = "https://notion.so"
        ),
        ExtensionItem(
            id = "connector:sentry",
            kind = ExtensionKind.CONNECTOR,
            name = "Sentry",
            description = "Erros de producao no Sentry. So para triagem de producao.",
            version = "1",
            author = "claude-plugins-official",
            trust = ExtensionTrust.VERIFIED,
            category = "Deploy",
            triggers = listOf("veja os erros de producao", "o que quebrou no ar"),
            adds = listOf("conector Sentry via MCP remoto"),
            readTools = listOf("read_file"),
            writeTools = listOf(),
            alwaysOnTokens = 100,
            defaultOn = false,
            runsCode = false,
            instructions = "Use o Sentry so para ler erros de producao.",
            url = "https://sentry.io"
        )
    ) + llmHubTools()

    /**
     * As 18 ferramentas que o LLM Hub 4.8.1 lista na aba Ferramentas.
     * Entram como skills declarativas, TODAS desligadas: nenhuma executa
     * nada so por estar no catalogo. As que dependem de motor que o mauxSI
     * ainda nao tem (imagem, video, musica, voz) dizem isso na descricao.
     */
    private fun llmHubTools(): List<ExtensionItem> = listOf(
        llmHubTool("chat", "Chat IA",
            "Conversa geral com o modelo local ou o provedor escolhido.",
            "Responda em portugues, curto e direto, sem inventar fato."),
        llmHubTool("escrita", "Ajuda de Escrita",
            "Reescreve, resume e ajusta o tom de um texto.",
            "Reescreva o texto do usuario preservando o sentido; diga o que mudou em uma frase."),
        llmHubTool("tradutor", "Tradutor",
            "Traduz texto entre idiomas.",
            "Traduza e mostre o resultado; se houver ambiguidade, pergunte o idioma de destino."),
        llmHubTool("transcritor", "Transcritor",
            "Transcreve audio em texto (precisa de um modelo ASR do catalogo).",
            "Transcreva apenas o audio enviado; sem motor ASR carregado, diga que ainda nao esta disponivel."),
        llmHubTool("golpes", "Detector de Golpes",
            "Analisa mensagens suspeitas e explica o risco.",
            "Liste os sinais de golpe e recomende nao clicar nem pagar; nunca garanta que e seguro."),
        llmHubTool("imagens", "Gerador de Imagens",
            "Texto para imagem (precisa de motor de difusao, que o mauxSI ainda nao tem).",
            "Sem motor de imagem, explique que a geracao local nao esta disponivel e ofereca um prompt melhor."),
        llmHubTool("video", "Gerador de video",
            "Texto ou imagem para video (LTX-Video exige 8 GB+; so PC, como teste).",
            "Avise que geracao de video nao roda no celular e que no PC e apenas teste."),
        llmHubTool("vibecode", "VibeCode",
            "Escreve e revisa codigo a partir de uma ideia.",
            "Antes de codar, confirme o objetivo; escreva codigo completo e explique como testar."),
        llmHubTool("personas", "Personas",
            "Assume um papel combinado com o usuario.",
            "Pergunte o papel, o tom e o limite; mantenha o papel ate o usuario encerrar."),
        llmHubTool("melhorar", "Melhorar imagem",
            "Aumenta a resolucao de imagem (upscaler ainda nao incluido no app).",
            "Sem upscaler, explique que a melhoria local nao esta disponivel e sugira alternativas."),
        llmHubTool("borracha", "Borracha de objetos",
            "Remove objetos de uma foto (MI-GAN/LaMa ainda nao incluidos).",
            "Sem o motor de inpainting, explique que a borracha local nao esta disponivel."),
        llmHubTool("voz", "Chat de voz",
            "Conversa por voz com o agente.",
            "Use o STT/TTS do sistema quando o usuario pedir voz; sem permissao, peca para habilitar."),
        llmHubTool("camera", "Camera ao vivo",
            "Analisa a camera em tempo real (exige modelo de visao carregado).",
            "So descreva a imagem quando houver modelo de visao carregado; sem ele, diga que nao ve."),
        llmHubTool("agente", "Agente",
            "Executa tarefas com ferramentas, pedindo aprovacao por risco.",
            "Planeje em passos curtos e peca aprovacao antes de escrever, executar ou apagar."),
        llmHubTool("tts", "Texto para voz",
            "Le texto em voz alta (TTS do sistema; modelos TTS do catalogo ainda nao executam).",
            "Use o TTS do sistema quando disponivel; avise quando a voz do catalogo nao estiver pronta."),
        llmHubTool("musica", "Gerador de Musica",
            "Cria musica e efeitos (motores SoundGen/Stable Audio ainda nao incluidos).",
            "Explique que a geracao de musica local nao esta disponivel e ajude a descrever o pedido."),
        llmHubTool("midia", "Busca de midia",
            "Encontra fotos, videos e audios na pasta do projeto.",
            "Busque na pasta do projeto por nome e metadados; mostre o caminho de cada arquivo."),
        llmHubTool("momentos", "Momentos do video",
            "Destaca trechos de um video (depende de motor de video).",
            "Sem motor de video, liste os trechos pelo tempo informado pelo usuario.")
    )

    private fun llmHubTool(id: String, name: String, description: String, instruction: String) =
        ExtensionItem(
            id = "llmhub:" + id,
            kind = ExtensionKind.SKILL,
            name = name,
            description = description,
            version = "1",
            author = "LLM Hub 4.8.1 (catalogo)",
            trust = ExtensionTrust.BUILTIN,
            category = "LLM Hub",
            triggers = listOf(name.lowercase()),
            adds = listOf("skill " + name),
            readTools = listOf("read_file", "search_text"),
            writeTools = listOf(),
            alwaysOnTokens = 60,
            defaultOn = false,
            runsCode = false,
            instructions = instruction
        )

    fun byKind(kind: ExtensionKind): List<ExtensionItem> = items.filter { it.kind == kind }

    fun defaultOn(): List<ExtensionItem> = items.filter { it.defaultOn }

    fun categories(kind: ExtensionKind): List<String> =
        listOf("Todas") + byKind(kind).map { it.category }.distinct().sorted()

    /** Busca por nome, descricao ou gatilho (sem diferenciar maiusculas). */
    fun search(query: String, kind: ExtensionKind? = null): List<ExtensionItem> {
        val clean = query.trim().lowercase()
        val base = if (kind == null) items else byKind(kind)
        if (clean.isEmpty()) return base
        return base.filter { item ->
            item.name.lowercase().contains(clean) ||
                item.description.lowercase().contains(clean) ||
                item.triggers.any { it.lowercase().contains(clean) } ||
                item.category.lowercase().contains(clean)
        }
    }
}

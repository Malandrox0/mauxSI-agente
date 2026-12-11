/**
 * Orbe de "nanotecnologia" do mauxSI — porte do NanoOrbView.kt do Cell.
 *
 * Desenhado em Canvas 2D, sem imagens: esfera com glow, três anéis girados,
 * arco de scanner e 26 partículas em três órbitas. O nível sobe com
 * `pulse`/`setSpeaking`/`setVoice` e volta suavemente ao repouso.
 *
 * Apenas visual: não conhece Chat, Operar nem a ponte.
 */

export type OrbTheme = {
  a: string;
  b: string;
  text: string;
};

const IDLE = 0.32;

function withAlpha(hex: string, alpha: number): string {
  const normalizado = hex.trim().replace("#", "");
  if (normalizado.length !== 6) {
    return `rgba(255, 255, 255, ${alpha})`;
  }
  const r = parseInt(normalizado.slice(0, 2), 16);
  const g = parseInt(normalizado.slice(2, 4), 16);
  const b = parseInt(normalizado.slice(4, 6), 16);
  const a = Math.max(0, Math.min(1, alpha));
  return `rgba(${r}, ${g}, ${b}, ${a})`;
}

function colorsFromCss(): OrbTheme {
  const estilo = getComputedStyle(document.documentElement);
  const ler = (nome: string, fallback: string): string =>
    estilo.getPropertyValue(nome).trim() || fallback;
  return {
    a: ler("--orb-a", "#7C5CFF"),
    b: ler("--orb-b", "#20F2D2"),
    text: ler("--orb-text", "#EEF3FF"),
  };
}

export class NanoOrb {
  private readonly canvas: HTMLCanvasElement;
  private readonly ctx: CanvasRenderingContext2D | null;
  private theme: OrbTheme;
  private target = IDLE;
  private level = IDLE;
  private phase = 0;
  private lastFrame = 0;
  private frame = 0;
  private voiceLevel: number | null = null;
  private running = false;
  private width = 0;
  private height = 0;
  private dpr = 1;
  private readonly reduzido: boolean;

  constructor(canvas: HTMLCanvasElement) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.theme = colorsFromCss();
    this.reduzido = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.resize();
    window.addEventListener("resize", () => this.resize());
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) {
        this.stop();
      } else {
        this.start();
      }
    });
  }

  setTheme(theme?: OrbTheme): void {
    this.theme = theme ?? colorsFromCss();
    if (this.reduzido) {
      this.draw(0);
    }
  }

  /** Texto chegando (streaming) ou fala avançando. */
  pulse(strength = 0.6): void {
    const seguro = Math.max(0.2, Math.min(1, strength));
    this.target = Math.max(this.target, seguro);
  }

  setSpeaking(on: boolean): void {
    this.target = on ? 0.85 : IDLE;
  }

  /** Nível contínuo de voz (0..1). `null` desliga o modo microfone. */
  setVoice(level: number | null): void {
    this.voiceLevel = level;
  }

  relax(): void {
    this.target = IDLE;
  }

  getLevel(): number {
    return this.level;
  }

  start(): void {
    if (this.running) {
      return;
    }
    this.running = true;
    this.lastFrame = 0;
    this.draw(0.016);
    if (this.reduzido) {
      this.running = false;
      return;
    }
    this.frame = requestAnimationFrame((agora) => this.loop(agora));
  }

  /** Recalcula o tamanho (ex.: ao voltar para a aba Chat) e religa o loop. */
  refresh(): void {
    this.resize();
    this.start();
  }

  /** Avança um quadro manualmente (testes/depuração). */
  render(dt = 0.05): void {
    this.draw(Math.min(Math.max(dt, 0), 0.1));
  }

  stop(): void {
    this.running = false;
    cancelAnimationFrame(this.frame);
  }

  private resize(): void {
    const largura = this.canvas.clientWidth || 0;
    const altura = this.canvas.clientHeight || 0;
    this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.width = largura;
    this.height = altura;
    this.canvas.width = Math.max(1, Math.round(largura * this.dpr));
    this.canvas.height = Math.max(1, Math.round(altura * this.dpr));
    this.ctx?.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    if (this.width > 0 && this.height > 0) {
      this.draw(0.016);
    }
  }

  private loop(agora: number): void {
    if (!this.running) {
      return;
    }
    const dt = this.lastFrame === 0 ? 0.016 : (agora - this.lastFrame) / 1000;
    this.lastFrame = agora;
    this.draw(Math.min(dt, 0.1));
    this.frame = requestAnimationFrame((proximo) => this.loop(proximo));
  }

  private draw(dt: number): void {
    const ctx = this.ctx;
    if (!ctx || this.width <= 0 || this.height <= 0) {
      return;
    }

    const alvoVoz = this.voiceLevel === null ? IDLE : 0.18 + this.voiceLevel * 0.82;
    if (this.voiceLevel !== null) {
      this.target = Math.max(this.target, alvoVoz);
    }
    this.level += (this.target - this.level) * Math.min(1, dt * 4.2);
    this.target += (IDLE - this.target) * Math.min(1, dt * 1.4);
    this.phase += dt * (0.7 + this.level * 2.6);

    const w = this.width;
    const h = this.height;
    const cx = w * 0.5;
    const cy = h * 0.46;
    const base = Math.min(w, h) * 0.36;
    const radius =
      base * (0.94 + 0.05 * Math.sin(this.phase * 1.6) + 0.12 * this.level);

    ctx.clearRect(0, 0, w, h);
    this.drawGlow(cx, cy, radius);
    this.drawSphere(cx, cy, radius);
    this.drawRings(cx, cy, radius);
    this.drawElectrons(cx, cy, radius);
    this.drawSparks(cx, cy, radius);
  }

  private drawGlow(cx: number, cy: number, radius: number): void {
    const ctx = this.ctx;
    if (!ctx) {
      return;
    }
    const glowR = radius * (1.85 + 0.25 * this.level);
    const gradiente = ctx.createRadialGradient(cx, cy, 0, cx, cy, glowR);
    gradiente.addColorStop(0, withAlpha(this.theme.b, 0.17 + 0.31 * this.level));
    gradiente.addColorStop(0.55, withAlpha(this.theme.a, 0.086));
    gradiente.addColorStop(1, withAlpha(this.theme.a, 0));
    ctx.fillStyle = gradiente;
    ctx.beginPath();
    ctx.arc(cx, cy, glowR, 0, Math.PI * 2);
    ctx.fill();
  }

  private drawSphere(cx: number, cy: number, radius: number): void {
    const ctx = this.ctx;
    if (!ctx) {
      return;
    }
    const gradiente = ctx.createRadialGradient(
      cx - radius * 0.22,
      cy - radius * 0.28,
      0,
      cx - radius * 0.22,
      cy - radius * 0.28,
      radius * 1.05,
    );
    gradiente.addColorStop(0, withAlpha(this.theme.b, 0.59 + 0.35 * this.level));
    gradiente.addColorStop(0.62, withAlpha(this.theme.a, 0.47));
    gradiente.addColorStop(1, withAlpha(this.theme.a, 0));
    ctx.fillStyle = gradiente;
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 0.92, 0, Math.PI * 2);
    ctx.fill();

    ctx.lineWidth = 1.2;
    ctx.strokeStyle = withAlpha(this.theme.text, 0.16);
    ctx.beginPath();
    ctx.arc(cx, cy, radius * 0.93, 0, Math.PI * 2);
    ctx.stroke();
  }

  private drawRings(cx: number, cy: number, radius: number): void {
    const ctx = this.ctx;
    if (!ctx) {
      return;
    }
    for (let i = 0; i < 3; i += 1) {
      const tilt = 0.32 + i * 0.16;
      const rx = radius * (1.16 + i * 0.2);
      const ry = rx * tilt;
      ctx.lineWidth = 0.9 + 0.5 * this.level;
      ctx.strokeStyle = withAlpha(
        i % 2 === 0 ? this.theme.b : this.theme.a,
        0.133 + 0.18 * this.level,
      );
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(((this.phase * (14 + i * 9) + i * 55) * Math.PI) / 180);
      ctx.beginPath();
      ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }

    ctx.lineWidth = 2.2;
    ctx.strokeStyle = withAlpha(this.theme.b, 0.27 + 0.35 * this.level);
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(((this.phase * 46) * Math.PI) / 180);
    ctx.beginPath();
    ctx.arc(0, 0, radius * 1.02, 0, (46 * Math.PI) / 180);
    ctx.stroke();
    ctx.restore();
  }

  private drawElectrons(cx: number, cy: number, radius: number): void {
    const ctx = this.ctx;
    if (!ctx) {
      return;
    }
    for (let i = 0; i < 9; i += 1) {
      const lane = i % 3;
      const speed = 0.9 + lane * 0.35;
      const angulo = this.phase * speed + i * 0.6981317;
      const rx = radius * (1.16 + lane * 0.2);
      const ry = rx * (0.32 + lane * 0.16);
      const x = cx + Math.cos(angulo) * rx;
      const y = cy + Math.sin(angulo) * ry;
      ctx.fillStyle = withAlpha(
        i % 2 === 0 ? this.theme.text : this.theme.b,
        0.55 + 0.4 * this.level,
      );
      ctx.beginPath();
      ctx.arc(x, y, 1.8 + this.level * 1.2, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  private drawSparks(cx: number, cy: number, radius: number): void {
    const ctx = this.ctx;
    if (!ctx) {
      return;
    }
    const total = 72;
    for (let i = 0; i < total; i += 1) {
      const lane = i % 3;
      const speed = 0.55 + lane * 0.22;
      const angulo = this.phase * speed + i * 2.3999632;
      const rx = radius * (1.12 + lane * 0.19);
      const ry = rx * (0.34 + lane * 0.15);
      const x = cx + Math.cos(angulo) * rx;
      const y = cy + Math.sin(angulo) * ry;
      const perto = 0.5 + 0.5 * Math.sin(angulo * 2);
      ctx.fillStyle = withAlpha(
        i % 2 === 0 ? this.theme.b : this.theme.text,
        0.118 + 0.47 * this.level * (0.45 + perto),
      );
      ctx.beginPath();
      ctx.arc(x, y, 0.9 + perto * 1.5 + this.level * 0.9, 0, Math.PI * 2);
      ctx.fill();
    }
  }
}

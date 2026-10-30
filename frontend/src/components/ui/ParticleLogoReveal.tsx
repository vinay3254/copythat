import { useEffect, useRef } from "react";
import { LOGO_MASK } from "./logo_mask";

interface ParticleLogoRevealProps {
  dark: boolean;
  onComplete?: () => void;
}

interface Particle {
  px: number;
  py: number;
  tx: number;
  ty: number;
  x: number;
  y: number;
  vx: number;
  vy: number;
  d: number;
  ang: number;
  rad: number;
}

interface ConstellationNode {
  x: number;
  y: number;
  a: number;
  s: number;
  r: number;
}

export function ParticleLogoReveal({ dark, onComplete }: ParticleLogoRevealProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let animId = 0;
    let destroyed = false;

    // Palette: dark theme uses warm cream dots, light theme uses deep ink/navy dots
    const colRGB = dark ? "246, 239, 225" : "4, 27, 74";

    const mouse = { x: -999, y: -999 };
    let nodes: ConstellationNode[] = [];
    let particles: Particle[] = [];
    let pts: [number, number][] = [];
    let logoSize = 320;
    let sqSize = 3;
    let cx = 0;
    let cy = 0;
    let lastRegen = 0;

    const resize = () => {
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const w = window.innerWidth;
      const h = window.innerHeight;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      cx = w / 2;
      // Position logo slightly above center so caption fits below comfortably
      cy = Math.max(180, h / 2 - 40);
      logoSize = Math.min(w * 0.72, h * 0.48, 380);
      sqSize = Math.max(2, (2 / 200) * logoSize * 0.98);

      // Re-seed constellation nodes proportional to screen area
      nodes = Array.from({ length: Math.round((w * h) / 24000) }, () => ({
        x: Math.random() * w,
        y: Math.random() * h,
        a: Math.random() * Math.PI * 2,
        s: 0.08 + Math.random() * 0.18,
        r: 1.2 + Math.random() * 1.6,
      }));

      // Update particle targets
      particles.forEach((p) => {
        p.tx = cx - logoSize / 2 + p.px * logoSize;
        p.ty = cy - logoSize / 2 + p.py * logoSize;
      });
    };

    const regen = (force = false) => {
      const now = performance.now();
      if (!particles.length || (!force && now - lastRegen < 700)) return;
      lastRegen = now;
      particles.forEach((p) => {
        if (reduceMotion) {
          p.x = p.tx;
          p.y = p.ty;
          p.d = 0;
          return;
        }
        p.ang = Math.random() * Math.PI * 2;
        p.rad = logoSize * (0.75 + Math.random() * 0.18);
        p.x = cx + Math.cos(p.ang) * p.rad;
        p.y = cy + Math.sin(p.ang) * p.rad;
        p.vx = 0;
        p.vy = 0;
        p.d = now + (p.ang / (Math.PI * 2)) * 750 + Math.random() * 140;
      });
    };

    const loadMask = () => {
      const img = new Image();
      img.onload = () => {
        if (destroyed) return;
        const offCanvas = document.createElement("canvas");
        offCanvas.width = 200;
        offCanvas.height = 200;
        const offCtx = offCanvas.getContext("2d");
        if (!offCtx) return;
        offCtx.drawImage(img, 0, 0);
        const data = offCtx.getImageData(0, 0, 200, 200).data;
        pts = [];
        for (let y = 0; y < 200; y += 2) {
          for (let x = 0; x < 200; x += 2) {
            const idx = (y * 200 + x) * 4 + 3;
            if (data[idx] > 110) {
              pts.push([x / 200, y / 200]);
            }
          }
        }
        particles = pts.map((p) => ({
          px: p[0],
          py: p[1],
          tx: cx - logoSize / 2 + p[0] * logoSize,
          ty: cy - logoSize / 2 + p[1] * logoSize,
          x: 0,
          y: 0,
          vx: 0,
          vy: 0,
          d: 0,
          ang: 0,
          rad: 0,
        }));
        regen(true);
      };
      img.src = LOGO_MASK;
    };

    const handleMouseMove = (e: MouseEvent) => {
      mouse.x = e.clientX;
      mouse.y = e.clientY;
      const k = logoSize * 0.7;
      const inside = Math.abs(mouse.x - cx) < k && Math.abs(mouse.y - cy) < k;
      if (inside) {
        regen();
      }
    };

    const handleClick = () => {
      regen(true);
      if (onComplete) {
        // Quick complete on click if particles have already settled
        const now = performance.now();
        if (now - lastRegen > 1200) {
          onComplete();
        }
      }
    };

    resize();
    loadMask();

    window.addEventListener("resize", resize);
    window.addEventListener("mousemove", handleMouseMove);
    canvas.addEventListener("click", handleClick);

    const draw = (now: number) => {
      if (destroyed) return;
      const w = window.innerWidth;
      const h = window.innerHeight;

      ctx.clearRect(0, 0, w, h);

      // 1. Draw Constellation Background
      for (const n of nodes) {
        if (!reduceMotion) {
          n.x += Math.cos(n.a) * n.s;
          n.y += Math.sin(n.a) * n.s;
          n.a += (Math.random() - 0.5) * 0.04;
        }
        const dx = n.x - mouse.x;
        const dy = n.y - mouse.y;
        const dist = Math.hypot(dx, dy);
        if (dist < 120 && dist > 1) {
          n.x += (dx / dist) * (120 - dist) * 0.03;
          n.y += (dy / dist) * (120 - dist) * 0.03;
        }
        if (n.x < 0) n.x = w;
        if (n.x > w) n.x = 0;
        if (n.y < 0) n.y = h;
        if (n.y > h) n.y = 0;
      }

      for (let i = 0; i < nodes.length; i++) {
        const a = nodes[i];
        for (let j = i + 1; j < nodes.length; j++) {
          const b = nodes[j];
          const dist = Math.hypot(a.x - b.x, a.y - b.y);
          if (dist < 140) {
            ctx.strokeStyle = `rgba(${colRGB}, ${0.1 * (1 - dist / 140)})`;
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.stroke();
          }
        }
        ctx.fillStyle = `rgba(${colRGB}, 0.25)`;
        ctx.beginPath();
        ctx.arc(a.x, a.y, a.r, 0, Math.PI * 2);
        ctx.fill();
      }

      // 2. Draw Particle Logo
      ctx.fillStyle = `rgb(${colRGB})`;
      const R = logoSize * 0.16;
      let curAlpha = -1;

      for (const p of particles) {
        let alpha = 1;
        if (now < p.d) {
          p.ang += 0.045;
          p.x = cx + Math.cos(p.ang) * p.rad;
          p.y = cy + Math.sin(p.ang) * p.rad;
          alpha = 0.45;
        } else {
          p.vx += (p.tx - p.x) * 0.07;
          p.vy += (p.ty - p.y) * 0.07;
          const rx = p.x - cx;
          const ry = p.y - cy;
          const rl = Math.hypot(rx, ry) || 1;
          const sw = Math.min(1, Math.hypot(p.tx - p.x, p.ty - p.y) / logoSize) * 0.55;
          p.vx += (-ry / rl) * sw;
          p.vy += (rx / rl) * sw;

          const dx = p.x - mouse.x;
          const dy = p.y - mouse.y;
          const d2 = dx * dx + dy * dy;
          if (d2 < R * R && d2 > 1) {
            const dist = Math.sqrt(d2);
            const force = (1 - dist / R) * 2.4;
            p.vx += (dx / dist) * force;
            p.vy += (dy / dist) * force;
          }

          p.vx *= 0.82;
          p.vy *= 0.82;
          p.x += p.vx;
          p.y += p.vy;
        }

        if (alpha !== curAlpha) {
          ctx.globalAlpha = alpha;
          curAlpha = alpha;
        }
        ctx.fillRect(p.x - sqSize / 2, p.y - sqSize / 2, sqSize, sqSize);
      }
      ctx.globalAlpha = 1;

      animId = requestAnimationFrame(draw);
    };

    animId = requestAnimationFrame(draw);

    return () => {
      destroyed = true;
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", resize);
      window.removeEventListener("mousemove", handleMouseMove);
      canvas.removeEventListener("click", handleClick);
    };
  }, [dark, onComplete]);

  return (
    <canvas
      ref={canvasRef}
      className="absolute inset-0 w-full h-full cursor-pointer select-none"
      aria-label="Interactive particle logo"
    />
  );
}

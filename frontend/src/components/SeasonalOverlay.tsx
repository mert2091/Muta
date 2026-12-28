import { useEffect, useRef } from "react";

const SEASONAL_THEMES = new Set(["winter", "christmas", "newyear"]);

export function SeasonalOverlay({ theme, enabled }: { theme: string; enabled: boolean }) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const active = enabled && SEASONAL_THEMES.has(theme);

  useEffect(() => {
    if (!active) return;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reduceMotion =
      typeof window !== "undefined" &&
      window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduceMotion) return;

    let rafId = 0;
    let width = (canvas.width = window.innerWidth);
    let height = (canvas.height = window.innerHeight);

    const onResize = () => {
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
    };
    window.addEventListener("resize", onResize);

    type Particle = {
      x: number;
      y: number;
      r: number;
      vy: number;
      vx: number;
      alpha: number;
      phase: number;
      color: string;
    };

    const count = theme === "winter" ? 36 : theme === "newyear" ? 28 : 22;
    const particles: Particle[] = Array.from({ length: count }, (_, i) => {
      if (theme === "winter") {
        return {
          x: Math.random() * width,
          y: Math.random() * height,
          r: 1.1 + Math.random() * 2.1,
          vy: 0.28 + Math.random() * 0.55,
          vx: (Math.random() - 0.5) * 0.25,
          alpha: 0.22 + Math.random() * 0.42,
          phase: Math.random() * Math.PI * 2,
          color: "214, 248, 255",
        };
      }
      if (theme === "christmas") {
        const palette = ["246, 196, 106", "244, 91, 105", "110, 231, 183"];
        return {
          x: Math.random() * width,
          y: Math.random() * height,
          r: 1.6 + Math.random() * 3.2,
          vy: -0.14 - Math.random() * 0.22,
          vx: (Math.random() - 0.5) * 0.18,
          alpha: 0.12 + Math.random() * 0.22,
          phase: Math.random() * Math.PI * 2,
          color: palette[i % palette.length],
        };
      }
      // newyear champagne sparkles
      return {
        x: Math.random() * width,
        y: Math.random() * height,
        r: 1.0 + Math.random() * 1.9,
        vy: -0.25 - Math.random() * 0.45,
        vx: (Math.random() - 0.5) * 0.16,
        alpha: 0.18 + Math.random() * 0.36,
        phase: Math.random() * Math.PI * 2,
        color: i % 3 === 0 ? "255, 241, 201" : "242, 201, 107",
      };
    });

    let tick = 0;
    const draw = () => {
      tick += 0.018;
      ctx.clearRect(0, 0, width, height);
      for (const p of particles) {
        p.x += p.vx + Math.sin(tick + p.phase) * 0.14;
        p.y += p.vy;
        if (theme === "winter" && p.y > height + 8) {
          p.y = -8;
          p.x = Math.random() * width;
        } else if (theme !== "winter" && p.y < -8) {
          p.y = height + 8;
          p.x = Math.random() * width;
        }
        if (p.x < -8) p.x = width + 8;
        if (p.x > width + 8) p.x = -8;

        const twinkle = 0.65 + 0.35 * Math.sin(tick * 2.2 + p.phase);
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(${p.color}, ${(p.alpha * twinkle).toFixed(3)})`;
        ctx.fill();
      }
      rafId = window.requestAnimationFrame(draw);
    };

    rafId = window.requestAnimationFrame(draw);
    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener("resize", onResize);
    };
  }, [active, theme]);

  if (!active) return null;

  return (
    <>
      {theme === "christmas" && (
        <div className="garland-lights" aria-hidden="true">
          {Array.from({ length: 15 }, (_, i) => {
            const cls = i % 3 === 0 ? "gold" : i % 3 === 1 ? "cranberry" : "pine";
            return <span key={i} className={`garland-bulb ${cls}`} />;
          })}
        </div>
      )}
      <canvas
        ref={canvasRef}
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 z-10 h-full w-full"
      />
    </>
  );
}

import { useEffect, useRef, type RefObject } from "react";

// Paint at a fixed resolution. The mesh follows volume without React re-renders.
export default function Orb({
  level,
  state,
}: {
  level: RefObject<number>;
  state: string;
}) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = ref.current!,
      c = el.getContext("2d")!;
    const reduce = matchMedia("(prefers-reduced-motion: reduce)");
    let id = 0,
      last = -Infinity,
      env = 0,
      phase = 0;
    function paint(ms: number) {
      if (!reduce.matches) id = requestAnimationFrame(paint);
      if (document.hidden || ms - last < 1000 / 30) return;
      const dt = Math.min(60, ms - last);
      last = ms;
      env += (Math.min(1, level.current * 6) - env) * 0.23;
      phase += dt * (state === "Thinking" ? 0.002 : 0.00043 + env * 0.002);
      const t = phase,
        R = 308 + env * 9;
      c.setTransform(1, 0, 0, 1, 0, 0);
      c.clearRect(0, 0, 660, 660);
      c.translate(330, 330);
      c.scale(R, R);
      c.save();
      c.beginPath();
      c.arc(0, 0, 1, 0, Math.PI * 2);
      c.clip();
      const sky = c.createLinearGradient(-0.2, -1, 0.3, 1);
      [
        "#d1e9ff",
        "#f7fcff",
        "#9cceff",
        "#478cfa",
        "#345df1",
        "#95c9ff",
      ].forEach((color, i) => sky.addColorStop(i / 5, color));
      c.fillStyle = sky;
      c.fillRect(-1, -1, 2, 2);
      function light(x: number, y: number, r: number, color: string) {
        const g = c.createRadialGradient(x, y, 0, x, y, r);
        g.addColorStop(0, color);
        g.addColorStop(1, color.slice(0, 7) + "00");
        c.fillStyle = g;
        c.fillRect(-1, -1, 2, 2);
      }
      light(0.62, -0.39, 0.7, "#589dfcde");
      light(-0.72, -0.25, 0.7, "#91d6ffff");
      for (let layer = 0; layer < 4; layer++) {
        const a = t * 0.8 + layer * 1.8;
        const wave = (x: number, v: number) =>
          -0.34 +
          layer * 0.23 +
          0.36 * v +
          (0.19 + 0.05 * env) * Math.sin(x * 3.8 + a + v * 2.2) +
          0.12 * Math.sin(x * 2.7 - t + layer + v * 3) +
          0.08 * Math.cos(x * 5 + t * 1.8 + layer);
        function line(v: number) {
          c.beginPath();
          for (let i = 0; i <= 80; i++) {
            let x = i / 40 - 1;
            c.lineTo(x, wave(x, v));
          }
        }
        line(0);
        c.lineTo(1, 1);
        c.lineTo(-1, 1);
        c.closePath();
        const g = c.createLinearGradient(-0.84, -0.8, 0.6, 0.94);
        const colors = [
          ["#ffffffd9", "#daefffe0", "#5995ff88"],
          ["#b5f3ffcc", "#5485ffc9", "#073aeca6"],
          ["#5991ffbb", "#0030dcfa", "#46affeaa"],
          ["#00a2ffaf", "#184effaa", "#e0ffffba"],
        ][layer];
        colors.forEach((s, i) => g.addColorStop(i / 2, s));
        c.fillStyle = g;
        c.fill();
        c.lineWidth = 0.002;
        for (let k = 0; k < 72; k++) {
          line(k / 72);
          c.strokeStyle =
            "rgba(255,255,255," + (0.5 * Math.pow(1 - k / 72, 2) + 0.022) + ")";
          c.stroke();
        }
      }
      light(-0.64, 0.38, 0.58, "#42c6ff9c");
      light(0.6, 0.18, 0.56, "#1232dd88");
      light(0.1, -0.77, 0.6, "#ffffffce");
      light(0.44, 0.85, 0.45, "#ace6ffbd");
      const edge = c.createRadialGradient(0, 0, 0.78, 0, 0, 1);
      edge.addColorStop(0, "#ffffff00");
      edge.addColorStop(0.83, "#d6edff42");
      edge.addColorStop(1, "#ffffffcc");
      c.fillStyle = edge;
      c.fillRect(-1, -1, 2, 2);
      c.restore();
    }
    const reset = () => {
      cancelAnimationFrame(id);
      last = -Infinity;
      paint(performance.now());
    };
    reset();
    reduce.addEventListener("change", reset);
    document.addEventListener("visibilitychange", reset);
    return () => {
      cancelAnimationFrame(id);
      reduce.removeEventListener("change", reset);
      document.removeEventListener("visibilitychange", reset);
    };
  }, [level, state]);
  return (
    <canvas
      aria-hidden="true"
      className={"orb " + (state === "Muted" ? "muted" : "")}
      ref={ref}
      width="660"
      height="660"
    />
  );
}

import { useEffect } from "react";
import { ArrowRight } from "lucide-react";
import { GlassIconReveal } from "@/components/ui/liquid-glass-logo-reveal";

interface SplashScreenProps {
  dark: boolean;
  onComplete: () => void;
}

export function SplashScreen({ dark, onComplete }: SplashScreenProps) {
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    let timer = window.setTimeout(onComplete, media.matches ? 500 : 5200);
    const onMotionChange = () => {
      if (!media.matches) return;
      window.clearTimeout(timer);
      timer = window.setTimeout(onComplete, 0);
    };
    media.addEventListener("change", onMotionChange);
    return () => {
      window.clearTimeout(timer);
      media.removeEventListener("change", onMotionChange);
    };
  }, [onComplete]);

  return (
    <section className="splash-screen" aria-label="Context Engine introduction">
      <GlassIconReveal
        className="splash-reveal"
        logo="/logo.png"
        label="Context Engine"
        logoScale={0.62}
        finalScale={0.78}
        tuning={{ startZoom: 1.25, glide: 1.6 }}
        look={dark ? "dark" : "light"}
        background={dark ? "#041B4A" : "#F8F0E1"}
        logoColor={dark ? "#F8F0E1" : "#041B4A"}
        plateColor={dark ? "#092453" : "#fffaf0"}
        tileSize={256}
        loop={false}
      />
      <div className="splash-caption">
        <p className="splash-title">Context Engine</p>
        <p className="splash-subtitle">The right context. Clearer answers.</p>
      </div>
      <button className="splash-skip" onClick={onComplete} aria-label="Skip introduction">
        Skip <ArrowRight size={16} aria-hidden="true" />
      </button>
    </section>
  );
}

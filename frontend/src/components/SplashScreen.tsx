import { useEffect } from "react";
import { ParticleLogoReveal } from "@/components/ui/ParticleLogoReveal";

interface SplashScreenProps {
  dark: boolean;
  onComplete: () => void;
}

export function SplashScreen({ dark, onComplete }: SplashScreenProps) {
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    let timer = window.setTimeout(onComplete, media.matches ? 500 : 4200);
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
    <section className="splash-screen" aria-label="CopyThat introduction" onClick={onComplete}>
      <ParticleLogoReveal dark={dark} onComplete={onComplete} />
      <div className="splash-caption">
        <p className="splash-title">CopyThat</p>
        <p className="splash-subtitle">The right context. Clearer answers.</p>
      </div>
    </section>
  );
}

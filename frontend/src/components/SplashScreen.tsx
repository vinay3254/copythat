import { useEffect } from "react";
import { ArrowRight } from "lucide-react";
import { CopyThatLogo } from "@/components/CopyThatLogo";

interface SplashScreenProps {
  dark: boolean;
  onComplete: () => void;
}

const WORD = "CopyThat".split("");

export function SplashScreen({ onComplete }: SplashScreenProps) {
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    let timer = window.setTimeout(onComplete, media.matches ? 500 : 3600);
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
      <div className="splash-stage">
        <div className="splash-reveal" role="img" aria-label="CopyThat">
          <CopyThatLogo className="splash-logo" role="presentation" aria-hidden="true" />
          <span aria-hidden="true">
            {WORD.map((letter, i) => (
              <span key={i} className="splash-letter" style={{ animationDelay: `${1.15 + i * 0.06}s` }}>
                {letter}
              </span>
            ))}
          </span>
        </div>
        <p className="splash-subtitle">The right context. Clearer answers.</p>
      </div>
      <button className="splash-skip" onClick={onComplete} aria-label="Skip introduction">
        Skip <ArrowRight size={16} aria-hidden="true" />
      </button>
    </section>
  );
}

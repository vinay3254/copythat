import { cn } from "@/lib/utils";

export function AssistantOrb({ small = false }: { small?: boolean }) {
  return (
    <div className={cn("orb-scene", small && "orb-small")} aria-hidden="true">
      <div className="orb-halo" />
      <div className="orb-core">
        <div className="orb-cloud" />
        <div className="orb-ribbon" />
        <div className="orb-shine" />
      </div>
      <div className="orb-orbit" />
      <div className="orb-spark" />
    </div>
  );
}

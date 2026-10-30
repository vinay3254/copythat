import { useEffect, useState } from "react";
import { Check, Copy, ExternalLink, Globe, QrCode, Smartphone, Wifi, X } from "lucide-react";
import { api, type NetworkInfo } from "@/lib/api";

interface Props {
  isOpen: boolean;
  onClose: () => void;
}

export function PhoneConnectModal({ isOpen, onClose }: Props) {
  const [network, setNetwork] = useState<NetworkInfo | null>(null);
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    setLoading(true);
    api.network()
      .then((data) => setNetwork(data))
      .catch((err) => console.error("Failed to fetch network info:", err))
      .finally(() => setLoading(false));
  }, [isOpen]);

  if (!isOpen) return null;

  const activeUrl = network?.active_url || window.location.origin;
  const isTunnel = Boolean(network?.tunnel_url);

  const handleCopy = () => {
    navigator.clipboard.writeText(activeUrl);
    setCopied(true);
    if (typeof navigator.vibrate === "function") {
      navigator.vibrate([15]);
    }
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-md animate-in fade-in duration-200">
      <div
        className="relative w-full max-w-md rounded-2xl border border-border p-6 shadow-2xl overflow-hidden"
        style={{ backgroundColor: "var(--background)", color: "var(--foreground)", opacity: 1 }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between pb-4 border-b border-border">
          <div className="flex items-center gap-2.5">
            <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-primary/10 text-primary">
              <Smartphone className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-foreground">Connect Phone</h3>
              <p className="text-xs text-muted-foreground">Scan, compare the code, approve on this laptop</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-md text-muted-foreground hover:text-foreground hover:bg-muted/50 transition-colors"
            aria-label="Close"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="py-4 space-y-4">
          <div
            className="flex items-center gap-2 px-3 py-2.5 rounded-lg border text-xs"
            style={{ backgroundColor: "var(--card)", borderColor: "var(--border)" }}
          >
            {isTunnel ? (
              <>
                <Globe className="w-4 h-4 text-primary shrink-0" />
                <span className="text-muted-foreground">
                  <strong className="text-foreground">Away-From-Home Tunnel Active:</strong> Accessible anywhere over cellular or Wi-Fi.
                </span>
              </>
            ) : (
              <>
                <Wifi className="w-4 h-4 text-primary shrink-0" />
                <span className="text-muted-foreground">
                  <strong className="text-foreground">Local Wi-Fi Mode:</strong> Connect phone to the same local network.
                </span>
              </>
            )}
          </div>

          <div className="flex justify-center p-4 rounded-xl bg-white border border-border shadow-md">
            {loading ? (
              <div className="w-48 h-48 flex items-center justify-center text-xs text-neutral-500">
                Generating QR code...
              </div>
            ) : network?.qr_svg ? (
              <div
                className="w-48 h-48 [&_svg]:w-full [&_svg]:h-full"
                dangerouslySetInnerHTML={{ __html: network.qr_svg }}
              />
            ) : (
              <div className="w-48 h-48 flex flex-col items-center justify-center text-xs text-neutral-500 gap-2">
                <QrCode className="w-8 h-8 text-neutral-400" />
                <span>Scan URL: {activeUrl}</span>
              </div>
            )}
          </div>

          <div className="space-y-1.5">
            <label className="text-[11px] font-semibold text-foreground uppercase tracking-wider">
              Pairing link · expires in 10 minutes
            </label>
            <div
              className="flex items-center gap-2 p-2 rounded-lg border"
              style={{ backgroundColor: "var(--card)", borderColor: "var(--border)" }}
            >
              <input
                type="text"
                readOnly
                value={activeUrl}
                className="w-full bg-transparent text-xs text-foreground font-mono truncate focus:outline-none select-all"
              />
              <button
                onClick={handleCopy}
                className="shrink-0 flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-primary text-primary-foreground text-xs font-medium hover:opacity-90 active:scale-95 transition-all shadow-sm"
              >
                {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                <span>{copied ? "Copied" : "Copy"}</span>
              </button>
            </div>
          </div>

          <div
            className="rounded-lg p-3.5 space-y-2 text-xs border"
            style={{ backgroundColor: "var(--card)", borderColor: "var(--border)" }}
          >
            <p className="font-semibold text-foreground">Tips for Mobile:</p>
            <ul className="list-disc list-inside space-y-1 text-[11.5px] text-muted-foreground">
              <li>Scan QR with iOS Camera or Android QR scanner. Compare the code with this laptop and approve in Devices & approvals.</li>
              <li>In Safari, tap Share and select <span className="text-foreground font-medium">Add to Home Screen</span> for full PWA app.</li>
              <li>Tap the microphone icon to dictate questions with your voice.</li>
            </ul>
          </div>
        </div>

        <div className="pt-2 flex justify-end">
          <button
            onClick={onClose}
            className="px-5 py-2 rounded-lg bg-primary text-primary-foreground text-xs font-medium hover:opacity-90 active:scale-95 transition-all shadow-sm"
          >
            Done
          </button>
        </div>
      </div>
    </div>
  );
}

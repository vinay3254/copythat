import { useEffect, useRef } from 'react';
import { X } from 'lucide-react';
import type { ActivityStep, AskResponse } from '@/lib/api';
import diagram from '@/assets/pipeline.html?raw';

const THEME_TOKENS: Record<string, string> = {
  '--chrome': '--background', '--side': '--card', '--side-line': '--border',
  '--side-text': '--foreground', '--canvas': '--background', '--card': '--card',
  '--ink': '--foreground', '--muted': '--muted-foreground', '--line': '--border',
  '--wire': '--muted-foreground', '--blue': '--primary', '--on-primary': '--primary-foreground',
  '--head-grey': '--muted', '--head-blue': '--accent', '--head-pink': '--brand-tint',
  '--head-teal': '--muted', '--teal': '--ok', '--pink-ink': '--foreground',
  '--ok': '--ok', '--info': '--info', '--warn': '--warn', '--bad': '--bad',
  '--font-body': '--font-sans', '--font-display': '--font-sans', '--font-mono': '--font-mono',
};

export function PipelineVisualizer({ data, live, onClose }: {
  data: AskResponse | null;
  live?: { steps: ActivityStep[]; question: string; mode: string };
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const frame = useRef<HTMLIFrameElement>(null);
  const sendTheme = () => {
    const styles = getComputedStyle(document.documentElement);
    frame.current?.contentWindow?.postMessage({
      type: 'copythat:theme', dark: document.documentElement.classList.contains('dark'),
      tokens: Object.fromEntries(Object.entries(THEME_TOKENS).map(([target, source]) => [target, styles.getPropertyValue(source).trim()])),
    }, '*');
  };
  const send = () => {
    // Sandboxed srcdoc has an opaque origin, so postMessage requires '*'.
    // This targets only our own frame and sends no credentials.
    sendTheme();
    if (live) frame.current?.contentWindow?.postMessage({ type: 'copythat:live-pipeline', live }, '*');
    else if (data) frame.current?.contentWindow?.postMessage({ type: 'copythat:pipeline', response: data }, '*');
  };
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const modal = dialog.current;
    modal?.showModal();
    return () => { modal?.close(); previous?.focus(); };
  }, []);
  useEffect(send, [data?.result.trace_id, live]);
  useEffect(() => {
    const observer = new MutationObserver(sendTheme);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
    return () => observer.disconnect();
  }, []);
  return (
    <dialog ref={dialog} className="pipeline-dialog" aria-labelledby="pipeline-title"
      onCancel={onClose}>
      <header className="pipeline-toolbar">
        <div><strong id="pipeline-title">Pipeline visualizer</strong>
          <span>{live ? 'Live execution · stages update as operations run' : data ? 'Selected answer · click stages to inspect' : 'No answer selected · ask a question to inspect actual execution'}</span>
        </div>
        <button className="icon-button" aria-label="Close pipeline visualizer" onClick={onClose} autoFocus><X size={20} /></button>
      </header>
      <iframe ref={frame} title="CopyThat pipeline" srcDoc={diagram} sandbox="allow-scripts" onLoad={send} />
    </dialog>
  );
}

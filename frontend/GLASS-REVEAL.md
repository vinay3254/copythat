# Glass reveal integration

React, TypeScript, Tailwind CSS 4, and shadcn configuration already exist. No CLI setup or dependency installation is needed.

- UI components: `src/components/ui/`.
- Shared styles and Tailwind entry: `src/index.css`.
- Class helper: `src/lib/utils.ts` (`clsx` and `tailwind-merge`).
- `@/components/ui` resolves to `src/components/ui`, as configured in `components.json`, `tsconfig.json`, and `vite.config.ts`. Keep reusable shadcn-compatible components here so generated components and imports resolve consistently. A second root-level `components/ui` folder is unnecessary.

`src/components/ui/liquid-glass-logo-reveal.tsx` contains the supplied WebGL2 shader, spring timeline, cached logo texture, and `GlassReveal21st` export. `src/components/ui/demo.tsx` contains the standalone full-screen demo.

`src/components/SplashScreen.tsx` displays the reveal at startup. `App.tsx` owns local splash visibility and fetches metadata while the splash runs. No context provider or external state store is required. It plays once per page load, exits after 4.3 seconds, and provides a keyboard-accessible Skip button. Reduced motion uses a still frame and exits after 500 ms. Missing WebGL2 uses a static masked logo. Timers, observers, animation frames, and the WebGL context are cleaned up on unmount.

The splash passes `loop={false}`, the saved light/dark theme, matching background and logo colors, and a maximum tile size of 256 pixels. The canvas fills the viewport and the tile shrinks for narrow screens. The original embedded 21st.dev SVG needs no downloaded assets; the Skip arrow uses the existing `lucide-react` dependency.

Reusable props include `look`, `background`, `logoColor`, `plateColor`, `iconPlate`, `keepPlate`, `originalColors`, `tileSize`, `logoScale`, `finalScale`, `logoOffset`, `loop`, `hold`, `speed`, `time`, `tuning`, and accessible `label`. Use `time` for a frozen frame; give the component an explicit height.

```tsx
import { GlassReveal21st } from "@/components/ui/liquid-glass-logo-reveal";

<GlassReveal21st className="h-svh min-h-[420px] w-full" loop={false} />
```

Build with `npm run build`. Run browser checks with `npm run test:e2e`; use `CSE_BROWSER_URL` for an existing app server and `CSE_CHROMIUM_PATH` for a system Chromium binary.

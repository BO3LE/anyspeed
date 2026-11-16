# AnySpeed — web app

The public website for AnySpeed: song recognition that still works when the song
is sped up or slowed down (0.5×–2×). Next.js (App Router, TypeScript) + Tailwind CSS.

It talks to the recognition API described in [`docs/API_CONTRACT.md`](../../docs/API_CONTRACT.md).
The browser only ever calls its own origin at `/engine/*`; `next.config.ts` rewrites
that to `API_URL`.

## Run it

```bash
npm install

# against the real API (services/api running on :8000)
npm run dev                       # http://localhost:3000

# without an API: every call answered by the in-browser mock
NEXT_PUBLIC_API_MOCK=1 npm run dev
```

| variable | default | meaning |
|---|---|---|
| `API_URL` | `http://localhost:8000` | where `/engine/*` is forwarded (read at build time) |
| `NEXT_PUBLIC_API_MOCK` | off | `1` = mock mode (see below) |
| `NEXT_PUBLIC_LOGS_URL` | unset | footer link to the AI build-log site; hidden when unset |
| `NEXT_PUBLIC_SITE_URL` | Vercel URL / localhost | canonical URL for Open Graph tags |

```bash
npm run lint        # eslint
npm run typecheck   # tsc --noEmit
npm test            # vitest: WAV encoder, resampler fallback, WSOLA, speed helpers
npm run build       # production build
```

## Mock mode

`NEXT_PUBLIC_API_MOCK=1` swaps the API client for `src/lib/api/mock/`, an in-browser
implementation of every endpoint in the contract (including debug peaks/matches that
change with speed, and synthesised preview audio served by `/mock-audio/[id]`).

- Off by default. The flag is the only way in: when the real API is unreachable the
  UI shows an error with a retry button, never mock data.
- When on, a striped banner and a fixed **MOCK DATA** badge are on every page.
- When off, the mock is not in the client bundle at all (the flag is a build-time constant).
- For tests and screenshots, `?mock_scenario=` on any page forces a state:
  `both`, `peaknet_only`, `classic_only`, `disagree`, `none` (identify outcome),
  `offline`, `error` (every call fails), `no_eval`, `no_audio`.

## Where things are

| path | what |
|---|---|
| `src/app/` | routes: `/`, `/identify`, `/speed-lab`, `/evaluation`, `/library`, `/history`, `/about` |
| `src/lib/api/` | contract types, the client, SWR hooks, the mock |
| `src/lib/audio/` | mic capture, decoding, 8 kHz resampling, WAV encoding, time-stretching |
| `src/components/charts/`, `src/components/eval/` | SVG charts (d3-scale / d3-shape for the maths) |
| `src/components/result/` | the ● vs ▲ scoreboard and the "how each engine saw it" panels |
| `src/components/speed/` | speed dial, Speed Lab, speed sweep |
| `public/worklets/pcm-capture.js` | AudioWorklet that forwards raw microphone PCM |

## Audio pipeline

- **Microphone** — `getUserMedia` with echo cancellation, noise suppression and auto
  gain off; raw PCM through an AudioWorklet (ScriptProcessor fallback), no MediaRecorder.
- **Upload format** — mono, 16-bit PCM WAV at 8000 Hz. Resampling uses an 8 kHz
  `OfflineAudioContext`; browsers that refuse that rate fall back to the windowed-sinc
  resampler in `src/lib/audio/resample.ts`.
- **Time-stretching (Speed Lab)** — rendered offline into a buffer that is used for
  both playback and upload. Primary: Signalsmith Stretch (WASM AudioWorklet in an
  `OfflineAudioContext`). Fallback: WSOLA in a Web Worker (`src/lib/audio/wsola.ts`).
  Add `?stretcher=wsola` to the Speed Lab URL to force the fallback.

## Third-party software

Next.js, React (MIT) · Tailwind CSS (MIT) · SWR (MIT) · d3-scale, d3-shape (ISC) ·
Signalsmith Stretch (MIT) · Space Grotesk and JetBrains Mono via Fontsource (SIL OFL 1.1) ·
dev: Vitest (MIT), ESLint, TypeScript.

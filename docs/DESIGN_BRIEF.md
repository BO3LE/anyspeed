# AnySpeed — design brief (both websites)

## Reference
The team's inspiration is the **Positivus** landing page (Figma community):
a playful neo-brutalist look — white page, near-black ink, one loud lime accent,
big rounded cards with a thin dark outline and a hard offset shadow, headings
sitting on highlighter-style colour blocks, Space Grotesk type, chunky pill
buttons, simple geometric illustrations. Use it as a **style reference, not a
template**: same energy, our own layout, copy, illustrations and components.
Do not reproduce Positivus's sections, logo, illustrations or text.

## Tokens
| token | value | use |
|---|---|---|
| ink | `#191A23` | text, outlines, dark cards |
| paper | `#FFFFFF` | page |
| mist | `#F3F3F3` | quiet cards |
| lime | `#B9FF66` | primary accent, highlights, primary buttons |
| classic (●) | `#F0418C` | everything about the Classic / Shazam-2006 engine |
| peaknet (▲) | `#2FA8C4` (tint `#6EC6D9`) | everything about the PeakNetFP engine |
| ok / fail | `#16A34A` / `#EF4444` | found / not found |

- The two engine colours and glyphs (● Classic, ▲ PeakNetFP) come from the
  team's slide deck — keep them consistent everywhere (cards, charts, legends).
- Font: **Space Grotesk** (headings + body), **JetBrains Mono** or similar for
  numbers, code and log text.
- Card: `border: 1px solid ink; border-radius: 28–45px; box-shadow: 0 5px 0 ink`.
  Hover: lift 2px. Buttons: pill or 14px radius, same hard shadow.
- Section heading: text on a lime (or ink) block with 6–8px radius.

## Playful / interactive, with purpose
Motion should explain the idea, not decorate:
- A **constellation** (spectrogram peaks as stars) is the visual motif — the
  thing both papers share.
- **Speed** is the hero interaction: a big dial/slider from 0.5× to 2×. As it
  moves, the Classic engine's match line visibly falls apart while PeakNetFP's
  line just tilts.
- Listening state: live waveform/level ring while recording.
- Results arrive like a scoreboard: two cards side by side, ● vs ▲.
- Respect `prefers-reduced-motion`. Keyboard accessible. Works on a phone
  (the mic flow is used on phones) and on a laptop.

## Tone of copy
Plain, short, confident. No lorem ipsum, no marketing filler, no fake
testimonials or invented statistics. Every number on screen must come from the
API or from the papers (cite which).

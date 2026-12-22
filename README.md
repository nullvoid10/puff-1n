# PUFF-1N: Skyloop Bay

A high-speed 3D platform racer that runs in the browser. You play PUFF-1N, a small maintenance robot puffin on tank treads, on one sunny track through an abandoned seaside rocket base.

Built with Three.js r188 (WebGPU and TSL, with a WebGL2 fallback), Vite, and models generated and baked in Blender.

![PUFF-1N boosting through a checkpoint](docs/img/spiral.webp)

## Run it

You need [Node.js](https://nodejs.org) 20.19+ or 22.12+, and a recent browser. Chrome or Edge with WebGPU is recommended.

```bash
git clone https://github.com/nullvoid10/puff-1n.git
cd puff-1n
npm install
npm run dev
```

Open http://localhost:5190 and press **Run**. No API keys or accounts are needed.

For a production build:

```bash
npm run build      # static site in dist/
npm run preview    # serves dist/ and prints the address
```

`dist/` can go on any static host. Opening `dist/index.html` straight from disk won't work; it has to be served.

### If something goes wrong

- **Port 5190 is in use:** `npm run dev -- --port 5200`
- **Black screen or WebGPU error:** add `?webgl` to the address to force WebGL2.
- **Low frame rate:** resolution already adapts on its own; `?mp=2` caps it at 2 megapixels.

## Controls

| Key | Action |
|---|---|
| W / Up | accelerate |
| A D / Left Right | steer, hop between rails |
| Space | jump; in the air: homing dash at a locked target, otherwise a trick jump |
| Shift | boost (burns the cyan bar; nuts, tricks, drifts and hits refill it) |
| S + steer | drift, release for a burst |
| S in the air | stomp |
| Shift just before Go | rocket start |
| R / Esc / M | restart / pause / mute |

Gamepad: stick, A jump, X or RB boost, B or LT drift/stomp/brake, Start pause, Back restart. Your best run is replayed as a cyan ghost, with split times at checkpoints.

## URL switches

| Switch | Effect |
|---|---|
| `?webgl` | force WebGL2 |
| `?mp=2` | cap the resolution in megapixels |
| `?nodyn` | turn off dynamic resolution |
| `?auto` | let the bot play |

![The goal](docs/img/goal.webp)

## How it was made

Built by Claude Opus 5.6 at **medium** effort in Claude Code, from one written brief and a style reference image. A main agent wrote the game. Six helper agents made the hero, world, foliage and audio, and reviewed the visuals and gameplay.

| | |
|---|---|
| Model | Claude Opus 5.6 (`claude-opus-5-6`), medium effort, all agents |
| Time | 1 h 14 min, from the brief to the finished build |
| API requests | 202 |
| API cost | **$37.20** at list prices |

### API usage

| Token type | Tokens | Price per million | Cost |
|---|---:|---:|---:|
| Fresh input | 462 | $4.00 | $0.002 |
| Output | 664,918 | $20.00 | $13.30 |
| Cache write (1 hour) | 1,935,617 | $8.00 | $15.48 |
| Cache read | 42,071,652 | $0.20 | $8.41 |
| **Total** | **44,672,649** | | **$37.20** |

| Agent | Requests | Cost |
|---|---:|---:|
| Main (game code, integration, testing) | 66 | $12.30 |
| World artist | 35 | $6.24 |
| Hero artist | 23 | $4.54 |
| Foliage artist | 23 | $4.19 |
| Audio designer | 25 | $3.91 |
| Visual critic | 16 | $3.60 |
| Gameplay critic | 14 | $2.43 |

Token counts come from the session logs and cover the build only, not later chat. The cost is what those tokens would cost on the API at December 2026 prices; the work itself ran on a Claude subscription.

## Project layout

- `src/`: the game. `track.js` course math, `player.js` physics (tuning table `TUNE`), `layout.js` level design, `env.js` sky, clouds and light, `water.js`, `materials.js`, `shadows.js`, `post.js`, `plants.js`, `hero.js`.
- `public/`: models, textures and audio, ready to use.
- `tools/`: asset generation and tests. `node tools/sim.mjs` runs the physics test. `regress.mjs`, `perf.mjs` and `cap.mjs` drive an installed Chrome with macOS graphics flags.
- `docs/ARCHITECTURE.md`: design notes and conventions.

The raw source assets (1.3 GB) are not in this repo, so most of the asset scripts won't run without downloading those files first. The game doesn't need them.

## Credits

Third-party textures and sounds are CC0, and the font is Exo 2 (SIL Open Font License). Full list in [CREDITS.md](CREDITS.md).

# PUFF-1N — Skyloop Bay. Architecture and contracts

High-speed 3D Sonic-style runner. Hero: PUFF-1N ("Puffin"), a cute, badass round maintenance robot-puffin on tank treads.
World: overgrown, abandoned seaside rocket base on a turquoise bay. One weather: bright sun, low-ish warm backlight, big cumulus.

## Stack
three r188 WebGPURenderer + TSL (WebGL2 fallback), Vite, Blender 5.3 CLI (`/Applications/Blender.app/Contents/MacOS/Blender --background --python file.py`) for offline authoring and Cycles baking.
Hard rules: no photo/picture backdrops. Real CC0 PBR textures. All audio CC0/royalty free. Everything credited in `CREDITS.md`.

## Conventions
- Metres, Y up in glTF, models face +Z in glTF (= -Y in Blender with the default Y-up export).
- Track deck is 14 m wide. Hero is ~2.2 m tall (excluding antenna). Speeds 45 m/s cruise, 80+ m/s boost.
- Player state is curvilinear on the track frame: s (along), x (lateral), h (height along local up).
- GLB: no cameras, lights or Draco. Transforms applied. Node names are the API. Origin of each asset at (0,0,0).
- World-kit materials are replaced at runtime by material NAME with TSL materials; UVs are box-projected in METRES (1 uv unit = 1 m) so tiling textures work. Vertex colour attribute `Color` (glTF COLOR_0, linear): R = baked ambient occlusion (1 = open), G/B per-asset masks.

## Budget (1080p, 60 fps target on Apple M5, floor 30 fps)
Visible triangles <= 3 M incl. shadows; draw calls <= 350; GPU textures <= 600 MB; total download <= 90 MB.
Hero <= 60 k tris. Each cliff <= 22 k tris. Launch complex <= 160 k in total. Foliage pieces are instanced thousands of times: keep tiny (see brief).

## Light (match it in preview renders)
Sun: direction to sun azimuth ahead-right, elevation ~32 deg, warm (1.0, 0.90, 0.74), strong. Sky fill: blue. AgX/ACES look, saturated.

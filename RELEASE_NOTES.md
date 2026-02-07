# Umbo Gumbo Track Scribe 0.7.1 — 2026-02-01

## Highlights
- **Tempo automation stack**: New backend `tempo` endpoints plus a refreshed Session view add auto-compute, offset nudges, and visual tempo-lane previews so you can line up MVSEP stems to DAW conductor tracks faster.
- **Export pipeline polish**: Convert Panel now keeps track of active tempo maps, SD3 routing, and MVSEP/DrumSep job states in a single store, reducing the number of manual refreshes needed between uploads.
- **Stability fixes**: Backend requirements pin `scipy==1.13.1`, resolving the arm64 wheel regression that previously broke PyInstaller builds.
- **Branding pass**: Final "Umbo Gumbo Track Scribe" badge with the washed piano-roll insert is now the source for icon exports (`branding/track-scribe-icon.svg`).
- **Packaging**: Fresh Electron DMG (`electron/dist-app/Umbo Gumbo Track Scribe-0.7.1-arm64.dmg`) bundles the rebuilt backend binary and latest renderer.

## Detailed Changes
1. **Backend / Tempo Engine**
   - Added `/tempo/analyze`, `/tempo/apply`, and related helpers for translating conductor-track MIDI into usable grids for DrumSep alignment.
   - Updated `requirements.txt` to include SciPy 1.13.1 (compatible wheels for macOS arm64) and locked existing DSP dependencies to versions confirmed to bundle via PyInstaller.
   - Refreshed `build_backend.sh` output; PyInstaller artifact copied automatically during Electron packaging.

2. **Frontend / Electron**
   - `SessionPage`, `ConvertPanel`, and `store.tsx` now coordinate MVSEP runs, DrumSep conversions, and tempo-map previews with optimistic UI updates.
   - Copy-to-renderer script now moves the new frontend bundle before each `npm run build`, ensuring the DMG always includes the latest UI.
   - Electron build continues to target macOS DMG; notarization remains opt-in. Default icon warning persists until `branding/TrackScribe.icns` is wired into `electron/package.json`'s `mac.icon` field.

3. **Branding**
   - `branding/track-scribe-icon.svg` redesigned with the orbiting "C" motif, softened piano roll insert, and outlined typography for legibility against dark backgrounds.
   - Palette shift from teal accents to light maroon to match the in-app tempo module.

## Known Follow-Ups
- Wire the exported `.icns` into Electron Builder to eliminate the default-icon warning and ship the new artwork.
- Optional: enable macOS notarization once Apple credentials are finalized.

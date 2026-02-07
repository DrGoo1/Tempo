# Umbo Gumbo Track Scribe (MVSEP + DrumSep + SD3 + HH CC4)

Mac-first Electron + React UI with a local FastAPI backend that:
- Imports a DAW tempo-map MIDI (conductor track exports)
- Uploads stereo mix to MVSEP (Ensemble algorithm)
- Auto-runs DrumSep on the extracted drums stem
- Downloads stems to local cache
- Converts DrumSep component stems -> SD3-default MIDI (with hi-hat CC4 continuous)
- Exports MIDI aligned to the provided tempo map

## Requirements
- macOS (Apple Silicon or Intel)
- Python 3.10+ recommended
- Node 18+ recommended
- An MVSEP API token

## Save the MVSEP API token once

Use the helper script to write your token into a local `.env` (gitignored) so the backend can read it automatically:

```bash
cd umbo-gumbo-track-scribe
python scripts/set_mvsep_token.py
```

Paste the token when prompted; rerun the script anytime you need to update it.

The Electron app now auto-loads that token (and fetches MVSEP algorithms) on launch, so you only need to paste it once.

Run backend
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
./run.sh
```


Backend listens on http://127.0.0.1:5757

Run frontend (dev)
```bash
cd frontend
npm install
npm run dev
```

Run Electron (dev)

In a second terminal:

```bash
cd electron
npm install
npm run dev
```

## Build standalone macOS app

1. **Freeze the backend (PyInstaller)**

	```bash
	cd backend
	./build_backend.sh
	```

	This produces `backend/dist/trackscribe-backend/` containing the self-contained FastAPI binary.

2. **Build the frontend bundle**

	```bash
	cd frontend
	npm install
	npm run build
	```

3. **Package Electron** (copies the frontend bundle, bundles the backend binary, and creates a notarizable `.app`/DMG)

	```bash
	cd electron
	npm install
	npm run build
	```

	Output lands in `electron/dist-app/`. Codesigning/notarization can be configured via `electron/build` settings when you’re ready to distribute.

### Notarizing + Installing

1. Export the icon set, then copy `branding/TrackScribe.icns` into the build (already referenced in `electron/package.json`).
2. **Credential options (pick one):**
	- **App-specific password (recommended):**
		1. Generate an app-specific password at [appleid.apple.com](https://appleid.apple.com).
		2. Run `./scripts/store_notarytool_profile.sh TrackScribeProfile you@example.com TEAMID1234` (replace email/team). The script securely prompts you to paste the password and stores the profile in Keychain.
		3. Export `APPLE_NOTARYTOOL_PROFILE=TrackScribeProfile` in any shell before building (or add it to your shell rc file).
	- **API key fallback:** keep following the steps in `scripts/notarytool.env.example` + `scripts/export_notarytool_env.sh` if you’d rather use an App Store Connect API key.
3. Run `npm run build` inside `electron/`. Electron Builder signs the app bundle and then `scripts/notarize.js` shells out to `xcrun notarytool submit ... --wait`, so notarization finishes before the DMG is produced.
4. Install the notarized `.app` into `/Applications`:

	```bash
	rm -rf /Applications/Umbo\ Gumbo\ Track\ Scribe.app
	ditto electron/dist-app/mac-arm64/Umbo\ Gumbo\ Track\ Scribe.app /Applications/Umbo\ Gumbo\ Track\ Scribe.app
	```

When notarization succeeds, the DMG inside `electron/dist-app/` is ready for distribution without Gatekeeper warnings. See `docs/COMMERCIALIZATION.md` for the full selling/distribution checklist.

## Branding / Icon

- The primary icon artwork lives at `branding/track-scribe-icon.svg`. It uses the UI palette (`#05070f` background, `#7b46ff` / `#2ee59d` accents) with a stylized moon/orbit motif around a tempo dial.
- Export a macOS icon set by converting the SVG into PNG sizes and then building an `.icns`:

	```bash
	brew install librsvg   # provides rsvg-convert for SVG -> PNG
	rsvg-convert -w 1024 -h 1024 branding/track-scribe-icon.svg -o branding/icon_1024.png
	mkdir -p branding/TrackScribe.iconset
	for size in 16 32 64 128 256 512; do \
	  rsvg-convert -w $size -h $size branding/track-scribe-icon.svg -o branding/TrackScribe.iconset/icon_${size}x${size}.png; \
	  rsvg-convert -w $((size*2)) -h $((size*2)) branding/track-scribe-icon.svg -o branding/TrackScribe.iconset/icon_${size}x${size}@2x.png; \
	done
	iconutil -c icns branding/TrackScribe.iconset -o branding/TrackScribe.icns
	```

- Point Electron Builder to the `.icns` by adding `"icon": "branding/TrackScribe.icns"` under the `mac` block in `electron/package.json` (and export a `.ico` via ImageMagick/Librsvg for Windows if needed).
```

## MVSEP defaults

Multistem: Ensemble (prefers id=30 if present; otherwise name-match)

Auto-run DrumSep on drums stem: ON

DrumSep quality presets:

- Fast -> add_opt1=0
- Balanced -> add_opt1=3
- Best (default) -> add_opt1=7
- Max -> add_opt1=5

DrumSep preprocess add_opt2:

- auto: 1 when feeding a drums stem ("use as is")

## Notes

Drum articulation quality in this repo uses a baseline onset/energy detector + rule-based HH CC4 scaffolding.

Hooks exist to replace detection/classification with DrumTracKAI models without changing orchestration/export.

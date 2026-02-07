# Commercialization Checklist

## 1. Apple Developer Program
- Enroll an organization or individual account with Apple Developer Program (D-U-N-S verification required for companies).
- Ensure the legal entity name matches the `com.musicpower.umbogumbotrackscribe` bundle ID owner.

## 2. Signing Identities & Certificates
- Create a "Developer ID Application" certificate in App Store Connect → Certificates, IDs & Profiles.
- Import the `.p12` into the build machine keychain and label it (e.g., `Umbo Gumbo Distribution`).
- Set `CSC_NAME="Umbo Gumbo Distribution"` or `CSC_LINK`/`CSC_KEY_PASSWORD` when running `npm run build` so electron-builder picks the correct certificate.
- Keep the private key secure; revoke/rotate if compromised.

## 3. Notarytool Credentials
- **Preferred (App-specific password + Keychain profile):**
   1. Create an app-specific password at [appleid.apple.com](https://appleid.apple.com).
   2. Run `./scripts/store_notarytool_profile.sh TrackScribeProfile you@example.com TEAMID1234` and paste the password when prompted.
   3. Export `APPLE_NOTARYTOOL_PROFILE=TrackScribeProfile` (shell rc file or before `npm run build`).
- **Alternate (App Store Connect API key):**
   1. Generate an API key and store `AuthKey_<KEYID>.p8` at `secrets/apple/AuthKey_TrackScribe.p8` (gitignored).
   2. `cp scripts/notarytool.env.example scripts/.notarytool.env`
   3. Edit the `.env` with your key ID, issuer, and absolute path; run `source scripts/export_notarytool_env.sh` before builds so the vars are exported.

## 4. Build, Staple, Verify
1. `cd backend && ./build_backend.sh`
2. `cd frontend && npm run build`
3. `cd electron && npm install && npm run build`
4. Staple the ticket to the `.app` and `.dmg`:
   ```bash
   xcrun stapler staple "dist-app/mac-arm64/Umbo Gumbo Track Scribe.app"
   xcrun stapler staple "dist-app/Umbo Gumbo Track Scribe-0.7.1-arm64.dmg"
   ```
5. Gatekeeper check before shipment:
   ```bash
   spctl --assess --type exec "dist-app/mac-arm64/Umbo Gumbo Track Scribe.app"
   ```

## 5. Distribution Channels
- **Direct sales (Gumroad/FastSpring/Paddle):** wrap the DMG in your store workflow, provide license keys via your backend if desired, and send users instructions to drag the app into `/Applications`.
- **Auto-updates:** wire Sparkle or a custom update server; host notarized DMGs plus an appcast feed.
- **Analytics/Crash Reporting:** integrate Sentry or similar via Electron main process (ensure privacy disclosures).
- **Pricing assets:** prepare screenshots, icon exports, demo videos, and EULA; link them from your storefront.

## 6. Compliance & Support
- MVSEP API use requires the end user to provide their own token; document this clearly in marketing material.
- Provide a support email/portal and outline refund/upgrade policies.
- Track third-party licenses (MVSEP, DrumSep, SD3 mappings) and include attribution in your About dialog or documentation.
- Schedule regular version bumps in `package.json`, `backend/app/main.py`, and `RELEASE_NOTES.md` before each public shipment.

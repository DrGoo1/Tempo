const path = require("path");
const fs = require("fs/promises");
const { execFile } = require("child_process");

function execFileAsync(cmd, args, options = {}) {
  return new Promise((resolve, reject) => {
    execFile(cmd, args, options, (error, stdout, stderr) => {
      if (error) {
        error.stdout = stdout;
        error.stderr = stderr;
        reject(error);
        return;
      }
      resolve({ stdout, stderr });
    });
  });
}

module.exports = async function notarizeTrackScribe(context) {
  if (process.platform !== "darwin") {
    console.log("[notarytool] Skipping notarization: not on macOS.");
    return;
  }

  const profile = process.env.APPLE_NOTARYTOOL_PROFILE;
  const apiKeyPath = process.env.APPLE_API_KEY_PATH;
  const apiKeyId = process.env.APPLE_API_KEY_ID;
  const apiIssuer = process.env.APPLE_API_KEY_ISSUER;

  if (!profile && (!apiKeyPath || !apiKeyId || !apiIssuer)) {
    console.warn(
      "[notarytool] Missing credentials. Set APPLE_NOTARYTOOL_PROFILE or APPLE_API_KEY_PATH / APPLE_API_KEY_ID / APPLE_API_KEY_ISSUER. Skipping notarization."
    );
    return;
  }

  const { appOutDir, packager } = context;
  const appName = packager.appInfo.productFilename;
  const appPath = path.join(appOutDir, `${appName}.app`);
  const zipPath = path.join(appOutDir, `${appName}.zip`);

  console.log(`[notarytool] Creating zip: ${zipPath}`);
  try {
    await fs.rm(zipPath, { force: true });
    await execFileAsync("ditto", ["-c", "-k", "--keepParent", appPath, zipPath]);
  } catch (zipErr) {
    console.error("[notarytool] Failed to zip app before submission", zipErr.stderr || zipErr.message);
    throw zipErr;
  }

  const args = ["notarytool", "submit", zipPath, "--wait", "--output-format", "json"];
  if (profile) {
    args.push("--keychain-profile", profile);
  } else {
    args.push("--key", path.resolve(apiKeyPath), "--key-id", apiKeyId, "--issuer", apiIssuer);
  }

  console.log(`[notarytool] Submitting ${appName}.zip for notarization...`);
  try {
    const { stdout } = await execFileAsync("xcrun", args, { env: process.env });
    console.log(`[notarytool] Response: ${stdout}`);
  } catch (err) {
    console.error("[notarytool] Submission failed", err.stderr || err.message);
    throw err;
  } finally {
    await fs.rm(zipPath, { force: true }).catch(() => {});
  }
};

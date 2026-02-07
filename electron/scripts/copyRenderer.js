const fs = require("fs");
const path = require("path");

const frontendDist = path.resolve(__dirname, "../../frontend/dist");
const targetDir = path.resolve(__dirname, "../renderer");

if (!fs.existsSync(frontendDist)) {
  console.error(`[copyRenderer] Missing frontend build at ${frontendDist}. Run 'npm run build' inside frontend/ first.`);
  process.exit(1);
}

function copyRecursive(src, dest) {
  const stats = fs.statSync(src);
  if (stats.isDirectory()) {
    fs.mkdirSync(dest, { recursive: true });
    for (const entry of fs.readdirSync(src)) {
      copyRecursive(path.join(src, entry), path.join(dest, entry));
    }
  } else {
    fs.copyFileSync(src, dest);
  }
}

fs.rmSync(targetDir, { recursive: true, force: true });
fs.mkdirSync(targetDir, { recursive: true });
copyRecursive(frontendDist, targetDir);
console.log(`[copyRenderer] Copied frontend build into ${targetDir}`);

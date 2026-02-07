const path = require("path");
const net = require("net");
const { spawn } = require("child_process");
const { app, BrowserWindow, ipcMain, shell } = require("electron");

const BACKEND_HOST = process.env.TRACKSCRIBE_BACKEND_HOST || "127.0.0.1";
const BACKEND_PORT = Number(process.env.TRACKSCRIBE_BACKEND_PORT || 5757);
const isDev = Boolean(process.env.ELECTRON_START_URL) || !app.isPackaged;

let mainWindow = null;
let backendProcess = null;
let appIsQuitting = false;
let midiInputs = [];

async function waitForPort(port, host, timeoutMs = 15000) {
  const start = Date.now();
  return new Promise((resolve, reject) => {
    const retry = () => {
      const socket = net.createConnection({ port, host }, () => {
        socket.end();
        resolve();
      });
      socket.on("error", () => {
        socket.destroy();
        if (Date.now() - start > timeoutMs) {
          reject(new Error(`Timed out waiting for backend on ${host}:${port}`));
        } else {
          setTimeout(retry, 300);
        }
      });
    };
    retry();
  });
}

function spawnBackend() {
  const env = { ...process.env, TRACKSCRIBE_BACKEND_PORT: String(BACKEND_PORT) };

  if (backendProcess) {
    return Promise.resolve();
  }

  if (isDev) {
    const backendDir = path.resolve(__dirname, "..", "backend");
    backendProcess = spawn("python3", ["server.py"], {
      cwd: backendDir,
      env,
      stdio: "pipe",
    });
  } else {
    const binaryName = process.platform === "win32" ? "trackscribe-backend.exe" : "trackscribe-backend";
    const backendBinary = path.join(process.resourcesPath, "backend", binaryName);
    backendProcess = spawn(backendBinary, {
      env,
      stdio: "pipe",
    });
  }

  backendProcess.stdout?.on("data", (chunk) => {
    process.stdout.write(`[backend] ${chunk}`);
  });
  backendProcess.stderr?.on("data", (chunk) => {
    process.stderr.write(`[backend] ${chunk}`);
  });
  backendProcess.on("exit", (code) => {
    backendProcess = null;
    if (!appIsQuitting) {
      console.error(`Backend exited with code ${code ?? "unknown"}`);
    }
  });

  return waitForPort(BACKEND_PORT, BACKEND_HOST, 20000);
}

function stopBackend() {
  if (backendProcess) {
    backendProcess.removeAllListeners("exit");
    backendProcess.kill();
    backendProcess = null;
  }
}

function loadRenderer(win) {
  if (process.env.ELECTRON_START_URL) {
    win.loadURL(process.env.ELECTRON_START_URL);
    return;
  }

  const rendererIndex = path.join(__dirname, "renderer", "index.html");
  win.loadFile(rendererIndex);
}

function setupMidiBridge(windowRef) {
  let midiLib;
  try {
    midiLib = require("@julusian/midi");
  } catch (err) {
    console.warn("MIDI library not available", err);
    return;
  }

  const translateMessage = (bytes) => {
    const [status, data1 = 0, data2 = 0] = bytes;
    if (typeof status !== "number") {
      return null;
    }
    const channel = status & 0x0f;
    const type = status & 0xf0;

    if (type === 0x90 && data2 > 0) {
      return { type: "note_on", note: data1, velocity: data2, channel };
    }
    if (type === 0x80 || (type === 0x90 && data2 === 0)) {
      return { type: "note_off", note: data1, velocity: data2, channel };
    }
    if (type === 0xb0) {
      return { type: "cc", cc: data1, value: data2, channel };
    }
    return null;
  };

  const portProbe = new midiLib.Input();
  const portCount = typeof portProbe.getPortCount === "function" ? portProbe.getPortCount() : 0;
  if (typeof portProbe.closePort === "function") {
    try {
      portProbe.closePort();
    } catch (_) {
      /* noop */
    }
  }
  for (let portIndex = 0; portIndex < portCount; portIndex += 1) {
    const input = new midiLib.Input();
    try {
      input.openPort(portIndex);
      input.ignoreTypes(false, false, false);
      input.on("message", (_deltaTime, message) => {
        const payload = translateMessage(message);
        if (payload && windowRef && !windowRef.isDestroyed()) {
          windowRef.webContents.send("midi-in", payload);
        }
      });
      midiInputs.push(input);
    } catch (err) {
      console.warn(`Unable to open MIDI port ${portIndex}`, err);
    }
  }
}

function teardownMidi() {
  midiInputs.forEach((input) => {
    try {
      input.closePort();
    } catch (err) {
      console.warn("Failed to close MIDI port", err);
    }
  });
  midiInputs = [];
}

async function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
    },
  });

  loadRenderer(mainWindow);
  setupMidiBridge(mainWindow);

  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

ipcMain.handle("reveal-in-finder", async (_event, targetPath) => {
  if (typeof targetPath === "string" && targetPath.length > 0) {
    shell.showItemInFolder(targetPath);
  }
});

app.whenReady().then(async () => {
  try {
    await spawnBackend();
  } catch (err) {
    console.error("Failed to start backend", err);
  }
  await createWindow();
});

app.on("before-quit", () => {
  appIsQuitting = true;
  teardownMidi();
  stopBackend();
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") {
    app.quit();
  }
});

app.on("activate", async () => {
  if (BrowserWindow.getAllWindows().length === 0) {
    await createWindow();
  }
});

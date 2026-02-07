const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("trackscribe", {
	revealInFinder: (targetPath) => ipcRenderer.invoke("reveal-in-finder", targetPath),
	onMidiIn: (callback) => {
		const handler = (_event, message) => {
			if (typeof callback === "function") callback(message);
		};
		ipcRenderer.on("midi-in", handler);
		return () => ipcRenderer.removeListener("midi-in", handler);
	},
});

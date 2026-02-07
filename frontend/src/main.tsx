import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { SessionStoreProvider } from "./store";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
	<SessionStoreProvider>
		<App />
	</SessionStoreProvider>
);

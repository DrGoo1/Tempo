import React, { useState } from "react";
import SessionPage from "./pages/SessionPage";
import MappingPage from "./pages/MappingPage";

export default function App() {
  const [page, setPage] = useState<"session" | "mapping">("session");

  return (
    <div style={{ maxWidth: 1200, margin: "0 auto" }}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 24 }}>
        <div>
          <div style={{ letterSpacing: 4, fontSize: 12, textTransform: "uppercase", opacity: 0.65 }}>UMBO GUMBO</div>
          <h1 style={{ margin: "6px 0 0 0" }}>Track Scribe</h1>
        </div>
        <div style={{ display: "flex", gap: 12 }}>
          <button
            onClick={() => setPage("session")}
            style={{
              padding: "10px 18px",
              borderRadius: 20,
              border: page === "session" ? "2px solid rgba(123,70,255,.9)" : "1px solid var(--stroke)",
              background: page === "session" ? "rgba(123,70,255,.18)" : "transparent",
              color: "inherit",
              fontWeight: 700,
            }}
          >
            Session
          </button>
          <button
            onClick={() => setPage("mapping")}
            style={{
              padding: "10px 18px",
              borderRadius: 20,
              border: page === "mapping" ? "2px solid rgba(245,197,66,.8)" : "1px solid var(--stroke)",
              background: page === "mapping" ? "rgba(245,197,66,.14)" : "transparent",
              color: "inherit",
              fontWeight: 700,
            }}
          >
            Mapping
          </button>
        </div>
      </header>
      {page === "session" ? <SessionPage /> : <MappingPage />}
    </div>
  );
}

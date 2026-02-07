import React, { useCallback, useEffect, useRef, useState } from "react";
import { postForm } from "../api";

export default function MvsepPanel({ apiToken }: { apiToken: string }) {
  const [algos, setAlgos] = useState<any[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const lastTokenRef = useRef<string>("");

  const load = useCallback(async () => {
    if (!apiToken) return;
    setErr(null);
    const form = new FormData();
    form.append("api_token", apiToken);
    try {
      const js = await postForm("/mvsep/algorithms", form);
      setAlgos(js.algorithms || []);
    } catch (e: any) {
      setErr(e.message);
    }
  }, [apiToken]);

  useEffect(() => {
    if (!apiToken) {
      setAlgos([]);
      lastTokenRef.current = "";
      return;
    }
    if (lastTokenRef.current === apiToken) {
      return;
    }
    lastTokenRef.current = apiToken;
    load();
  }, [apiToken, load]);

  return (
    <div className="card">
      <h3>MVSEP</h3>
      <div className="row">
        <button onClick={load} disabled={!apiToken}>Load Algorithms</button>
        <small>{algos.length ? `${algos.length} algorithms loaded` : "Not loaded"}</small>
      </div>
      {err && <small style={{ color: "crimson" }}>{err}</small>}
      {algos.length > 0 && (
        <pre style={{ maxHeight: 180 }}>{JSON.stringify(algos.slice(0, 10), null, 2)}</pre>
      )}
    </div>
  );
}

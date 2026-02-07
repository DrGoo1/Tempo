import React from "react";

export default function StemList({ outputs, midiPath }: { outputs: string[]; midiPath: string | null }) {
  return (
    <div className="card">
      <h3>Outputs</h3>
      {midiPath && (
        <div>
          <div>
            <strong>MIDI:</strong>
          </div>
          <pre>{midiPath}</pre>
          <small>Path is on your local machine (backend cache). You can open it directly.</small>
        </div>
      )}
      {outputs.length > 0 && (
        <>
          <div>
            <strong>DrumSep stems (cached):</strong>
          </div>
          <pre style={{ maxHeight: 180 }}>{JSON.stringify(outputs, null, 2)}</pre>
        </>
      )}
      {!midiPath && outputs.length === 0 && <small>No outputs yet.</small>}
    </div>
  );
}

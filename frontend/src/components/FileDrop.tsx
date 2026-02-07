import React from "react";

export default function FileDrop(props: {
  label: string;
  accept: string;
  onFile: (f: File | null) => void;
}) {
  const { label, accept, onFile } = props;

  return (
    <div>
      <label>{label}</label>
      <div className="row">
        <input
          type="file"
          accept={accept}
          onChange={(e) => onFile(e.target.files?.[0] ?? null)}
        />
      </div>
    </div>
  );
}

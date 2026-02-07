import React from "react";

type ToggleProps = {
  label?: string;
  value: boolean;
  onChange: (value: boolean) => void;
};

export default function Toggle({ label, value, onChange }: ToggleProps) {
  return (
    <label style={{ display: "inline-flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
      <span
        style={{
          width: 40,
          height: 22,
          borderRadius: 999,
          background: value ? "rgba(46,229,157,.85)" : "rgba(255,255,255,.25)",
          position: "relative",
          transition: "background 0.2s ease",
        }}
      >
        <span
          style={{
            position: "absolute",
            top: 3,
            left: value ? 20 : 3,
            width: 16,
            height: 16,
            borderRadius: "50%",
            background: "#fff",
            transition: "left 0.2s ease",
          }}
        />
      </span>
      {label && <span style={{ fontSize: 13 }}>{label}</span>}
      <input
        type="checkbox"
        checked={value}
        onChange={(e) => onChange(e.target.checked)}
        style={{ display: "none" }}
      />
    </label>
  );
}

import React from "react";

type CardProps = {
  title?: string;
  subtitle?: string;
  right?: React.ReactNode;
  children: React.ReactNode;
};

export default function Card({ title, subtitle, right, children }: CardProps) {
  return (
    <div className="card" style={{ position: "relative" }}>
      {(title || subtitle || right) && (
        <div style={{ display: "flex", alignItems: "flex-start", gap: 12, marginBottom: 16 }}>
          <div style={{ flex: 1 }}>
            {title && <h3 style={{ margin: 0 }}>{title}</h3>}
            {subtitle && (
              <div style={{ fontSize: 13, opacity: 0.75, marginTop: 4 }}>{subtitle}</div>
            )}
          </div>
          {right && <div style={{ display: "flex", gap: 8 }}>{right}</div>}
        </div>
      )}
      {children}
    </div>
  );
}

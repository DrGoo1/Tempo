import React from "react";

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "ghost" | "gold";
};

const VARIANT_STYLES: Record<NonNullable<ButtonProps["variant"]>, React.CSSProperties> = {
  primary: {
    background: "linear-gradient(135deg, rgba(123,70,255,.9), rgba(86,156,214,.9))",
    color: "#fff",
    border: "none",
  },
  ghost: {
    background: "transparent",
    border: "1px solid rgba(255,255,255,.2)",
    color: "#fff",
  },
  gold: {
    background: "linear-gradient(135deg, rgba(245,197,66,.95), rgba(255,214,102,.9))",
    color: "#1b1200",
    border: "none",
  },
};

export default function Button({ variant = "primary", style, ...rest }: ButtonProps) {
  const styles: React.CSSProperties = {
    padding: "10px 18px",
    borderRadius: 16,
    fontWeight: 700,
    cursor: rest.disabled ? "not-allowed" : "pointer",
    opacity: rest.disabled ? 0.5 : 1,
    transition: "transform 0.15s ease",
    ...VARIANT_STYLES[variant],
    ...style,
  };

  return <button {...rest} style={styles} />;
}

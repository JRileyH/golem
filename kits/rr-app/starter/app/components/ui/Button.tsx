import type { ButtonHTMLAttributes } from "react";

type Props = ButtonHTMLAttributes<HTMLButtonElement> & { tone?: "primary" | "plain" };

export function Button({ tone = "primary", className = "", type = "button", ...rest }: Props) {
  const look =
    tone === "primary"
      ? "bg-brand text-brand-ink hover:opacity-90"
      : "border border-line bg-transparent text-ink hover:bg-line/40";
  return (
    <button
      type={type}
      className={`rounded-ui px-4 py-2 text-sm font-medium transition disabled:opacity-50 ${look} ${className}`}
      {...rest}
    />
  );
}

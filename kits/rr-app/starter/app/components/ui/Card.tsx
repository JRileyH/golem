import type { HTMLAttributes } from "react";

export function Card({ className = "", ...rest }: HTMLAttributes<HTMLDivElement>) {
  return <div className={`rounded-ui border border-line bg-surface p-4 ${className}`} {...rest} />;
}

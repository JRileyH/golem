const formatter = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short" });

export function formatWhen(date: Date): string {
  return formatter.format(date);
}

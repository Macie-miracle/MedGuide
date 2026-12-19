import type { Lang, Role, Severity, User } from "./types";

export const APP_TIMEZONE = "Asia/Phnom_Penh";

const locale = (lang: Lang) => (lang === "km" ? "km-KH" : "en-GB");

/** A calendar date from the API ("2026-12-16"), shown without shifting time zones. */
export function formatDate(value: string | null | undefined, lang: Lang): string {
  if (!value) return "";
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  const date = m ? new Date(Date.UTC(+m[1], +m[2] - 1, +m[3])) : new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(locale(lang), {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: m ? "UTC" : APP_TIMEZONE,
  }).format(date);
}

/** A timestamp from the API, shown in Cambodia time. */
export function formatDateTime(value: string | null | undefined, lang: Lang): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(locale(lang), {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: APP_TIMEZONE,
  }).format(date);
}

export function hostOf(url: string | null | undefined): string {
  if (!url) return "";
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

const SEVERITY_ORDER: Severity[] = ["contraindicated", "major", "moderate", "minor"];

export function severityRank(s: Severity | null | undefined): number {
  const i = s ? SEVERITY_ORDER.indexOf(s) : -1;
  return i === -1 ? SEVERITY_ORDER.length : i;
}

/** Severity colours shared by web and mobile (text on a light tint). */
export const SEVERITY_COLORS: Record<Severity, { fg: string; bg: string }> = {
  contraindicated: { fg: "#8a1c1c", bg: "#fde8e8" },
  major: { fg: "#9a3412", bg: "#ffedd5" },
  moderate: { fg: "#854d0e", bg: "#fef9c3" },
  minor: { fg: "#1e40af", bg: "#dbeafe" },
};

export const ATC_GROUP_LETTERS = [
  "A", "B", "C", "D", "G", "H", "J", "L", "M", "N", "P", "R", "S", "V",
] as const;

export const ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("");

// Role checks mirror backend/app/api/deps.py: admin passes every check.
export function hasRole(user: User | null | undefined, ...roles: Role[]): boolean {
  if (!user) return false;
  return user.role === "admin" || roles.includes(user.role);
}

export const canReview = (u: User | null | undefined) => hasRole(u, "pharmacist_reviewer");
export const isAdmin = (u: User | null | undefined) => hasRole(u);
/** Professional mode is open to verified professionals, reviewers and admins. */
export const canUseProfessionalMode = (u: User | null | undefined) =>
  hasRole(u, "professional", "pharmacist_reviewer");

/** "metformin (Glucophage) 500 mg tablet" for a stock product. */
export function productName(p: {
  generic_name: string | null;
  brand_name: string | null;
  strength: string;
  dosage_form: string;
}): string {
  const brand = p.brand_name ? ` (${p.brand_name})` : "";
  return `${p.generic_name ?? "?"}${brand} ${p.strength} ${p.dosage_form.replace(/_/g, " ")}`;
}

/** True for a real calendar date written as YYYY-MM-DD (what the stock API expects). */
export function isIsoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const d = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === value;
}

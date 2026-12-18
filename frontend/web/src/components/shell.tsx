"use client";

import { canReview, isAdmin, type MessageKey } from "@mediguide/core";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense } from "react";
import { useApp } from "./app-context";
import { Segmented } from "./ui";

interface NavItem {
  href: string;
  key: MessageKey;
}

const MAIN: NavItem[] = [
  { href: "/", key: "navHome" },
  { href: "/search", key: "navSearch" },
  { href: "/atc", key: "navAtc" },
  { href: "/diseases", key: "navDiseases" },
  { href: "/guides", key: "navGuides" },
  { href: "/trends", key: "navTrends" },
  { href: "/stock", key: "navStock" },
  { href: "/assistant", key: "navAssistant" },
  { href: "/settings", key: "navSettings" },
];

function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

export function Shell({ children }: { children: React.ReactNode }) {
  const app = useApp();
  const { t, lang, setLang, mode, setMode, canPro, user } = app;
  const emergency = app.meta?.emergency_number ?? "119";
  const admin: NavItem[] = [];
  if (canReview(user)) admin.push({ href: "/admin/review", key: "navReview" });
  if (isAdmin(user)) {
    admin.push({ href: "/admin/sources", key: "navSources" });
    admin.push({ href: "/admin/runs", key: "navRuns" });
  }

  const nav = (pathname: string) => {
    const link = (item: NavItem) => (
      <Link
        key={item.href}
        href={item.href}
        aria-current={isActive(pathname, item.href) ? "page" : undefined}
      >
        {t(item.key)}
      </Link>
    );
    return (
      <nav className="sidenav" aria-label="Main">
        {MAIN.map(link)}
        {admin.length > 0 ? <div className="nav-group">Admin</div> : null}
        {admin.map(link)}
      </nav>
    );
  };

  return (
    <>
      <a href="#main" className="skip-link">
        Skip to content
      </a>
      <div className="emergency-bar">
        {t("emergencyCall", { number: "" })}
        <a href={`tel:${emergency}`}>{emergency}</a>
      </div>
      <header className="topbar">
        <div className="topbar-inner">
          <Link href="/" className="brand">
            {t("appName")}
          </Link>
          <span className="muted small">{t("tagline")}</span>
          <div className="topbar-controls">
            <Segmented
              ariaLabel={t("language")}
              value={lang}
              onChange={setLang}
              options={[
                { value: "en", label: "English" },
                { value: "km", label: "ខ្មែរ" },
              ]}
            />
            {canPro ? (
              <Segmented
                ariaLabel={t("mode")}
                value={mode}
                onChange={setMode}
                options={[
                  { value: "professional", label: t("modeProfessional") },
                  { value: "public", label: t("modePublic") },
                ]}
              />
            ) : (
              <span className="badge" title={t("modePublicHint")}>
                {t("modePublic")}
              </span>
            )}
            {user ? (
              <button className="btn small" onClick={() => void app.signOut()}>
                {t("signOut")}
              </button>
            ) : (
              <Link className="btn small primary" href="/login">
                {t("signIn")}
              </Link>
            )}
          </div>
        </div>
      </header>
      <div className="layout">
        <Suspense fallback={nav("")}>
          <CurrentPath render={nav} />
        </Suspense>
        <main id="main">
          <p className="disclaimer" role="note">
            {app.meta?.disclaimer?.[lang] ?? t("disclaimer")}
          </p>
          {children}
        </main>
      </div>
      <footer className="footer">
        <div className="footer-inner">
          {t("disclaimer")} · {t("emergencyCall", { number: emergency })}
        </div>
      </footer>
    </>
  );
}

/** The current path is only known at request time, so it renders inside Suspense. */
function CurrentPath({ render }: { render: (pathname: string) => React.ReactNode }) {
  return <>{render(usePathname() ?? "/")}</>;
}

/** Wraps a page that needs a signed-in user, optionally with a role check. */
export function RequireUser({
  children,
  allow,
}: {
  children: React.ReactNode;
  allow?: (u: NonNullable<ReturnType<typeof useApp>["user"]>) => boolean;
}) {
  const { user, userLoading, t } = useApp();
  if (userLoading) return <p className="muted">{t("loading")}</p>;
  if (!user)
    return (
      <div className="card">
        <p>{t("signInNeeded")}</p>
        <Link className="btn primary" href="/login">
          {t("signIn")}
        </Link>
      </div>
    );
  if (allow && !allow(user)) return <div className="alert-error">{t("noAccess")}</div>;
  return <>{children}</>;
}

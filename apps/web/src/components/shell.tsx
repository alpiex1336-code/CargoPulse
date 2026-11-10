"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import type { Principal } from "@/lib/types";
import { api } from "@/lib/api";
import { LocaleSwitch, useLocale } from "./locale";
import { ErrorNotice } from "./ui";
const navigation = [
  ["/operations", "Recovery desk", "復原作業台", "01"],
  ["/evidence", "Evidence", "證據", "02"],
  ["/policies", "Policies", "政策", "03"],
  ["/integrations", "Integrations", "整合", "04"],
  ["/audit", "Audit trail", "稽核紀錄", "05"],
  ["/help", "Operator guide", "操作指引", "06"],
] as const;
export function Shell({
  user,
  children,
}: {
  user: Principal;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const { t } = useLocale();
  const [error, setError] = useState<unknown>();
  const [pending, setPending] = useState(false);
  async function logout() {
    setPending(true);
    try {
      await api("/auth/logout", { method: "POST" });
      router.replace("/login");
      router.refresh();
    } catch (e) {
      setError(e);
      setPending(false);
    }
  }
  return (
    <div className="app">
      <a className="skip" href="#main">
        {t("Skip to content", "跳至主要內容")}
      </a>
      <aside className="sidebar">
        <Link href="/operations" className="brand">
          <span className="brand-symbol" aria-hidden="true">
            C<span>↗</span>
          </span>
          <span>
            CargoPulse<small>{t("OPERATIONS WORKSPACE", "作業工作區")}</small>
          </span>
        </Link>
        <p className="nav-label">{t("WORKSPACE", "工作區")}</p>
        <nav aria-label={t("Main navigation", "主要導覽")}>
          {navigation.map(([href, en, zh, n]) => (
            <Link
              key={href}
              href={href}
              aria-current={pathname.startsWith(href) ? "page" : undefined}
            >
              <span>{n}</span>
              {t(en, zh)}
            </Link>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <p className="nav-label">{t("OPERATING BOUNDARY", "作業範圍")}</p>
          <p>
            {t(
              "Decision support. Human authority.",
              "決策支援。由人員掌握決策權。",
            )}
          </p>
          <span className="badge">
            {t("EXTERNAL WRITES DISABLED", "外部寫入已停用")}
          </span>
          <Link href="/protect" className="muted-link">
            {t("Protect · unavailable", "Protect · 尚未提供")}
          </Link>
        </div>
      </aside>
      <div className="workspace">
        <div className="topbar">
          <div className="tenant">
            <span className="tenant-dot" aria-hidden="true" />
            <div>
              <strong>{t("Tenant workspace", "租戶工作區")}</strong>
              <code>{user.tenant_id}</code>
            </div>
          </div>
          <div className="account">
            <LocaleSwitch />
            <span>
              {user.roles.join(" · ")}
              <small>
                {user.auth_mode === "development"
                  ? t("DEVELOPMENT IDENTITY", "開發身分")
                  : "OIDC"}{" "}
                · {user.subject}
              </small>
            </span>
            {user.auth_mode === "development" ? (
              <button
                className="quiet"
                onClick={() =>
                  router.push(
                    `/login?switch=1&next=${encodeURIComponent(pathname + location.search)}`,
                  )
                }
              >
                {t("Switch role", "切換角色")}
              </button>
            ) : null}
            <button className="quiet" onClick={logout} disabled={pending}>
              {t("Sign out", "登出")}
            </button>
          </div>
        </div>
        <div className="evidence-strip">
          <span>SYNTHETIC / NOT CONNECTED</span>
          <span>
            {t(
              "Proposals and decisions remain inside CargoPulse.",
              "建議方案及決策僅記錄於 CargoPulse。",
            )}
          </span>
        </div>
        <main id="main" tabIndex={-1}>
          <ErrorNotice error={error} />
          {children}
        </main>
        <footer>
          <span>
            CargoPulse ·{" "}
            {t("Synthetic recovery evaluation", "合成資料復原評估")}
          </span>
          <div>
            <Link href="/privacy">{t("Privacy", "私隱")}</Link>
            <Link href="/terms">{t("Terms", "使用條款")}</Link>
          </div>
        </footer>
      </div>
    </div>
  );
}

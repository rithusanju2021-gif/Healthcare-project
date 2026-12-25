import { Link, useLocation } from "react-router-dom";
import { LanguageSelector } from "../components/LanguageSelector";
import { useAuth } from "../context/AuthContext";

export function PortalLayout({ title, links, children }) {
  const { user, logout } = useAuth();
  const loc = useLocation();
  const current = loc.pathname + loc.search;

  return (
    <div>
      <header className="topbar">
        <div className="container topbar-inner">
          <Link to="/" className="brand">
            <img src="/logo.svg" alt="" width="32" height="32" />
            <span>{title}</span>
          </Link>
          <div className="row" style={{ flexWrap: "nowrap" }}>
            <LanguageSelector compact />
            {user && <button className="btn btn-secondary btn-sm" onClick={logout}>Sign Out</button>}
          </div>
        </div>
      </header>
      <main className="page-shell">
        <div className="container portal-grid">
          <aside className="portal-side" aria-label="Portal menu">
            {links.map(([to, label]) => {
              const isActive =
                current === to ||
                (to.endsWith("?tab=overview") && loc.pathname === "/admin" && !loc.search);
              return (
                <Link key={to} to={to} className={`nav-link${isActive ? " active" : ""}`}>
                  {label}
                </Link>
              );
            })}
            <hr style={{ border: 0, borderTop: "1px solid var(--border)", margin: ".5rem 0" }} />
            <Link to="/dashboard" className="nav-link">← Patient Home</Link>
          </aside>
          <section className="stack">{children}</section>
        </div>
      </main>
    </div>
  );
}

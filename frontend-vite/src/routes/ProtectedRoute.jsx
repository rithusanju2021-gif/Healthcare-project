import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export function ProtectedRoute({ roles, children }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <div className="card">Loading session…</div>;
  if (!user) {
    const target = loc.pathname.startsWith("/admin") ? "/admin/login" : "/login";
    return <Navigate to={target} replace />;
  }
  if (roles && !roles.includes(user.role)) {
    return (
      <div className="card alert alert-warn">
        <strong>Access restricted.</strong> This page requires {roles.join(" or ")} permissions.
      </div>
    );
  }
  return children;
}

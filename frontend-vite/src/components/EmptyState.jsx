export function EmptyState({ title, description, action }) {
  return (
    <div className="card" style={{ textAlign: "center", padding: "2rem 1rem" }}>
      <h3 style={{ margin: "0 0 .35rem" }}>{title}</h3>
      <p style={{ margin: "0 0 1rem", fontSize: ".88rem", color: "var(--muted)" }}>{description}</p>
      {action}
    </div>
  );
}

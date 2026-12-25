import { useEffect, useState } from "react";
import { apiRequest } from "../services/api";

export function useApiStatus() {
  const [online, setOnline] = useState(null);

  useEffect(() => {
    apiRequest("/api/health")
      .then((d) => setOnline(Boolean(d.success)))
      .catch(() => setOnline(false));
  }, []);

  return online;
}

import { useState } from "react";

export function useGeolocation() {
  const [locating, setLocating] = useState(false);

  const getPosition = () =>
    new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject(new Error("Location is not supported in this browser."));
        return;
      }
      setLocating(true);
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          setLocating(false);
          resolve({ lat: pos.coords.latitude, lon: pos.coords.longitude });
        },
        () => {
          setLocating(false);
          reject(new Error("Location permission denied. Enter a city or 6-digit PIN code instead."));
        },
        { enableHighAccuracy: true, timeout: 10000 }
      );
    });

  return { locating, getPosition };
}

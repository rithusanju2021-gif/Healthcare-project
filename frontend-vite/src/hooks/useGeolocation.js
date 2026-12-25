import { useState } from "react";

export function useGeolocation() {
  const [locating, setLocating] = useState(false);

  const getPosition = () =>
    new Promise((resolve, reject) => {
      if (typeof navigator === "undefined" || !navigator.geolocation) {
        reject(new Error("GPS geolocation is not supported on this browser or device. Enter your city or PIN code manually."));
        return;
      }
      setLocating(true);
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          setLocating(false);
          resolve({
            lat: pos.coords.latitude,
            lon: pos.coords.longitude,
            accuracy_m: Math.round(pos.coords.accuracy || 0),
          });
        },
        (err) => {
          setLocating(false);
          if (err?.code === 1) {
            reject(new Error("Location permission was denied. You can allow location in browser settings or enter your city, area, or 6-digit PIN code manually."));
          } else if (err?.code === 2) {
            reject(new Error("GPS signal is unavailable right now. Please enter your city, area, or 6-digit PIN code manually."));
          } else if (err?.code === 3) {
            reject(new Error("Location detection timed out. Try again or enter your city or PIN code manually."));
          } else {
            reject(new Error("Unable to detect your location. Please enter your city or PIN code manually."));
          }
        },
        { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 }
      );
    });

  return { locating, getPosition };
}

"use client";

import { useEffect } from "react";

import { captureRefFromUrl } from "@/lib/ref";

/** На любой странице запоминает код партнёра из ссылки (?ref= или utm_source=partner). */
export function RefCapture() {
  useEffect(() => {
    captureRefFromUrl();
  }, []);
  return null;
}

"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect } from "react";

import { rememberRef } from "@/lib/ref";

/** Короткая ссылка партнёра moonra.pro/r/<код>: запоминаем код и ведём на главную. */
export default function PartnerLink() {
  const { code } = useParams<{ code: string }>();
  const router = useRouter();
  useEffect(() => {
    const c = String(code ?? "");
    rememberRef(c, { utm_source: "partner", utm_medium: "referral", utm_content: c });
    router.replace(`/?utm_source=partner&utm_medium=referral&utm_content=${encodeURIComponent(c)}`);
  }, [code, router]);
  return null;
}

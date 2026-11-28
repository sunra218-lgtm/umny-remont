import type { ReactNode } from "react";

import { site } from "@/data/site";

import { RevealObserver, SiteFooter, SiteHeader } from "./_ui/chrome";
import "./site.css";

export default function SiteLayout({ children }: { children: ReactNode }) {
  return (
    <div className="site" data-theme={site.theme}>
      <SiteHeader />
      <main>{children}</main>
      <SiteFooter />
      <RevealObserver />
    </div>
  );
}

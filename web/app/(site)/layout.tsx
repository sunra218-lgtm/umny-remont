import type { ReactNode } from "react";

import { RevealObserver, SiteFooter, SiteHeader } from "./_ui/chrome";
import "./site.css";

export default function SiteLayout({ children }: { children: ReactNode }) {
  return (
    <div className="site">
      <SiteHeader />
      <main>{children}</main>
      <SiteFooter />
      <RevealObserver />
    </div>
  );
}

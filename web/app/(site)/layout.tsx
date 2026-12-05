import type { ReactNode } from "react";

import { RevealObserver, SiteFooter, SiteHeader } from "./_ui/chrome";
import { CookieConsent } from "./_ui/cookie-consent";
import "./site.css";

export default function SiteLayout({ children }: { children: ReactNode }) {
  return (
    <div className="site">
      <SiteHeader />
      <main>{children}</main>
      <SiteFooter />
      <RevealObserver />
      <CookieConsent />
    </div>
  );
}

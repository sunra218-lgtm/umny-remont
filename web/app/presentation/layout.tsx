import type { ReactNode } from "react";

import "../(site)/site.css";

/** Презентация для клиентов: без шапки и подвала сайта, во весь экран. Открыта всем, без входа. */
export default function DeckLayout({ children }: { children: ReactNode }) {
  return <div className="site deck-root">{children}</div>;
}

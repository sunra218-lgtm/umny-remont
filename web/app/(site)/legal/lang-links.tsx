import Link from "next/link";

/** Переключатель языка у документа: русская редакция — основная для России. */
export function DocLang({ path, en }: { path: string; en: boolean }) {
  return (
    <p className="small">
      {en ? <Link href={path}>Русский</Link> : <b>Русский</b>} · {en ? <b>English</b> : <Link href={`${path}?lang=en`}>English</Link>}
    </p>
  );
}

"""Перенос фото с диска сервера в S3 при переходе в боевой режим (deploy/go-live.sh).

    python -m app.media_to_s3            # копирует /data/media → бакет S3_BUCKET

Ключи файлов не меняются, поэтому ссылки в базе продолжают работать. Уже лежащие в бакете
файлы того же размера пропускаются: команду можно запускать повторно.
"""

import mimetypes
import sys
from pathlib import Path

from app.core.config import get_settings
from app.core.storage import S3Storage


def main() -> int:
    s = get_settings()
    root = Path(s.storage_local_dir)
    if not root.is_dir():
        print(f"Папки {root} нет — переносить нечего")
        return 0
    st = S3Storage()
    st._ensure_bucket()
    done = skipped = failed = 0
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        key = path.relative_to(root).as_posix()
        try:
            head = st.client.head_object(Bucket=st.bucket, Key=key)
            if int(head.get("ContentLength", -1)) == path.stat().st_size:
                skipped += 1
                continue
        except Exception:  # noqa: BLE001, S110 — нет в бакете: копируем
            pass
        try:
            ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            st._put(key, path.read_bytes(), ctype)
            done += 1
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"Не скопирован {key}: {exc}", file=sys.stderr)
    print(f"Фото в хранилище: скопировано {done}, уже были {skipped}, ошибок {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

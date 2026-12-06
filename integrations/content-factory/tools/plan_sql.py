"""Собирает SQL контент-плана для таблицы moonra_plan из CSV.

    python3 tools/plan_sql.py <план.csv> <выход.sql> "<комментарий в начале файла>"

CSV: первые колонки date,dow,slot,rubric,goal,title,hook,cta,cta_code,channels,language
(как в плане декабря); необязательные audience, plot, voiceover — сюжет и текст за кадром из ТЗ.
Повторный запуск SQL обновляет только строки, по которым ролик ещё не снят (project_id пуст).
"""

import csv
import sys


def q(v: str | None) -> str:
    if v is None or v == "":
        return "NULL"
    return "'" + str(v).replace("'", "''") + "'"


def main(src: str, dst: str, title: str) -> None:
    rows = list(csv.DictReader(open(src, encoding="utf-8-sig")))
    vals = []
    for r in rows:
        plot = r.get("plot") or ""
        if plot.startswith("Сценарий пишет завод"):
            plot = ""
        vals.append(
            "  ("
            + ", ".join(
                [
                    q(r["date"]), q(r["slot"]), q(r["rubric"]), q(r["goal"]),
                    q(r["title"].replace("\n", " ")), q(r["hook"]), q(r["cta"]), q(r["cta_code"]),
                    q(r["channels"]), q(r.get("language") or "ru"),
                    q(r.get("audience")), q(plot), q(r.get("voiceover")),
                ]
            )
            + ")"
        )
    sql = (
        f"-- {title}\n"
        f"-- Источник: {src.split('/')[-1]} ({len(rows)} роликов). Повторный запуск обновляет\n"
        "-- тексты строк, которые ещё не сняты (project_id пуст).\n"
        "INSERT INTO moonra_plan (plan_date, slot, rubric, goal, title, hook, cta, cta_code, channels, language, audience, plot, voiceover) VALUES\n"
        + ",\n".join(vals)
        + "\nON CONFLICT (plan_date, slot) DO UPDATE SET\n"
        "  rubric = EXCLUDED.rubric, goal = EXCLUDED.goal, title = EXCLUDED.title, hook = EXCLUDED.hook,\n"
        "  cta = EXCLUDED.cta, cta_code = EXCLUDED.cta_code, channels = EXCLUDED.channels,\n"
        "  language = EXCLUDED.language, audience = EXCLUDED.audience, plot = EXCLUDED.plot, voiceover = EXCLUDED.voiceover\n"
        "WHERE moonra_plan.project_id IS NULL;\n"
    )
    open(dst, "w", encoding="utf-8").write(sql)
    print(f"{dst}: {len(rows)} строк")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "Контент-план moonra")

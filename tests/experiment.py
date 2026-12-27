"""Запуск из корня проекта через python -m tests.experiment."""

from pathlib import Path
from statistics import median

from backend.data import sample
from backend.optimizer import calculate
from backend.reports import export


def main():
    demo = sample()
    docs = Path("docs")
    docs.mkdir(exist_ok=True)
    lines = [
        "# Проверка на демонстрационной базе",
        "",
        "Каждый объём стартует с одинаковыми остатками. Время в миллисекундах — медиана 7 прогонов отдельной стратегии без запуска приложения, чтения базы и подготовки отчёта. Нулевой бюджет снимает ограничение. Излишек учитывает только вновь купленное сырьё сверх дефицита.",
        "",
        "| Батончики | Способ | Заказ с доставкой, ₽ | Экономия к ручному, ₽ | Излишек, кг | Время, мс |",
        "|---:|:---|---:|---:|---:|---:|",
    ]
    for n in (500, 1000, 5000, 10000, 50000):
        trials = [calculate(demo, n) for _ in range(7)]
        x = trials[-1]
        for k, title in (("manual", "Ручной"), ("cheap", "По цене"), ("optimal", "FormulaCost")):
            plan = x["plans"][k]
            t = median(y["plans"][k]["ms"] for y in trials)
            delta = x["plans"]["manual"]["total"] - plan["total"]
            lines.append(
                f"| {n} | {title} | {plan['total']:.2f} | {delta:.2f} | {plan['remains']['кг']:.6f} | {t:.3f} |"
            )
    lines.extend(
        [
            "",
            "Каждый план относится к отдельной разовой закупке. Остатки не переносятся между опытами. Все исходные данные вымышлены.",
        ]
    )
    (docs / "Эксперимент.md").write_text("\n".join(lines), encoding="utf-8")
    demo_result = calculate(demo)
    for k in ("recipe", "plan", "finance", "experiment"):
        (docs / (k + ".pdf")).write_bytes(export(demo, demo_result, k, "pdf")[0])
    print("\n".join(lines))
    print({k: v for k, v in demo_result.items() if k not in ("plan", "plans", "needs")})


if __name__ == "__main__":
    main()

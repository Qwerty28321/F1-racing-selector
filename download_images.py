import os
import requests

DRIVERS = [
    ("George Russell", "RUS", "Mercedes"),
    ("Kimi Antonelli", "ANT", "Mercedes"),
    ("Charles Leclerc", "LEC", "Ferrari"),
    ("Lewis Hamilton", "HAM", "Ferrari"),
    ("Max Verstappen", "VER", "Red Bull Racing"),
    ("Isack Hadjar", "HAD", "Red Bull Racing"),
    ("Lando Norris", "NOR", "McLaren"),
    ("Oscar Piastri", "PIA", "McLaren"),
    ("Liam Lawson", "LAW", "Racing Bulls"),
    ("Arvid Lindblad", "LIN", "Racing Bulls"),
    ("Pierre Gasly", "GAS", "Alpine"),
    ("Franco Colapinto", "COL", "Alpine"),
    ("Oliver Bearman", "BEA", "Haas"),
    ("Esteban Ocon", "OCO", "Haas"),
    ("Nico Hulkenberg", "HUL", "Audi"),
    ("Gabriel Bortoleto", "BOR", "Audi"),
    ("Carlos Sainz", "SAI", "Williams"),
    ("Alexander Albon", "ALB", "Williams"),
    ("Fernando Alonso", "ALO", "Aston Martin"),
    ("Lance Stroll", "STR", "Aston Martin"),
    ("Sergio Perez", "PER", "Cadillac"),
    ("Valtteri Bottas", "BOT", "Cadillac"),
]

BASE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(BASE, "frontend", "images", "drivers")
os.makedirs(FOLDER, exist_ok=True)

RAW = "https://raw.githubusercontent.com/TracingInsights/2026/main/images/headshots"

success = 0

for name, code, team in DRIVERS:
    url = f"{RAW}/{team}/{code}.png"
    filename = name.lower().replace(" ", "-") + ".png"
    destination = os.path.join(FOLDER, filename)

    print(f"Скачиваю: {name}")

    try:
        response = requests.get(url, timeout=20)
        response.raise_for_status()

        if len(response.content) < 5000:
            print("  ОШИБКА: файл слишком маленький")
            continue

        with open(destination, "wb") as file:
            file.write(response.content)

        print("  OK")
        success += 1

    except Exception as e:
        print(f"  ОШИБКА: {e}")

print(f"\nГотово! Скачано: {success} из {len(DRIVERS)}")
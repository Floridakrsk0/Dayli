#!/usr/bin/env python3
"""
Сортировка хоккейных игроков по командам.

Формат входного файла:
  1 ViErro lw        <- номер имя позиция (опционально)
  11 Голкипер        <- номер 11 или 12 — всегда вратарь
  B/G/В Имя          <- буква — вратарь

Позиции: RW, LW, C, LD, RD, F (любая в нападении), D (любая в защите), G
Цель: две команды, в каждой по RW+LW+C+LD+RD+G

Правила:
- Номера 1-10 — полевые игроки
- Номера 11-12, буква B/G/В — вратари
- Без позиции — универсал, получает конкретную недостающую позицию
"""

import re
import sys
from pathlib import Path


FIELD_POSITIONS = ["RW", "LW", "C", "LD", "RD"]

POSITION_SYNONYMS = {
    "rw": "RW",
    "lw": "LW",
    "c": "C",
    "ld": "LD",
    "rd": "RD",
    "f": "F",
    "d": "D",
    "g": "G",
    "goalie": "G",
}

GOALIE_MARKERS = {"B", "G", "В"}


def parse_players(filepath: str) -> list:
    """Парсит файл со списком игроков."""
    players = []
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            if line in ("Утро", "день", "вечер"):
                continue
            if re.match(r"^\d{1,2}:\d{2}$", line):
                continue

            parts = line.split()
            if not parts:
                continue

            # Маркер вратаря: B, G (латиница) или В (кириллица)
            if parts[0] in GOALIE_MARKERS:
                player_name = parts[1] if len(parts) > 1 else "Вратарь"
                players.append({
                    "num": parts[0],
                    "name": player_name,
                    "pos": "G",
                    "is_goalie": True,
                })
                continue

            if not parts[0].isdigit():
                continue

            player_num = int(parts[0])

            if player_num in (11, 12):
                player_name = parts[1] if len(parts) > 1 else f"Вратарь {player_num}"
                players.append({
                    "num": player_num,
                    "name": player_name,
                    "pos": "G",
                    "is_goalie": True,
                })
            else:
                player_name = parts[1] if len(parts) > 1 else "?"
                pos_raw = parts[2].lower() if len(parts) > 2 else ""
                if pos_raw in POSITION_SYNONYMS:
                    player_pos = POSITION_SYNONYMS[pos_raw]
                else:
                    player_pos = ""  # универсал — будет назначена позиция
                players.append({
                    "num": player_num,
                    "name": player_name,
                    "pos": player_pos,
                    "is_goalie": False,
                })

    return players


def allowed_positions(player: dict) -> list:
    """Позиции, которые может занять игрок (F — нападение, D — защита)."""
    pos = player["pos"]
    if pos == "F":
        return [p for p in FIELD_POSITIONS if p in ("RW", "LW", "C")]
    if pos == "D":
        return ["LD", "RD"]
    if pos:
        return [pos]
    return list(FIELD_POSITIONS)


def distribute(players: list) -> tuple:
    """
    Распределяет по двум командам с назначением позиций.

    Стратегия:
    1. Вратари — по одному в каждую
    2. Фиксированные позиции — чередуем по командам
    3. F/D — получают конкретную позицию из допустимых в команде, где она свободна
    4. Универсалы — получают конкретную позицию из недостающих в каждой команде
    """
    goalies = [p for p in players if p["is_goalie"]]
    fielders = [p for p in players if not p["is_goalie"]]

    team_a = []
    team_b = []

    # --- Вратари ---
    if len(goalies) >= 2:
        team_a.append(goalies[0])
        team_b.append(goalies[1])
    elif len(goalies) == 1:
        team_a.append(goalies[0])

    # --- Фиксированные позиции ---
    fixed = [p for p in fielders if p["pos"] in FIELD_POSITIONS]
    grouped = [p for p in fielders if p["pos"] in ("F", "D")]
    free = [p for p in fielders if not p["pos"]]

    for pos in FIELD_POSITIONS:
        pos_players = [p for p in fixed if p["pos"] == pos]
        for i, p in enumerate(pos_players):
            if i % 2 == 0:
                team_a.append(p)
            else:
                team_b.append(p)

    # --- Игроки с группой позиций (F/D) ---
    def assigned(team):
        return {p["pos"] for p in team if p["pos"] and p["pos"] != "G"}

    def fielders_count(team):
        return sum(1 for p in team if not p["is_goalie"])

    for player in grouped:
        allowed = allowed_positions(player)
        missing_a = [pos for pos in allowed if pos not in assigned(team_a)]
        missing_b = [pos for pos in allowed if pos not in assigned(team_b)]

        if missing_a and missing_b:
            target_a = fielders_count(team_a) <= fielders_count(team_b)
        elif missing_a:
            target_a = True
        elif missing_b:
            target_a = False
        else:
            target_a = fielders_count(team_a) <= fielders_count(team_b)

        team = team_a if target_a else team_b
        missing = missing_a if target_a else missing_b

        if missing:
            player["pos"] = missing[0]
        else:
            counts = {pos: sum(1 for p in team if p["pos"] == pos) for pos in allowed}
            player["pos"] = min(allowed, key=lambda pos: counts[pos])
        team.append(player)

    # --- Универсалы с назначением позиций ---
    while free:
        # Находим недостающие позиции в каждой команде
        assigned_a = {p["pos"] for p in team_a if p["pos"] and p["pos"] != "G"}
        assigned_b = {p["pos"] for p in team_b if p["pos"] and p["pos"] != "G"}

        missing_a = [p for p in FIELD_POSITIONS if p not in assigned_a]
        missing_b = [p for p in FIELD_POSITIONS if p not in assigned_b]

        if missing_a and missing_b:
            # Обе команды нуждаются — даём той, у которой больше пропусков
            if len(missing_a) >= len(missing_b):
                player = free.pop(0)
                # Назначаем первую недостающую позицию
                player["pos"] = missing_a.pop(0)
                team_a.append(player)
            else:
                player = free.pop(0)
                player["pos"] = missing_b.pop(0)
                team_b.append(player)

        elif missing_a:
            player = free.pop(0)
            player["pos"] = missing_a.pop(0)
            team_a.append(player)

        elif missing_b:
            player = free.pop(0)
            player["pos"] = missing_b.pop(0)
            team_b.append(player)

        else:
            # Все позиции уже заполнены — по размеру команд
            count_a = len([p for p in team_a if not p["is_goalie"]])
            count_b = len([p for p in team_b if not p["is_goalie"]])
            if count_a <= count_b:
                team_a.append(free.pop(0))
            else:
                team_b.append(free.pop(0))

    return team_a, team_b


def print_teams(team_a: list, team_b: list):
    """Красивый вывод команд."""
    print("\n" + "=" * 55)
    print("🏒 КОМАНДА A")
    print("=" * 55)
    for p in team_a:
        num = str(p["num"])
        pos_str = f"[{p['pos']}]" if p["pos"] else "[?]"
        print(f"  {num}. {p['name']} {pos_str}")

    print("\n" + "=" * 55)
    print("🏒 КОМАНДА B")
    print("=" * 55)
    for p in team_b:
        num = str(p["num"])
        pos_str = f"[{p['pos']}]" if p["pos"] else "[?]"
        print(f"  {num}. {p['name']} {pos_str}")

    print("=" * 55)


def validate(team_a: list, team_b: list):
    """Показывает баланс позиций."""
    def summary(team):
        s = {}
        for p in team:
            pos = p["pos"] or "Неизвестно"
            s[pos] = s.get(pos, 0) + 1
        return s

    pos_a = sum(1 for p in team_a if not p["is_goalie"])
    pos_b = sum(1 for p in team_b if not p["is_goalie"])
    gk_a = sum(1 for p in team_a if p["is_goalie"])
    gk_b = sum(1 for p in team_b if p["is_goalie"])

    print(f"\nБаланс позиций:")
    print(f"  Команда A: {summary(team_a)} | полевых: {pos_a}, вратарей: {gk_a}")
    print(f"  Команда B: {summary(team_b)} | полевых: {pos_b}, вратарей: {gk_b}")


def main():
    if len(sys.argv) > 1:
        filepath = sys.argv[1]
    else:
        script_dir = Path(__file__).parent
        filepath = str(script_dir / "players.txt")

    players = parse_players(filepath)
    if not players:
        print("❌ Не найдено игроков в файле!")
        sys.exit(1)

    goalies = len([p for p in players if p["is_goalie"]])
    fielders = len([p for p in players if not p["is_goalie"]])
    print(f"Найдено игроков: {len(players)} ({goalies} вратарей, {fielders} полевых)")

    team_a, team_b = distribute(players)
    print_teams(team_a, team_b)
    validate(team_a, team_b)


if __name__ == "__main__":
    main()

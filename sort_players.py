#!/usr/bin/env python3
"""
Сортировка хоккейных игроков по командам.

Формат входного файла:
  1 ViErro lw        <- номер имя позиция (опционально)
  11 Голкипер        <- номер 11 или 12 — всегда вратарь
  B/G/В Имя          <- буква — вратарь

Позиции: RW, LW, C, LD, RD, F (любая в нападении), D (любая в защите), G
Цель: две команды ровно по 6 игроков (1 вратарь, 3 нападающих, 2 защитника)

Правила:
- Номера 1-10 — полевые игроки
- Номера 11-12, буква B/G/В — вратари
- Если игроков на позицию больше 2, нижний в списке получает противоположную
  позицию: LD <-> RD, LW <-> RW
- Без позиции — универсал, получает конкретную недостающую позицию
"""

import re
import sys
from pathlib import Path


FIELD_POSITIONS = ["RW", "LW", "C", "LD", "RD"]
FORWARD_POSITIONS = ["RW", "LW", "C"]
DEFENSE_POSITIONS = ["LD", "RD"]
TEAM_FORWARDS = 3
TEAM_DEFENSE = 2
MAX_PER_POSITION = 2
OPPOSITE_POSITIONS = {"RW": "LW", "LW": "RW", "LD": "RD", "RD": "LD"}
DISPLAY_SECTIONS = [["LW", "C", "RW"], ["LD", "RD"], ["G"]]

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


def extract_position_from_parens(text: str) -> str:
    """Позиция из скобок: «(lw)» -> «LW»; прочий текст в скобках игнорируется."""
    for content in re.findall(r"\(([^)]*)\)", text):
        key = content.strip().lower()
        if key in POSITION_SYNONYMS:
            return POSITION_SYNONYMS[key]
    return ""


def strip_parentheses(text: str) -> str:
    return re.sub(r"\([^)]*\)", " ", text)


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
            if re.match(r"^\d{1,2}[-:.]\d{2}$", line):
                continue

            # Маркер вратаря: B, G (латиница) или В (кириллица),
            # пробел после маркера необязателен
            if line[0] in GOALIE_MARKERS:
                rest = strip_parentheses(line[1:]).strip()
                rest_parts = rest.split() if rest else []
                player_name = rest_parts[0] if rest_parts else "Вратарь"
                players.append({
                    "num": line[0],
                    "name": player_name,
                    "pos": "G",
                    "is_goalie": True,
                })
                continue

            # Номер может быть слитно с ником: «4Бэкер ld»,
            # а после номера может стоять точка: «1. Мурашка»
            match = re.match(r"^(\d+)\s*\.?\s*(.*)$", line)
            if not match:
                continue

            player_num = int(match.group(1))
            raw_rest = match.group(2)
            paren_pos = extract_position_from_parens(raw_rest)
            rest = strip_parentheses(raw_rest).strip()
            parts = rest.split() if rest else []

            if player_num in (11, 12):
                player_name = parts[0] if parts else f"Вратарь {player_num}"
                players.append({
                    "num": player_num,
                    "name": player_name,
                    "pos": "G",
                    "is_goalie": True,
                })
            else:
                player_name = parts[0] if parts else "?"
                pos_raw = parts[1].lower() if len(parts) > 1 else ""
                if pos_raw in POSITION_SYNONYMS:
                    player_pos = POSITION_SYNONYMS[pos_raw]
                elif paren_pos:
                    player_pos = paren_pos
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
        return list(FORWARD_POSITIONS)
    if pos == "D":
        return list(DEFENSE_POSITIONS)
    if pos:
        return [pos]
    return list(FIELD_POSITIONS)


def position_category(player: dict):
    """Категория игрока: 'F' (нападение), 'D' (защита) или None (универсал)."""
    allowed = allowed_positions(player)
    if all(pos in FORWARD_POSITIONS for pos in allowed):
        return "F"
    if all(pos in DEFENSE_POSITIONS for pos in allowed):
        return "D"
    return None


def distribute(players: list) -> tuple:
    """
    Распределяет по двум командам с назначением позиций.

    В каждой команде ровно 6 игроков: 1 вратарь, 3 нападающих и 2 защитника.
    Игроки, не поместившиеся в свою позицию, занимают свободное место в команде
    с недобором и получают пометку «позиция не учтена». Лишние игроки не
    попадают в команды (возвращаются третьим элементом).

    Стратегия:
    1. Вратари — по одному в каждую
    2. Фиксированные позиции — чередуем по командам, соблюдая лимиты
    3. F/D — получают конкретную позицию из допустимых в команде, где она свободна
    4. Универсалы — заполняют оставшиеся слоты (3 нападающих + 2 защитника)
    5. Не поместившиеся в позицию — на свободное место с пометкой
    """
    goalies = [p for p in players if p["is_goalie"]]
    fielders = [p for p in players if not p["is_goalie"]]

    team_a = []
    team_b = []
    excluded = []
    unplaced = []

    # --- Вратари ---
    if len(goalies) >= 2:
        team_a.append(goalies[0])
        team_b.append(goalies[1])
        excluded.extend(goalies[2:])
    elif len(goalies) == 1:
        team_a.append(goalies[0])

    # --- Переполнение позиций: нижний в списке получает противоположный край ---
    position_counts = {pos: 0 for pos in FIELD_POSITIONS}
    normalized_fielders = []
    for p in fielders:
        pos = p["pos"]
        if pos in FIELD_POSITIONS:
            if position_counts[pos] < MAX_PER_POSITION:
                position_counts[pos] += 1
                normalized_fielders.append(p)
            elif (pos in OPPOSITE_POSITIONS and
                  position_counts[OPPOSITE_POSITIONS[pos]] < MAX_PER_POSITION):
                opposite = OPPOSITE_POSITIONS[pos]
                p["pos"] = opposite
                position_counts[opposite] += 1
                normalized_fielders.append(p)
            else:
                unplaced.append(p)
        else:
            normalized_fielders.append(p)
    fielders = normalized_fielders

    # --- Фиксированные позиции ---
    fixed = [p for p in fielders if p["pos"] in FIELD_POSITIONS]
    grouped = [p for p in fielders if p["pos"] in ("F", "D")]
    free = [p for p in fielders if not p["pos"]]

    def forward_count(team):
        return sum(1 for p in team if not p["is_goalie"] and p["pos"] in FORWARD_POSITIONS)

    def defense_count(team):
        return sum(1 for p in team if not p["is_goalie"] and p["pos"] in DEFENSE_POSITIONS)

    def fielders_count(team):
        return forward_count(team) + defense_count(team)

    def used_positions(team):
        return {p["pos"] for p in team if not p["is_goalie"] and p["pos"]}

    def category_count(team, category):
        return forward_count(team) if category == "F" else defense_count(team)

    def category_limit(category):
        return TEAM_FORWARDS if category == "F" else TEAM_DEFENSE

    for pos in FIELD_POSITIONS:
        pos_players = [p for p in fixed if p["pos"] == pos]
        for i, p in enumerate(pos_players):
            preferred = team_a if i % 2 == 0 else team_b
            other = team_b if preferred is team_a else team_a
            category = position_category(p)
            limit = category_limit(category)
            if category_count(preferred, category) < limit:
                target = preferred
            elif category_count(other, category) < limit:
                target = other
            else:
                unplaced.append(p)
                continue
            target.append(p)

    # --- Игроки с группой позиций (F/D) ---
    for player in grouped:
        allowed = allowed_positions(player)
        category = position_category(player)
        limit = category_limit(category)
        candidates = [
            team for team in (team_a, team_b)
            if category_count(team, category) < limit
        ]
        if not candidates:
            unplaced.append(player)
            continue

        if len(candidates) == 2:
            free_a = any(pos not in used_positions(team_a) for pos in allowed)
            free_b = any(pos not in used_positions(team_b) for pos in allowed)
            if free_a and not free_b:
                target = team_a
            elif free_b and not free_a:
                target = team_b
            elif fielders_count(team_a) <= fielders_count(team_b):
                target = team_a
            else:
                target = team_b
        else:
            target = candidates[0]

        used = used_positions(target)
        missing = [pos for pos in allowed if pos not in used]
        if missing:
            player["pos"] = missing[0]
        else:
            counts = {pos: sum(1 for p in target if p["pos"] == pos) for pos in allowed}
            player["pos"] = min(allowed, key=lambda pos: counts[pos])
        target.append(player)

    # --- Универсалы: добиваем команды до 3 нападающих + 2 защитника ---
    while free:
        missing_a = (TEAM_FORWARDS - forward_count(team_a)) + (TEAM_DEFENSE - defense_count(team_a))
        missing_b = (TEAM_FORWARDS - forward_count(team_b)) + (TEAM_DEFENSE - defense_count(team_b))

        if missing_a <= 0 and missing_b <= 0:
            excluded.extend(free)
            break

        if missing_a > 0 and missing_b > 0:
            target = team_a if missing_a >= missing_b else team_b
        elif missing_a > 0:
            target = team_a
        else:
            target = team_b

        miss_f = TEAM_FORWARDS - forward_count(target)
        miss_d = TEAM_DEFENSE - defense_count(target)
        candidates = []
        for pos in FIELD_POSITIONS:
            if pos in FORWARD_POSITIONS and miss_f <= 0:
                continue
            if pos in DEFENSE_POSITIONS and miss_d <= 0:
                continue
            candidates.append(pos)

        used = used_positions(target)
        missing_positions = [pos for pos in candidates if pos not in used]
        if missing_positions:
            chosen = missing_positions[0]
        else:
            counts = {pos: sum(1 for p in target if p["pos"] == pos) for pos in candidates}
            chosen = min(candidates, key=lambda pos: counts[pos])

        player = free.pop(0)
        player["pos"] = chosen
        target.append(player)

    # --- Не поместившиеся в позицию: на свободное место с пометкой ---
    for player in unplaced:
        missing_a = (TEAM_FORWARDS - forward_count(team_a)) + (TEAM_DEFENSE - defense_count(team_a))
        missing_b = (TEAM_FORWARDS - forward_count(team_b)) + (TEAM_DEFENSE - defense_count(team_b))

        if missing_a <= 0 and missing_b <= 0:
            excluded.append(player)
            continue

        if missing_a > 0 and missing_b > 0:
            target = team_a if missing_a >= missing_b else team_b
        elif missing_a > 0:
            target = team_a
        else:
            target = team_b

        miss_f = TEAM_FORWARDS - forward_count(target)
        miss_d = TEAM_DEFENSE - defense_count(target)
        candidates = []
        for pos in FIELD_POSITIONS:
            if pos in FORWARD_POSITIONS and miss_f <= 0:
                continue
            if pos in DEFENSE_POSITIONS and miss_d <= 0:
                continue
            candidates.append(pos)

        used = used_positions(target)
        missing_positions = [pos for pos in candidates if pos not in used]
        if missing_positions:
            chosen = missing_positions[0]
        else:
            counts = {pos: sum(1 for p in target if p["pos"] == pos) for pos in candidates}
            chosen = min(candidates, key=lambda pos: counts[pos])

        player["pos"] = chosen
        player["pos_ignored"] = True
        target.append(player)

    return team_a, team_b, excluded


def print_teams(team_a: list, team_b: list):
    """Красивый вывод команд."""
    for title, team in (("🏒 КОМАНДА A", team_a), ("🏒 КОМАНДА B", team_b)):
        print("\n" + "=" * 55)
        print(title)
        print("=" * 55)
        for positions in DISPLAY_SECTIONS:
            players = []
            for pos in positions:
                players.extend(p for p in team if (p["pos"] or "?") == pos)
            for p in players:
                num = str(p["num"])
                pos_str = f"[{p['pos']}]" if p["pos"] else "[?]"
                note = " (позиция не учтена)" if p.get("pos_ignored") else ""
                print(f"  {num}. {p['name']} {pos_str}{note}")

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

    team_a, team_b, excluded = distribute(players)
    print_teams(team_a, team_b)
    validate(team_a, team_b)

    if excluded:
        print("\nНе попали в команды (лимит 6 игроков): " +
              ", ".join(str(p["name"]) for p in excluded))
    if len(team_a) != 6 or len(team_b) != 6:
        print("Внимание: для двух команд по 6 игроков нужно 2 вратаря и 10 полевых.")


if __name__ == "__main__":
    main()

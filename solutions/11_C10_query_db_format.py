"""Fix C10 trou 11 : formater proprement la sortie de query_db.

Avant (bugué) :
    rows = result.fetchall()
    return str(rows)
    # → "[('MARKETING-2025T3', 'Marketing digital — 2025 T3', datetime.date(2025, 7, 13), 0), ...]"
    # L'LLM voit des tuples sans noms de colonnes et des dates en repr.

Après :
    rows = [dict(r._mapping) for r in result.fetchall()]
    if not rows:
        return "Aucun résultat."
    header = " | ".join(rows[0].keys())
    lines = [header, "-" * len(header)]
    for row in rows:
        lines.append(" | ".join(str(v) for v in row.values()))
    return "\\n".join(lines)
"""

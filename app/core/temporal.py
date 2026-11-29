"""Phase 9: temporal awareness.

Cases pre-dating 1 July 2024 live under IPC/CrPC/Evidence Act; later ones
under BNS/BNSS/BSA. Advice prompts carry the correct statute set for the
case vintage and are told never to mix the two.
"""
STATUTE_SETS = {
    "post_bns": {
        "penal": "Bharatiya Nyaya Sanhita, 2023",
        "procedure": "Bharatiya Nagarik Suraksha Sanhita, 2023",
        "evidence": "Bharatiya Sakshya Adhiniyam, 2023",
    },
    "pre_bns": {
        "penal": "Indian Penal Code, 1860",
        "procedure": "Code of Criminal Procedure, 1973",
        "evidence": "Indian Evidence Act, 1872",
    },
}


def statute_set(vintage: str) -> dict:
    return STATUTE_SETS.get(vintage, STATUTE_SETS["post_bns"])


def statute_prompt_line(vintage: str) -> str:
    s = statute_set(vintage)
    return ("Temporal rule: this case's vintage is {}. Use {} for offences, "
            "{} for procedure, and {} for evidence. Never mix pre-2024 and "
            "post-2024 statute names.").format(
        vintage or "unknown", s["penal"], s["procedure"], s["evidence"])

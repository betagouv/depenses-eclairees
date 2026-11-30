"""Canonicalisation du nom d'organisme (dédoublonnage libellés site)."""

from __future__ import annotations

import re

_SPACE = re.compile(r"\s+")

# Suffixe / direction locale : on garde l'entête à gauche de ces marqueurs.
_BRANCH_MARKERS = re.compile(
    r"\s+(?:"
    r"DIR(?:\s+REG|\s+INTER|\s+INT)?"
    r"|DSI"
    r"|DIRECTION(?:\s+GENERALE)?"
    r"|DELEGATION"
    r"|DGA"
    r"|DRH"
    r"|DRAS"
    r"|ZAC"
    r"|UNET"
    r")\b",
    re.I,
)
_BRANCH_TAIL = re.compile(
    r"(?:\s*-\s*|\s+)(?:COPI(?:EURS?)?|AG(?:ENCE)?\s+[A-Z]{1,3}\b|BP\s+\d+).*$",
    re.I,
)

# (regex sur libellé casefold, libellé canonique affiché) — ancré en tête.
_HEAD_CANON: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"^(?:agence\s+)?france\s+travail\b"), "FRANCE TRAVAIL"),
    (re.compile(r"^pole\s+emploi\b"), "FRANCE TRAVAIL"),
    (re.compile(r"^agirc\s*[-–—]?\s*arrco\b"), "AGIRC-ARRCO"),
    (re.compile(r"^federation\s+agirc\s*[-–—]?\s*arrco\b"), "AGIRC-ARRCO"),
    (re.compile(r"^cicas\s+agirc\s*[-–—]?\s*arrco\b"), "AGIRC-ARRCO"),
    (re.compile(r"^meteo\s*[-–—]?\s*france\b"), "METEO FRANCE"),
    (re.compile(r"^expertise\s+france\b"), "EXPERTISE FRANCE"),
    (re.compile(r"^(?:office\s+national\s+des\s+forets|onf)\b"), "OFFICE NATIONAL DES FORETS"),
    (
        re.compile(r"^(?:ofb|office\s+francais\s+de\s+la\s+biodiversite)\b"),
        "OFFICE FRANCAIS DE LA BIODIVERSITE",
    ),
    (re.compile(r"^opco\s+ep\b"), "OPCO EP"),
    (re.compile(r"^acoss\b"), "ACOSS"),
    (re.compile(r"^msa\b"), "MSA"),
    (re.compile(r"^inserm\b"), "INSERM"),
    (re.compile(r"^cea\b"), "CEA"),
    (re.compile(r"^insee\b"), "INSEE"),
    (re.compile(r"^ifremer\b"), "IFREMER"),
    (re.compile(r"^ademe\b"), "ADEME"),
    (re.compile(r"^inrap\b"), "INRAP"),
    (re.compile(r"^epnak\b"), "EPNAK"),
    (re.compile(r"^(?:ugap\s*[-–—]?\s*)?cnrs\b"), "CNRS"),
)

# Présence dans le libellé (préfixes DT/DR, code interne, etc.).
_SUBSTR_CANON: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bfrance\s+travail\b"), "FRANCE TRAVAIL"),
    (re.compile(r"\bpole\s+emploi\b"), "FRANCE TRAVAIL"),
    (re.compile(r"\bagirc\s*[-–—]?\s*arrco\b"), "AGIRC-ARRCO"),
    (re.compile(r"\bmeteo\s*[-–—]?\s*france\b"), "METEO FRANCE"),
    (re.compile(r"\bcentre\s+meteo(?:rologique)?\b"), "METEO FRANCE"),
    (re.compile(r"\bexpertise\s+france\b"), "EXPERTISE FRANCE"),
    (re.compile(r"\boffice\s+national\s+des\s+forets\b"), "OFFICE NATIONAL DES FORETS"),
    (re.compile(r"\bonf\b"), "OFFICE NATIONAL DES FORETS"),
    (re.compile(r"\boffice\s+francais\s+de\s+la\s+biodiversite\b"), "OFFICE FRANCAIS DE LA BIODIVERSITE"),
    (re.compile(r"\bopco\s+ep\b"), "OPCO EP"),
    (re.compile(r"\bacoss\b"), "ACOSS"),
    (re.compile(r"\bcaisse\s+regionale\s+msa\b"), "MSA"),
    (re.compile(r"\bmsa\b"), "MSA"),
    (re.compile(r"\binrap\b"), "INRAP"),
    (re.compile(r"\bepnak\b"), "EPNAK"),
    (re.compile(r"\bepide\b"), "EPIDE"),
    (re.compile(r"\bigesa\b"), "IGESA"),
    (re.compile(r"\bademe\b"), "ADEME"),
    (re.compile(r"\binsee\b"), "INSEE"),
    (re.compile(r"\bifremer\b"), "IFREMER"),
    (re.compile(r"\banses\b"), "ANSES"),
    (re.compile(r"\binserm\b"), "INSERM"),
    (re.compile(r"\binria\b"), "INRIA"),
    (re.compile(r"\binrae\b"), "INRAE"),
    (re.compile(r"\bcnes\b"), "CNES"),
    (re.compile(r"\bcnsa\b"), "CNSA"),
    (re.compile(r"\bcea\b"), "CEA"),
    (re.compile(r"\bofii\b"), "OFII"),
    (re.compile(r"\bvnf\b"), "VOIES NAVIGABLES DE FRANCE"),
    (re.compile(r"\bvoies\s+navigables\s+de\s+france\b"), "VOIES NAVIGABLES DE FRANCE"),
    (re.compile(r"\bcnrs\b"), "CNRS"),
)

_OFB_HINT = re.compile(
    r"\b(?:ofb(?:_\w+|\b)|agence\s+francaise(?:\s+de\s+la)?\s+biodiversite)\b",
    re.I,
)
_OFII_HINT = re.compile(r"\bofii\b|immigr", re.I)
_BIODIV_OFFICE = re.compile(r"office\s+francais.*biodivers", re.I)


def _casefold_label(text: str) -> str:
    from invoice_sampling.text import strip_accents

    return strip_accents(text.casefold())


def _match_ofb(cf: str) -> bool:
    if _OFII_HINT.search(cf) and not _OFB_HINT.search(cf):
        return False
    if _OFB_HINT.search(cf):
        return True
    return bool(_BIODIV_OFFICE.search(cf))


def _truncate_at_branch_markers(nom: str) -> str:
    m = _BRANCH_MARKERS.search(nom)
    if m:
        return nom[: m.start()].strip(" -–—,")
    m = _BRANCH_TAIL.search(nom)
    if m:
        return nom[: m.start()].strip(" -–—,")
    if " - " in nom:
        left, right = nom.split(" - ", 1)
        right_cf = _casefold_label(right)
        if any(
            token in right_cf
            for token in (
                "copi",
                "copieur",
                "dir ",
                "dsi",
                "direction",
                "agence r",
                "agence m",
                "unet",
                "zac ",
                "dras",
                "delegation",
            )
        ):
            return left.strip()
    return nom


def canonical_organisme_nom(nom: str) -> str:
    """Libellé d'organisme regroupable (sans direction locale / contact / COPI)."""
    if not nom or not str(nom).strip():
        return ""
    work = _SPACE.sub(" ", str(nom).strip())
    cf = _casefold_label(work)
    if _match_ofb(cf):
        return "OFFICE FRANCAIS DE LA BIODIVERSITE"
    for pattern, display in _HEAD_CANON:
        if pattern.search(cf):
            return display
    for pattern, display in _SUBSTR_CANON:
        if pattern.search(cf):
            return display
    work = _truncate_at_branch_markers(work)
    work = _SPACE.sub(" ", work).strip()
    return work if work else nom.strip()

# rag_search (v1)

Package autonome pour ingérer des documents (`pdf`, `docx`, `pptx`, et formats historiques `doc`, `ppt`, `pps`, `dot`, `pot`), produire du markdown, puis un résumé et des mots-clés via Albert (`openweight-medium`).

Ne dépend pas de `docia` ni de Django.

### Formats historiques Word / PowerPoint (sans LibreOffice)

Les binaires OLE (`.doc`, `.ppt`, etc.) sont lus en **Python pur** via [`sharepoint-to-text`](https://github.com/thoniorf/sharepoint-to-text) : pas de binaire système, pas de Java/Tika. La qualité dépend du fichier (macros, mises en page complexes) ; les slides `.ppt` sont découpées quand le parseur le permet.

Si l’extraction échoue : convertir une fois en `.docx`/`.pptx` sur une machine qui a Office, ou garder LibreOffice en dernier recours hors de ce package.

## Prérequis

- Python 3.13+
- Clés Albert (`ALBERT_API_KEY`, `ALBERT_BASE_URL` dans le `.env` à la racine du dépôt) — le **PDF** passe par l’OCR Albert `openweight-ocr` (LightOnOCR) : chaque page est rendue en JPEG puis envoyée à l’API (jusqu’à **20** requêtes en parallèle).

## Installation

Le **répertoire projet** est `depenses-eclairees/rag_search/` (celui qui contient `pyproject.toml` et `README.md`).  
Ne pas se placer dans `rag_search/rag_search/` (code du package Python seulement) : `pip` échouera alors avec *no pyproject.toml found*.

Depuis la racine du dépôt :

```bash
cd depenses-eclairees
python -m venv .venv   # ou rag_search/.venv
source .venv/bin/activate
pip install -e "./rag_search[dev]"
```

Ou depuis le répertoire projet :

```bash
cd depenses-eclairees/rag_search
./install.sh
# équivalent : pip install -e ".[dev]"
```

Variables d’environnement (ou fichier `.env` à la racine du dépôt `depenses-eclairees`) :

- `ALBERT_API_KEY`
- `ALBERT_BASE_URL` (ex. `https://albert.api.etalab.gouv.fr/v1`)

## Usage

Placer des fichiers dans `data/inbox/` (dossiers créés à la volée), puis :

```bash
cd depenses-eclairees/rag_search
python -m rag_search --input data/inbox --markdown data/markdown --meta data/meta
```

Options : `--model`, `--force` (refait LLM + JSON + embeddings), `--reconvert` (refait aussi OCR/conversion), `--timeout`.

### Bibliothèque

```python
from pathlib import Path
from rag_search import process_file, process_folder

process_file(
    Path("data/inbox/rapport.pdf"),
    markdown_dir=Path("data/markdown"),
    meta_dir=Path("data/meta"),
)
```

### Sortie JSON (`data/meta/<stem>.json`)

- `source`, `markdown` (chemin du `.md`), `model`, `title`, `suggested_filename`, `summary`, `keywords` (liste)

Le markdown complet est dans `data/markdown/<stem>.md` (prévu pour la recherche plein texte en v2).

## Interface Streamlit (v2 / v3)

```bash
cd depenses-eclairees/rag_search
pip install -e ".[dev,ui]"
streamlit run app.py
```

- Onglet **Déposer** : glisser-déposer **plusieurs** PDF/DOCX/PPTX (`accept_multiple_files`), puis *Indexer tout*.
- Onglet **Rechercher** :
  - **Lexical** : mots-clés + résumé (v2)
  - **Sémantique** : cosinus sur `openweight-embeddings` (texte indexé = `titre` + `summary`)
  - **Hybride** : combinaison des deux (réglage du poids sémantique)

Documents indexés avant v3 : bouton *Calculer les embeddings manquants* dans l’UI, ou relancer l’ingest avec `--force`.

CLI : par défaut les embeddings sont calculés ; `--no-embed` pour les désactiver.
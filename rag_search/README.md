# rag_search (v1)

Package autonome pour ingérer des documents (`pdf`, `docx`, `pptx`), produire du markdown, puis un résumé et des mots-clés via Albert (`openweight-medium`).

Ne dépend pas de `docia` ni de Django.

## Prérequis

- Python 3.13+
- [Tesseract](https://github.com/tesseract-ocr/tesseract) avec la langue `fra` (PDF uniquement, OCR systématique page par page)

```bash
brew install tesseract tesseract-lang
```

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

Options : `--model`, `--force` (réécrit markdown et JSON).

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

- `source`, `markdown` (chemin du `.md`), `model`, `summary`, `keywords` (liste)

Le markdown complet est dans `data/markdown/<stem>.md` (prévu pour la recherche plein texte en v2).

## Interface Streamlit (v2)

```bash
cd depenses-eclairees/rag_search
pip install -e ".[dev,ui]"
streamlit run app.py
```

- Onglet **Déposer** : upload PDF/DOCX/PPTX → pipeline v1 (fichiers dans `data/inbox/`).
- Onglet **Rechercher** : requête sur les mots-clés indexés et le texte des résumés, classement par score (TOP N).

Recherche plein texte sur le markdown : prévu en extension ; v3 ajoutera la recherche vectorielle (embeddings du résumé).
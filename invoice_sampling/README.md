# invoice_sampling — ingestion et classification site de livraison

Package autonome pour :

1. filtrer un export factures (CSV ou parquet) ;
2. produire `postes.parquet` sous `runs/datasets/<jeu>/` ;
3. normaliser le libellé de site, classer le **type d'entité publique** (regex) ;
4. générer un rapport bilan et pousser vers **Grist DATA360** (optionnel).

Les jeux de factures et `.env` ne sont **pas** versionnés (données sensibles).

## Prérequis

- Python **≥ 3.11**
- À la racine du dépôt : `pip install -e invoice_sampling/`

## Configuration

| Élément | Où |
|--------|-----|
| Données d'entrée | Copier localement `runs/datasets/` (et les CSV sources si `filtre.filter.json` pointe hors repo) |
| Entrée explore par défaut | Variable `INVOICE_SAMPLE_INPUT` (chemin vers un parquet filtré), sinon `runs/explore/filtre.parquet` |
| Export Grist | `.env` à la racine : `GRIST_DOCS_DATA360`, `GRIST_API_KEY` |

## Chaîne type

### 1. Nouveau jeu : CSV → postes

```bash
python -m invoice_sampling.scripts.run_dataset \
  --input /chemin/vers/export.csv \
  --name mon_jeu_20261130
```

Sortie : `runs/datasets/mon_jeu_20261130/postes.parquet` (et artefacts d'exploration).

Alternative sur un parquet déjà filtré :

```bash
export INVOICE_SAMPLE_INPUT=/chemin/vers/filtre.parquet
invoice-sample-explore --out runs/datasets/mon_jeu_20261130
```

### 2. Rapport entité publique (local)

```bash
invoice-sample-analyze-entite-publique --root runs/datasets
```

Les CSV / parquet de sortie vont dans `report/analyze_entite_publique/` (gitignorés).

Depuis la racine du repo, on peut aussi lancer :

```bash
python report/analyze_entite_publique/run.py --root runs/datasets
```

### 3. Export ou patch Grist

Dry-run :

```bash
invoice-sample-export-entite-publique-grist \
  --load-dotenv --root runs/datasets --recompute-entite --dry-run
```

Patch type + site normalisé sur lignes existantes :

```bash
invoice-sample-export-entite-publique-grist \
  --load-dotenv --root runs/datasets --patch-sites-only
```

Patch **type** seul :

```bash
invoice-sample-export-entite-publique-grist \
  --load-dotenv --root runs/datasets --patch-type-only
```

## Utilitaires (itération regex / qualité)

```bash
python -m invoice_sampling.scripts.mine_mots_cles_site --root runs/datasets
python -m invoice_sampling.scripts.mine_sans_type --root runs/datasets
python -m invoice_sampling.scripts.analyze_sans_entite
python -m invoice_sampling.scripts.analyze_site_dedup
```

Référence d'harmonisation des libellés organisme : `invoice_sampling/data/organisme_display_by_key.json`.

## Tests

```bash
pytest tests/invoice_sampling/ -q
```

Le test corpus regex sur parquet (`test_entite_publique_types_regex`) ne s'exécute que si `report/analyze_entite_publique/factures_entite_publique.parquet` existe en local.

## Commandes secondaires (échantillonnage TF-IDF)

`invoice-sample-draw`, `invoice-sample-synthese-excel` — liées à l'exploration historique, pas requises pour la seule classification site.
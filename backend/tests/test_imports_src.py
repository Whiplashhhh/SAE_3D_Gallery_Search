"""Les modules de src/ s'importent entre eux sans le préfixe « src. ».

L'API est lancée depuis backend/ (« src.config » y existe), mais l'indexeur et
les scripts ne mettent que backend/src/ sur le chemin d'import : un module de
src/ importé avec « src. » y lève ModuleNotFoundError. pytest ajoute les deux
chemins, si bien qu'un tel import passerait inaperçu sans ce test.
"""

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"


def _imports_prefixes_src(fichier: Path) -> list[str]:
    arbre = ast.parse(fichier.read_text(encoding="utf-8"))
    fautifs = []
    for noeud in ast.walk(arbre):
        if isinstance(noeud, ast.ImportFrom) and noeud.level == 0 and noeud.module:
            noms = [noeud.module]
        elif isinstance(noeud, ast.Import):
            noms = [alias.name for alias in noeud.names]
        else:
            continue
        fautifs += [f"{fichier.relative_to(SRC)}:{noeud.lineno} {nom}"
                    for nom in noms if nom == "src" or nom.startswith("src.")]
    return fautifs


def test_aucun_module_de_src_n_importe_avec_le_prefixe_src():
    fautifs = [ligne for fichier in sorted(SRC.rglob("*.py"))
               for ligne in _imports_prefixes_src(fichier)]

    assert fautifs == []

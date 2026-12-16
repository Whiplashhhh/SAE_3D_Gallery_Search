"""
@author : WV

Contrats d'échange entre les lots du projet

Les lots ne partagent aucun code métier : ils communiquent uniquement par des
fichiers JSON, décrits et validés ici

manifeste_rendu.json   Lot A -> Lot B    ManifesteRendu
fiche_modele.json      Lot B -> Lot C    FicheModele
indexation.jsonl       les trois lots    EntreeJournal
.imports/<lot>.json    les trois lots    avancement d'un import (suivi_importation)

Tout s'importe depuis ce paquet, jamais depuis les modules internes, ex :

    from contrats import FicheModele, charger_manifeste, ecrire_json
"""

from contrats.common import (
    CheminRelatif,
    CodeEvenement,
    IdModele,
    MotCle,
    NomVue,
    Sha256,
    TexteNonVide,
)
from contrats.fiche import (
    DescriptionVue,
    DureeMs,
    Embedding,
    EtatModele,
    FicheModele,
)
from contrats.io import (
    ContratInvalide,
    charger,
    charger_fiche,
    charger_manifeste,
    deja_traite,
    ecrire_json,
)
from contrats.journal import EntreeJournal, Lot, Niveau, journaliser, lire_journal
from contrats.manifeste import ManifesteRendu, Vue
from contrats.suivi_importation import (
    charger_sources_importees,
    dossier_modeles_depuis_chemin,
    mettre_a_jour_etape,
)

VERSION_CONTRATS = "1.0"
"""Version des contrats. Doit correspondre au champ "version" des fichiers JSON.
A incrementer si un changement casse la compatibilité avec les fichiers déjà
produits."""

__all__ = [
    "VERSION_CONTRATS",
    "CheminRelatif",
    "CodeEvenement",
    "ContratInvalide",
    "DescriptionVue",
    "DureeMs",
    "Embedding",
    "EntreeJournal",
    "EtatModele",
    "FicheModele",
    "IdModele",
    "Lot",
    "ManifesteRendu",
    "MotCle",
    "Niveau",
    "NomVue",
    "Sha256",
    "TexteNonVide",
    "Vue",
    "charger",
    "charger_fiche",
    "charger_manifeste",
    "charger_sources_importees",
    "deja_traite",
    "dossier_modeles_depuis_chemin",
    "ecrire_json",
    "journaliser",
    "lire_journal",
    "mettre_a_jour_etape",
]
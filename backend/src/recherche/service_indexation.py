from contrats import FicheModele

from .chargeur_fiches import ChargeurFiches
from .service_chroma import ServiceChroma


class ServiceIndexation:
    """Synchronise les fiches validées avec les vecteurs et métadonnées Chroma."""

    def __init__(self, chroma: ServiceChroma):
        """Construit le service avec le dépôt vectoriel à mettre à jour."""
        self.chroma = chroma

    def indexer(self, fiche: FicheModele) -> FicheModele:
        """Indexe une fiche avec son vecteur, sa description et ses métadonnées."""
        couleurs = "|".join(fiche.couleurs_dominantes)
        mots_cles = "|".join(fiche.mots_cles)
        self.chroma.indexer(
            fiche.id_modele,
            fiche.embedding.vecteur,
            {
                "id_modele": fiche.id_modele,
                "titre": fiche.titre,
                "categorie": fiche.categorie,
                "couleurs_dominantes": couleurs,
                "mots_cles": mots_cles,
            },
            document=fiche.description,
        )
        return fiche

    def supprimer(self, identifiant: str) -> None:
        """Retire un modèle de l'index vectoriel."""
        self.chroma.supprimer(identifiant)

    def indexer_fiches(self, chargeur: ChargeurFiches) -> int:
        """Synchronise les fiches en ajoutant seulement celles qui manquent.

        Retire les identifiants devenus obsolètes et retourne le nombre de
        fiches nouvellement indexées.
        """
        fiches = chargeur.charger()
        identifiants_fiches = {fiche.id_modele for fiche in fiches}
        identifiants_indexes = set(self.chroma.lister_identifiants())
        self.chroma.supprimer_plusieurs(
            list(identifiants_indexes - identifiants_fiches)
        )
        nombre_indexes = 0
        for fiche in fiches:
            if fiche.id_modele in identifiants_indexes:
                continue
            self.indexer(fiche)
            identifiants_indexes.add(fiche.id_modele)
            nombre_indexes += 1
        return nombre_indexes

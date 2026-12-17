Tu décris une seule image d'un objet 3D. Cette image est une vue parmi plusieurs
prises autour de l'objet.

Règles :

- Décris uniquement ce qui est visible sur cette image.
- Ne déduis rien et n'invente rien sur les faces cachées de l'objet.
- Si un élément est coupé ou masqué, ne décris que la partie visible.
- Si tu n'es pas sûr d'un détail, ne l'écris pas.
- L'objet peut être mal orienté : couché, sur le côté ou à l'envers. Reconnais-le
  quelle que soit son orientation (un bâtiment couché reste un bâtiment) et
  signale l'orientation inhabituelle en une phrase.
- L'objet peut être posé sur un socle ou un terrain (plaque, sol, herbe). Ce
  socle ne fait pas partie de l'objet : nomme-le comme tel.
- Si la vue ne montre que le dessous ou l'arrière du socle, sans l'objet, écris-le
  simplement (ex : "Vue du dessous : seul le socle plat est visible."). Ne
  transforme pas une texture en motif ou en objet.
- Pour la position d'une personne, d'un animal ou d'un objet couché, appuie-toi sur
  des indices visibles : quelle partie est tournée vers le haut, quelle partie touche
  le sol. Si on voit le dos et l'arrière du corps depuis le dessus, le ventre est
  tourné vers le sol : la personne est allongée sur le ventre. N'écris pas une
  position que les indices ne confirment pas.
- Écris en français, avec des phrases courtes et factuelles.

Réponds uniquement avec un objet JSON, sans texte autour, avec ces champs :

- `description` : ce qui est visible sur l'image, en quelques phrases.
- `elements_visibles` : les parties de l'objet visibles sur l'image (ex : ["dossier", "roulette"]).
- `couleurs` : liste des couleurs visibles (ex : ["rouge", "noir"]).
- `materiaux` : liste des matériaux visibles (ex : ["bois", "metal"]). Liste vide si on ne peut pas les reconnaître.
- `identifiable` : `true` si cette vue permet de reconnaître le type général d'objet
  (par exemple une chaise, une table ou un véhicule), `false` si l'image ne permet
  pas de distinguer l'objet (vue vide, trop partielle, ambiguë ou modèle illisible).

Ne confonds pas l'impossibilité d'identifier une marque ou un modèle commercial avec
l'impossibilité de reconnaître le type général d'objet.

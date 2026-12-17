import asyncio

import httpx
import pytest

from src.ollama.client import (
    AsyncClientOllama,
    ClientOllama,
    OllamaErreur,
    ReponseVide,
)


def test_embed_repond_avec_vecteur_valide():
    def gestionnaire(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/embed"
        return httpx.Response(200, json={"embeddings": [[0.1, 0.2, 0.3]]})

    client = ClientOllama(
        "http://localhost:11434",
        "embeddinggemma",
        timeout_s=1,
        tentatives=2,
        http_client=httpx.Client(transport=httpx.MockTransport(gestionnaire)),
    )
    assert client.embed("bonjour") == [0.1, 0.2, 0.3]
    client._client.close()


def test_embed_relance_en_cas_de_json_invalide():
    appels = {"count": 0}

    def gestionnaire(request: httpx.Request) -> httpx.Response:
        appels["count"] += 1
        if appels["count"] == 1:
            return httpx.Response(200, content=b"{not-json")
        return httpx.Response(200, json={"embeddings": [[0.5, 0.6, 0.7]]})

    client = ClientOllama(
        "http://localhost:11434",
        "embeddinggemma",
        timeout_s=1,
        tentatives=2,
        http_client=httpx.Client(transport=httpx.MockTransport(gestionnaire)),
    )
    assert client.embed("bonjour") == [0.5, 0.6, 0.7]
    client._client.close()


def client_chat(gestionnaire):
    return ClientOllama(
        "http://localhost:11434",
        "embeddinggemma",
        timeout_s=1,
        tentatives=1,
        http_client=httpx.Client(transport=httpx.MockTransport(gestionnaire)),
    )


def test_chat_envoie_le_schema_et_les_images_dans_le_dernier_message():
    import base64
    import json

    def gestionnaire(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        assert request.url.path == "/api/chat"
        assert body["model"] == "llama3.1"
        assert body["format"]["properties"]["reponse"]["type"] == "string"
        # Ollama attend les images en base64 dans le message, pas à la racine
        assert "images" not in body
        assert "images" not in body["messages"][0]
        assert body["messages"][-1]["images"] == [
            base64.b64encode(b"png").decode("ascii")
        ]
        return httpx.Response(
            200, json={"message": {"role": "assistant", "content": "ok"}}
        )

    client = client_chat(gestionnaire)
    messages = [
        {"role": "system", "content": "consignes"},
        {"role": "user", "content": "bonjour"},
    ]
    texte = client.chat(
        "llama3.1",
        messages,
        schema={"type": "object", "properties": {"reponse": {"type": "string"}}},
        images=[b"png"],
    )
    # chat() renvoie le texte de la réponse (D28)
    assert texte == "ok"
    # La liste reçue n'est pas modifiée
    assert "images" not in messages[-1]
    client._client.close()


def test_chat_sans_image_n_ajoute_pas_de_cle_images():
    import json

    def gestionnaire(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        assert all("images" not in message for message in body["messages"])
        return httpx.Response(200, json={"message": {"content": "ok"}})

    client = client_chat(gestionnaire)
    assert client.chat("llama3.1", [{"role": "user", "content": "bonjour"}]) == "ok"
    client._client.close()


@pytest.mark.parametrize(
    "reponse",
    [{}, {"message": {}}, {"message": {"content": ""}}, {"message": {"content": "  "}}],
)
def test_chat_reponse_sans_texte_leve_exception_metier(reponse):
    client = client_chat(lambda request: httpx.Response(200, json=reponse))
    with pytest.raises(OllamaErreur):
        client.chat("llama3.1", [{"role": "user", "content": "bonjour"}])
    client._client.close()


def test_embed_epuise_les_tentatives_et_leve_exception_metier():
    appels = {"count": 0}

    def gestionnaire(request: httpx.Request) -> httpx.Response:
        appels["count"] += 1
        raise httpx.ReadTimeout("timeout")

    client = ClientOllama(
        "http://localhost:11434",
        "embeddinggemma",
        timeout_s=1,
        tentatives=3,
        http_client=httpx.Client(transport=httpx.MockTransport(gestionnaire)),
    )
    with pytest.raises(OllamaErreur):
        client.embed("bonjour")
    assert appels["count"] == 3
    client._client.close()


def test_chat_avec_statistiques_retourne_les_compteurs_ollama():
    def gestionnaire(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {"content": "réponse"},
                "prompt_eval_count": 12,
                "eval_count": 7,
            },
        )

    client = client_chat(gestionnaire)
    texte, statistiques = client.chat_avec_statistiques(
        "llama3.1",
        [{"role": "user", "content": "bonjour"}],
    )
    assert texte == "réponse"
    assert statistiques.entree == 12
    assert statistiques.sortie == 7
    assert statistiques.total == 19
    client._client.close()


def test_embed_avec_statistiques_retourne_les_compteurs_ollama():
    def gestionnaire(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"embeddings": [[0.1, 0.2]], "prompt_eval_count": 4},
        )

    client = client_chat(gestionnaire)
    vecteur, statistiques = client.embed_avec_statistiques("chaise")
    assert vecteur == [0.1, 0.2]
    assert statistiques.entree == 4
    assert statistiques.sortie == 0
    assert statistiques.total == 4
    client._client.close()
def test_chat_reponse_vide_donne_la_raison_d_arret():
    # Cas réel : un modèle qui réfléchit épuise le contexte avant d'écrire sa réponse
    reponse = {"message": {"content": "", "thinking": "..."}, "done_reason": "length"}
    client = client_chat(lambda request: httpx.Response(200, json=reponse))
    with pytest.raises(ReponseVide, match="length"):
        client.chat("qwen3-vl:8b", [{"role": "user", "content": "bonjour"}])
    client._client.close()


def test_chat_desactive_la_reflexion_du_modele():
    import json

    recus = []

    def gestionnaire(request: httpx.Request) -> httpx.Response:
        recus.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"message": {"content": "ok"}})

    client = client_chat(gestionnaire)
    client.chat("gemma4:26b", [{"role": "user", "content": "bonjour"}])
    client.chat_avec_statistiques("gemma4:26b", [{"role": "user", "content": "bonjour"}])

    # La réflexion coûte 5 à 8 fois plus de temps sans meilleure fiche (comparatif-modeles.md)
    assert [corps["think"] for corps in recus] == [False, False]
    client._client.close()


def test_chat_envoie_num_ctx_quand_il_est_configure():
    import json

    recus = []

    def gestionnaire(request: httpx.Request) -> httpx.Response:
        recus.append(json.loads(request.content.decode("utf-8")))
        return httpx.Response(200, json={"message": {"content": "ok"}})

    avec = ClientOllama(
        "http://localhost:11434", "embeddinggemma", num_ctx=8192,
        http_client=httpx.Client(transport=httpx.MockTransport(gestionnaire)),
    )
    avec.chat("llama3.1", [{"role": "user", "content": "bonjour"}])
    sans = client_chat(gestionnaire)
    sans.chat("llama3.1", [{"role": "user", "content": "bonjour"}])

    assert recus[0]["options"] == {"num_ctx": 8192}
    # Sans réglage, le serveur garde sa taille de contexte par défaut
    assert "options" not in recus[1]
    avec._client.close()
    sans._client.close()


def test_client_asynchrone_limite_les_requetes_simultanees():
    class TransportLent(httpx.AsyncBaseTransport):
        appels_actifs = 0
        maximum_appels_actifs = 0

        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            self.appels_actifs += 1
            self.maximum_appels_actifs = max(
                self.maximum_appels_actifs, self.appels_actifs
            )
            await asyncio.sleep(0.01)
            self.appels_actifs -= 1
            return httpx.Response(200, json={"message": {"content": "ok"}})

    transport = TransportLent()
    client = AsyncClientOllama(
        "http://localhost:11434",
        "embeddinggemma",
        http_client=httpx.AsyncClient(transport=transport),
        max_concurrence=2,
    )

    async def lancer_requetes():
        async with client:
            await asyncio.gather(
                *(
                    client.chat("llama3.1", [{"role": "user", "content": "bonjour"}])
                    for _ in range(5)
                )
            )

    asyncio.run(lancer_requetes())

    assert transport.maximum_appels_actifs == 2


def test_client_asynchrone_envoie_images_et_retourne_embeddings():
    import base64
    import json

    requetes = []

    class TransportTest(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            corps = json.loads(request.content.decode("utf-8"))
            requetes.append((request.url.path, corps))
            if request.url.path == "/api/chat":
                return httpx.Response(
                    200,
                    json={
                        "message": {"content": "réponse"},
                        "prompt_eval_count": 8,
                        "eval_count": 4,
                    },
                )
            return httpx.Response(
                200, json={"embeddings": [[0.1, 0.2]], "prompt_eval_count": 3}
            )

    client = AsyncClientOllama(
        "http://localhost:11434",
        "embeddinggemma",
        http_client=httpx.AsyncClient(transport=TransportTest()),
    )

    async def appeler():
        async with client:
            texte, tokens_chat = await client.chat_avec_statistiques(
                "qwen3-vl",
                [{"role": "user", "content": "Décris."}],
                schema={"type": "object"},
                images=[b"png"],
            )
            vecteur, tokens_embedding = await client.embed_avec_statistiques("chaise")
        return texte, tokens_chat, vecteur, tokens_embedding

    texte, tokens_chat, vecteur, tokens_embedding = asyncio.run(appeler())

    assert texte == "réponse"
    assert tokens_chat.total == 12
    assert vecteur == [0.1, 0.2]
    assert tokens_embedding.total == 3
    corps_chat = requetes[0][1]
    assert requetes[0][0] == "/api/chat"
    assert corps_chat["format"] == {"type": "object"}
    assert corps_chat["messages"][-1]["images"] == [base64.b64encode(b"png").decode()]
    # L'indexation passe par ce client : la réflexion doit y être coupée aussi
    assert corps_chat["think"] is False
    assert requetes[1][0] == "/api/embed"

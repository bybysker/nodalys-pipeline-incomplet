"""Fix C10 trou 10 : ajouter un docstring à query_db.

Sans docstring, langchain_core.tools.@tool lève :
    ValueError: Function must have a docstring if description not provided.

Diff appliqué à assistant/tools.py :
"""

# @tool
# def query_db(query_name: str) -> str:
#     """Exécute une requête SQL prédéfinie depuis queries/ et renvoie le résultat.
#
#     Le paramètre ``query_name`` est le nom du fichier sans extension, par
#     exemple ``top_formations`` ou ``contrats_actifs``.
#     """

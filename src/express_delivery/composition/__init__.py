"""Composition roots partagées : seuls modules, avec `api/app.py` et `main.py`, qui choisissent
les implémentations concrètes (infrastructure/). Les couches `ml/`, `services/` et `domain/`
ne dépendent que des abstractions (principe d'inversion des dépendances).
"""

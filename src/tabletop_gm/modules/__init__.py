"""Gameplay feature modules, one subpackage each (ADR 0038).

Each module's `__init__.py` holds its manifest, `MODULE`. Nothing outside
this package imports a module: `ruleset.manifest` loads the ones a ruleset
lists, by name.
"""

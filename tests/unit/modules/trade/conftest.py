from tabletop_gm.ruleset.manifest import load_modules

# Trade's effects are registered by its manifest, as when a ruleset that
# lists it loads (ADR 0038).
load_modules(["trade"])

"""The pipeline: what handles one player message, from text to narration.

input -> interpret -> rule -> validate -> translate -> resolve -> narrate.
Plain functions called in order (ADR 0019, ADR 0030).
"""

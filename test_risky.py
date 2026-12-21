"""Sending a question in a chat is not sensitive; email, messages to people, payments and accounts still are."""
import see_and_plan as sp

risky = lambda text: bool(sp.words(text) & sp.RISKY_WORDS)
for harmless in ("send the question", "שלח את השאלה", "Click Submit message", 'click the "Message thread" field'):
    assert not risky(harmless), harmless
for sensitive in ("send an email to Dana", "שלח מייל לדנה", "שלח הודעה לדנה", "open whatsapp", "pay the bill", "log in to my account"):
    assert risky(sensitive), sensitive
print("ok: chat sends are free; email, messages to people, payments and accounts still ask")

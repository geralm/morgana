from __future__ import annotations


class CardText:
    """The texts the backend stores in the owner's language (DL-48): plan outcomes, reminders and retry notices,
    written once into chat messages. Card wording is the frontend's (DL-171)."""

    TEMPLATES: dict[str, dict[str, str]] = {
        "en": {
            "plan.outcome.automatic": "The plan ran in Automatic Mode.",
            "plan.outcome.pilot": "The plan is in Pilot Mode: each step waits for your approval.",
            "plan.outcome.ran": "Steps done: {count}.",
            "plan.outcome.proposed": "Steps waiting for your approval: {count}.",
            "plan.outcome.invalidated": "Not run, out of date (see the card): “{step}”.",
            "plan.outcome.skipped": "Skipped: “{step}”, because “{needs}” did not run.",
            "plan.outcome.failed": "Could not run: “{step}” ({code}).",
            "reminder.one": "One card has been waiting for more than a week. You'll find it in the review queue.",
            "reminder.many": "{count} cards have been waiting for more than a week. You'll find them in the review queue.",
            "retry.gave_up.file": "{name} could not be processed: the AI provider did not answer for an hour. Retry it or dismiss it in the unprocessed list.",
            "retry.gave_up.message": "Your message “{name}” could not be answered: the AI provider did not answer for an hour. Retry it or dismiss it in the unprocessed list.",
        },
        "es": {
            "plan.outcome.automatic": "El plan se ejecutó en modo Automático.",
            "plan.outcome.pilot": "El plan está en modo Piloto: cada paso espera tu aprobación.",
            "plan.outcome.ran": "Pasos hechos: {count}.",
            "plan.outcome.proposed": "Pasos que esperan tu aprobación: {count}.",
            "plan.outcome.invalidated": "No se ejecutó, desactualizado (ver la tarjeta): «{step}».",
            "plan.outcome.skipped": "Omitido: «{step}», porque «{needs}» no se ejecutó.",
            "plan.outcome.failed": "No se pudo ejecutar: «{step}» ({code}).",
            "reminder.one": "Una tarjeta lleva más de una semana esperando. La tienes en la cola de revisión.",
            "reminder.many": "{count} tarjetas llevan más de una semana esperando. Las tienes en la cola de revisión.",
            "retry.gave_up.file": "No se pudo procesar {name}: el proveedor de IA no respondió durante una hora. Reinténtalo o descártalo en la lista de no procesados.",
            "retry.gave_up.message": "No se pudo responder a tu mensaje «{name}»: el proveedor de IA no respondió durante una hora. Reinténtalo o descártalo en la lista de no procesados.",
        },
    }

    def __init__(self, language: str) -> None:
        self.language = language if language in self.TEMPLATES else "en"

    def t(self, key: str, **values: str) -> str:
        template = self.TEMPLATES[self.language].get(key) or self.TEMPLATES["en"].get(key, key)
        return template.format(**values)

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from app.shared.currency_catalog import CurrencyCatalog


class CardText:
    """Card wording in the owner's language (DL-48): templates, money and dates.

    Formatting only: amounts arrive in minor units and are shown by moving the decimal point.
    """

    TEMPLATES: dict[str, dict[str, str]] = {
        "en": {
            "option.approve": "Approve", "option.reject": "Reject", "option.confirm": "Keep as is",
            "proposed.title": "Approve this change?", "proposed.body.unknown": "A change proposed by the assistant.",
            "resolution.title": "Confirm your answer?", "resolution.body": "{option}: {card}",
            "account.title": "Create the account “{name}”?", "account.body": "Kind: {kind}.",
            "category.title": "Create the category “{name}”?", "category.body": "",
            "category.title.tag": "Create the tag “{name}”?", "category.body.under": "Under {parent}.",
            "equivalence.title": "Treat these as one product, “{name}”?",
            "equivalence.body": "{texts}. Only for comparing prices and amounts; the products and records don't change.",
            "cmd.delete_equivalence_group": "Stop treating “{name}” as one product (the products and records don't change)",
            "date_check.title": "Check this date",
            "date_check.future": "{movement} is dated in the future.",
            "date_check.too_old": "{movement} is dated more than a year ago.",
            "total_mismatch.title": "The items don't add up",
            "value_difference.title": "Another input says something else",
            "value_difference.body": "{movement}. A new input for it read other values:",
            "value_difference.line": "{field}: stored {stored}, new {new}",
            "product_difference.title": "Another input lists other products",
            "product_difference.body": "{movement}. Stored: {stored}. This document: {new}.",
            "option.keep_stored": "Keep the stored values", "option.use_new": "Use the new values",
            "option.use_sent_day": "{date}, the day it was sent",
            "option.keep_products": "Keep the stored products",
            "option.replace_products": "Replace them with this document's",
            "total_mismatch.body": "The lines of {movement} don't match its total.",
            "pending_field.title": "Some values couldn't be read",
            "pending_field.body": "{movement}. Tell me the right values, or keep them pending:",
            "pending_field.line": "{field}: printed “{printed}”",
            "pending_field.item": "line {position}, {field}",
            "pending_field.given": "All values given",
            "option.keep_pending": "Keep pending",
            "reference.title": "Which expense is it for?",
            "reference.body": "{movement}: which of these is it for?",
            "option.link_to": "{movement}",
            "option.none": "None of these",
            "val2.reason": "It is more than the expense it belongs to. Link it anyway?",
            "uncertain.title": "Is this the same purchase?",
            "uncertain.body": "New: {movement}. It looks like:",
            "option.same": "Same purchase",
            "option.same_as": "Same as {movement}",
            "option.separate": "Separate purchase",
            "foreign.title": "Receipt in another currency",
            "foreign.body": "{movement} is in {currency}: {printed}. Convert it (you tell me the amount in your "
                            "currency), don't register it, or keep the number as is?",
            "option.convert": "Convert", "option.drop": "Don't register it", "option.keep": "Keep the number as is",
            "generic.title": "Needs your review",
            "cmd.register": "Register {movement}", "cmd.edit": "Change {fields} of {movement}",
            "cmd.attach": "Add {movement} as evidence of {existing} (the same purchase)",
            "cmd.linked_to": ", linked to {movement}",
            "cmd.set_type": "Make {movement} a {type}", "cmd.delete": "Delete {movement}",
            "cmd.restore": "Restore {movement}", "cmd.link": "Link {from} to {to}", "cmd.unlink": "Remove a link",
            "cmd.undo": "Undo an earlier change", "cmd.revert": "Return a record to an earlier version",
            "cmd.other": "Change: {command}", "movement.unknown": "a movement",
            "cmd.rename_category": "Rename “{old}” to “{new}”",
            "cmd.deactivate_category": "Deactivate “{category}” (records keep it)",
            "cmd.reactivate_category": "Reactivate “{category}”", "category.unknown": "a category",
            "classification.title": "Category of {record}?", "classification.choose": "Choose a category.",
            "classification.hint": "Suggested: {category}. You chose it before for this product.",
            "classification.merchant_hint": "Suggested: {category}. Usual for this shop.",
            "classification.agent": "Suggested by the assistant: {category}.",
            "option.skip": "Leave unclassified",
            "cmd.classify": "Classify {record} as {category}", "cmd.tags": "Tags of {record}: {tags}",
            "cmd.no_tags": "none", "item.unknown": "a product",
            "cmd.merchant_hint": "Suggest {category} for purchases at “{merchant}”",
            "cmd.update_hint": "From now on, classify “{text}” as {category} (existing records don't change)",
            "cmd.delete_hint": "Forget the learned category of “{text}” (existing records don't change)",
            "movement": "{type} {amount} on {date}", "movement.nodate": "{type} {amount}, date missing",
            "amount.missing": "(amount missing)", "change.to": "{field} to {value}",
            "type.expense": "Expense", "type.income": "Income", "type.transfer": "Transfer",
            "type.refund": "Refund", "type.reimbursement": "Reimbursement", "type.unclear": "Movement",
            "planstep.title": "A plan step is out of date",
            "planstep.body": "“{step}” was not run: what it changes was changed after the plan was made.",
            "option.run": "Run as planned", "option.leave": "Leave it",
            "plan.outcome.automatic": "The plan ran in Automatic Mode.",
            "plan.outcome.pilot": "The plan is in Pilot Mode: each step waits for your approval.",
            "plan.outcome.ran": "Steps done: {count}.", "plan.outcome.proposed": "Steps waiting for your approval: {count}.",
            "plan.outcome.invalidated": "Not run, out of date (see the card): “{step}”.",
            "plan.outcome.skipped": "Skipped: “{step}”, because “{needs}” did not run.",
            "plan.outcome.failed": "Could not run: “{step}” ({code}).",
            "plan.title": "Plan", "plan.option.automatic": "Switch to Automatic and run it",
            "plan.option.pilot": "Switch to Pilot and approve each step", "plan.option.refine": "Keep refining",
            "plan.ran.automatic": "Ran in Automatic Mode", "plan.ran.pilot": "Sent to Pilot Mode for approval",
            "unclear.title": "Expense or income?",
            "unclear.body": "{movement}: did you spend this money or receive it? For a refund, a reimbursement or "
                            "a transfer, answer in words.",
            "option.as_expense": "Expense", "option.as_income": "Income",
            "kind.bank": "bank", "kind.card": "card", "kind.cash": "cash", "kind.other": "other",
            "transfer.to": "to {account}",
            "reminder.one": "One card has been waiting for more than a week. You'll find it in the review queue.",
            "reminder.many": "{count} cards have been waiting for more than a week. You'll find them in the review queue.",
            "retry.gave_up.file": "{name} could not be processed: the AI provider did not answer for an hour. "
                                  "Retry it or dismiss it in the unprocessed list.",
            "retry.gave_up.message": "Your message \u201c{name}\u201d could not be answered: the AI provider did not "
                                     "answer for an hour. Retry it or dismiss it in the unprocessed list.",
        },
        "es": {
            "option.approve": "Aprobar", "option.reject": "Rechazar", "option.confirm": "Dejar como está",
            "proposed.title": "¿Apruebas este cambio?", "proposed.body.unknown": "Un cambio propuesto por el asistente.",
            "resolution.title": "¿Confirmas tu respuesta?", "resolution.body": "{option}: {card}",
            "account.title": "¿Crear la cuenta «{name}»?", "account.body": "Tipo: {kind}.",
            "category.title": "¿Crear la categoría «{name}»?", "category.body": "",
            "equivalence.title": "¿Tratar estos como un mismo producto, «{name}»?",
            "equivalence.body": "{texts}. Solo para comparar precios y cantidades; los productos y registros no cambian.",
            "cmd.delete_equivalence_group": "Dejar de tratar «{name}» como un mismo producto (los productos y registros no cambian)",
            "category.title.tag": "¿Crear la etiqueta «{name}»?", "category.body.under": "Dentro de {parent}.",
            "date_check.title": "Revisa esta fecha",
            "date_check.future": "{movement} tiene una fecha futura.",
            "date_check.too_old": "{movement} tiene una fecha de hace más de un año.",
            "total_mismatch.title": "Las líneas no suman el total",
            "value_difference.title": "Otra entrada dice otra cosa",
            "value_difference.body": "{movement}. Una entrada nueva leyó otros valores:",
            "value_difference.line": "{field}: guardado {stored}, nuevo {new}",
            "product_difference.title": "Otra entrada trae otros productos",
            "product_difference.body": "{movement}. Guardados: {stored}. Este documento: {new}.",
            "option.keep_stored": "Mantener los valores guardados", "option.use_new": "Usar los valores nuevos",
            "option.use_sent_day": "{date}, el día en que se envió",
            "option.keep_products": "Mantener los productos guardados",
            "option.replace_products": "Sustituirlos por los de este documento",
            "total_mismatch.body": "Las líneas de {movement} no coinciden con su total.",
            "pending_field.title": "Hay valores que no se pudieron leer",
            "pending_field.body": "{movement}. Dime los valores correctos o déjalos pendientes:",
            "pending_field.line": "{field}: impreso «{printed}»",
            "pending_field.item": "línea {position}, {field}",
            "pending_field.given": "Todos los valores indicados",
            "option.keep_pending": "Dejar pendiente",
            "reference.title": "¿De qué gasto es?",
            "reference.body": "{movement}: ¿de cuál de estos es?",
            "option.link_to": "{movement}",
            "option.none": "Ninguno de estos",
            "val2.reason": "Es más que el gasto al que corresponde. ¿Lo vinculo de todos modos?",
            "uncertain.title": "¿Es la misma compra?",
            "uncertain.body": "Nuevo: {movement}. Se parece a:",
            "option.same": "Misma compra",
            "option.same_as": "La misma que {movement}",
            "option.separate": "Compra distinta",
            "foreign.title": "Recibo en otra moneda",
            "foreign.body": "{movement} está en {currency}: {printed}. ¿Lo convierto (me dices el importe en tu "
                            "moneda), no lo registro o guardo el número tal cual?",
            "option.convert": "Convertir", "option.drop": "No registrarlo", "option.keep": "Guardar el número tal cual",
            "generic.title": "Necesita tu revisión",
            "cmd.register": "Registrar {movement}", "cmd.edit": "Cambiar {fields} de {movement}",
            "cmd.attach": "Añadir {movement} como justificante de {existing} (la misma compra)",
            "cmd.linked_to": ", vinculado a {movement}",
            "cmd.set_type": "Convertir {movement} en {type}", "cmd.delete": "Borrar {movement}",
            "cmd.restore": "Restaurar {movement}", "cmd.link": "Vincular {from} con {to}",
            "cmd.unlink": "Quitar un vínculo", "cmd.undo": "Deshacer un cambio anterior",
            "cmd.revert": "Devolver un registro a una versión anterior",
            "cmd.other": "Cambio: {command}", "movement.unknown": "un movimiento",
            "cmd.rename_category": "Renombrar «{old}» como «{new}»",
            "cmd.deactivate_category": "Desactivar «{category}» (los registros la conservan)",
            "cmd.reactivate_category": "Reactivar «{category}»", "category.unknown": "una categoría",
            "classification.title": "¿Categoría de {record}?", "classification.choose": "Elige una categoría.",
            "classification.hint": "Sugerida: {category}. La elegiste antes para este producto.",
            "classification.merchant_hint": "Sugerida: {category}. Habitual en esta tienda.",
            "classification.agent": "Sugerida por el asistente: {category}.",
            "option.skip": "Dejar sin clasificar",
            "cmd.classify": "Clasificar {record} como {category}", "cmd.tags": "Etiquetas de {record}: {tags}",
            "cmd.no_tags": "ninguna", "item.unknown": "un producto",
            "cmd.merchant_hint": "Sugerir {category} para las compras en «{merchant}»",
            "cmd.update_hint": "A partir de ahora, clasificar «{text}» como {category} (los registros existentes no cambian)",
            "cmd.delete_hint": "Olvidar la categoría aprendida de «{text}» (los registros existentes no cambian)",
            "planstep.title": "Un paso del plan está desactualizado",
            "planstep.body": "«{step}» no se ejecutó: lo que cambia se modificó después de hacer el plan.",
            "option.run": "Ejecutarlo como estaba previsto", "option.leave": "Dejarlo",
            "plan.outcome.automatic": "El plan se ejecutó en modo Automático.",
            "plan.outcome.pilot": "El plan está en modo Piloto: cada paso espera tu aprobación.",
            "plan.outcome.ran": "Pasos hechos: {count}.", "plan.outcome.proposed": "Pasos que esperan tu aprobación: {count}.",
            "plan.outcome.invalidated": "No se ejecutó, desactualizado (ver la tarjeta): «{step}».",
            "plan.outcome.skipped": "Omitido: «{step}», porque «{needs}» no se ejecutó.",
            "plan.outcome.failed": "No se pudo ejecutar: «{step}» ({code}).",
            "plan.title": "Plan", "plan.option.automatic": "Cambiar a Automático y ejecutarlo",
            "plan.option.pilot": "Cambiar a Piloto y aprobar cada paso", "plan.option.refine": "Seguir refinando",
            "plan.ran.automatic": "Ejecutado en modo Automático", "plan.ran.pilot": "Enviado al modo Piloto para aprobar",
            "movement": "{type} de {amount} el {date}", "movement.nodate": "{type} de {amount}, sin fecha",
            "amount.missing": "(falta el importe)", "change.to": "{field} a {value}",
            "type.expense": "Gasto", "type.income": "Ingreso", "type.transfer": "Transferencia",
            "type.refund": "Devolución", "type.reimbursement": "Reembolso", "type.unclear": "Movimiento",
            "unclear.title": "¿Gasto o ingreso?",
            "unclear.body": "{movement}: ¿gastaste este dinero o lo recibiste? Si es una devolución, un reembolso o "
                            "una transferencia, respóndeme con palabras.",
            "option.as_expense": "Gasto", "option.as_income": "Ingreso",
            "kind.bank": "banco", "kind.card": "tarjeta", "kind.cash": "efectivo", "kind.other": "otra",
            "transfer.to": "a {account}",
            "reminder.one": "Una tarjeta lleva más de una semana esperando. La tienes en la cola de revisión.",
            "reminder.many": "{count} tarjetas llevan más de una semana esperando. Las tienes en la cola de revisión.",
            "retry.gave_up.file": "No se pudo procesar {name}: el proveedor de IA no respondió durante una hora. "
                                  "Reinténtalo o descártalo en la lista de no procesados.",
            "retry.gave_up.message": "No se pudo responder a tu mensaje \u00ab{name}\u00bb: el proveedor de IA no "
                                     "respondió durante una hora. Reinténtalo o descártalo en la lista de no procesados.",
        },
    }
    FIELDS: dict[str, dict[str, str]] = {
        "en": {"amount_minor": "the amount", "date": "the date", "merchant": "the merchant", "note": "the note",
               "account_id": "the account", "category_id": "the category", "total": "total",
               "line_total": "price", "unit_price": "unit price", "quantity": "quantity"},
        "es": {"amount_minor": "el importe", "date": "la fecha", "merchant": "el comercio", "note": "la nota",
               "account_id": "la cuenta", "category_id": "la categoría", "total": "total",
               "line_total": "precio", "unit_price": "precio unitario", "quantity": "cantidad"},
    }
    MONTHS = {
        "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "es": ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sept", "oct", "nov", "dic"],
    }
    SYMBOLS = {"EUR": "€", "USD": "$", "GBP": "£", "JPY": "¥"}

    def __init__(self, language: str, currency: str | None, currencies: CurrencyCatalog) -> None:
        self.language = language if language in self.TEMPLATES else "en"
        self._currency = currency or ""
        self._currencies = currencies

    def t(self, key: str, **values: str) -> str:
        template = self.TEMPLATES[self.language].get(key) or self.TEMPLATES["en"].get(key, key)
        return template.format(**values)

    def field(self, name: str) -> str:
        return self.FIELDS[self.language].get(name, name)

    def money(self, minor: int | None) -> str:
        if minor is None:
            return self.t("amount.missing")
        exponent = self._currencies.exponent(self._currency)
        places = exponent.value if exponent.is_success else 2
        whole, _, fraction = f"{Decimal(minor).scaleb(-places):.{places}f}".partition(".")
        sign = "-" if whole.startswith("-") else ""
        whole = whole.lstrip("-")
        group, point = (",", ".") if self.language == "en" else (".", ",")
        grouped = f"{int(whole):,}".replace(",", group)
        number = sign + grouped + (point + fraction if fraction else "")
        symbol = self.SYMBOLS.get(self._currency)
        if symbol is None:
            return f"{number} {self._currency}".strip()
        return f"{symbol}{number}" if self.language == "en" else f"{number} {symbol}"

    def date(self, value: dt.date | str | None) -> str:
        if value is None:
            return "—"
        day = value if isinstance(value, dt.date) else dt.date.fromisoformat(value)
        return f"{day.day} {self.MONTHS[self.language][day.month - 1]} {day.year}"

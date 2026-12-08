"""Preserve percentage spans and derive line discounts only from established bases."""

import re
from decimal import Decimal

from homex_nlp.magnitudes import scalar
from homex_nlp.monetary import ATOM
from homex_nlp.rules import money

PERCENT_ATOM = r"(?:cero\b|" + ATOM + r")"
NUMBER = PERCENT_ATOM + r"(?:\s+" + PERCENT_ATOM + r")*"
RATE = NUMBER + r"(?:\s+(?:coma|punto)\s+" + NUMBER + r")*"
TOKEN = (
    r"(?P<rate>" + RATE + r")\s*[,;:]?\s*(?:por[\s,;:]*ciento|%)"
    r"(?!\w|\s*(?:mm|cm|m|mil[ií]metros?|cent[ií]metros?|metros?)\b)"
)
PERCENTAGE = re.compile(r"(?<![\w.,])" + TOKEN, re.I)
DISCOUNT = re.compile(
    r"\b(?:descuentos?|rebajas?)(?:\s+(?:de\s+)?l[ií]nea)?"
    r"(?:\s+(?:del?|de))?\s*[:,]?\s*" + TOKEN,
    re.I,
)


def percentage_spans(text):
    return [(m.start(), m.end()) for m in PERCENTAGE.finditer(text)]


def discount_mentions(text):
    mentions = []
    for direct in DISCOUNT.finditer(text):
        mentions.append((direct, direct))
        end = direct.end()
        while connector := re.match(
            r"\s*(?:,\s*(?:(?:o|u|y|e)\s+)?|(?:o|u|y|e)\s+)", text[end:], re.I
        ):
            following = PERCENTAGE.match(text, end + connector.end())
            if following is None:
                break
            mentions.append((following, direct))
            end = following.end()
    return mentions


def _scalar(raw):
    return Decimal(0) if raw.casefold() == "cero" else scalar(raw)


def percentage_value(raw):
    raw = raw.rstrip(".,;:")
    value = _scalar(raw)
    if value is not None:
        return value
    parts = re.split(r"\s+(?:coma|punto)\s+", raw, flags=re.I)
    if len(parts) != 2:
        return None
    whole = _scalar(parts[0])
    if whole is None or whole < 0 or whole != int(whole):
        return None
    fraction = parts[1]
    if re.fullmatch(r"\d+", fraction):
        digits = fraction
    else:
        tokens = [_scalar(token) for token in fraction.split()]
        if tokens and all(v is not None and 0 <= v <= 9 and v == int(v) for v in tokens):
            digits = "".join(str(int(v)) for v in tokens)
        else:
            value = _scalar(fraction)
            if value is None or value < 0 or value != int(value):
                return None
            digits = str(int(value))
    return Decimal(f"{int(whole)}.{digits}")


def discount_details(match, text, item, candidates, *, single):
    rate = percentage_value(match.group("rate"))
    details = {
        "percentage": str(rate) if rate is not None else None,
        "base": None,
        "monetary_amount": None,
    }
    if rate is None or not Decimal(0) <= rate <= Decimal(100):
        return details, "Invalid or unsupported percentage; retain the original expression"
    if not single or item.price is None:
        return details, "Confirm the discount calculation base and any competing discounts"
    if re.search(
        r"\b(?:si|seg[uú]n|depende|sujeto|condicionad[oa]|vigente|solo|s[oó]lo|"
        r"[uú]nicamente)\b|\bpor\s+compra\b",
        text[match.end() :],
        re.I,
    ):
        return details, "Confirm whether the conditional discount applies"
    price = item.price
    evidence = next((c for c in candidates if c.candidate_id in price.evidence_ids), None)
    if evidence is None or evidence.end > match.start():
        return details, "Confirm the discount calculation base"
    # No intervening component, amount, condition or new owner can inherit the base.
    gap = text[evidence.end : match.start()]
    if not re.fullmatch(
        r"[\s,;.:]*(?:(?:bolivianos?|d[oó]lares?|Bs\.?|BOB|USD)\s*)?"
        r"(?:(?:cada\s+un[oa]|por\s+unidad|c/u)\s*)?"
        r"[\s,;.:]*(?:(?:con|y)\s*)?",
        gap,
        re.I,
    ):
        return details, "Confirm the discount owner and calculation base"
    explicit = re.match(
        r"\s+sobre\s+(?:(?:el|la)\s+)?"
        r"(?P<kind>precio\s+unitario|total(?:\s+de\s+l[ií]nea)?|importe\s+de\s+l[ií]nea)\b",
        text[match.end() :],
        re.I,
    )
    if explicit:
        kind = "UNIT_PRICE" if explicit.group("kind").lower().startswith("precio") else "LINE_TOTAL"
        source = "EXPLICIT_BASE_PHRASE"
    elif price.mode == "PRECIO_UNITARIO" and item.quantity == 1:
        kind, source = "LINE_TOTAL", "SINGLE_ITEM_EXPLICIT_UNIT_PRICE"
    else:
        return details, "Confirm whether the percentage applies per unit or to the line total"
    base = price.unit_price_input if kind == "UNIT_PRICE" else price.line_total
    if base is None or kind == "UNIT_PRICE" and item.quantity is None:
        return details, "The stated calculation base is not established"
    rounded = Decimal(money(Decimal(base) * rate / Decimal(100)))
    amount = money(rounded * item.quantity if kind == "UNIT_PRICE" else rounded)
    basis = {
        "kind": kind,
        "amount": base,
        "source": source,
        "quantity": item.quantity,
        "price_evidence_ids": list(price.evidence_ids),
    }
    if explicit:
        start, end = match.end() + explicit.start(), match.end() + explicit.end()
        basis["evidence"] = {"start": start, "end": end, "text": text[start:end]}
    details.update(base=basis, monetary_amount=amount)
    return details, None

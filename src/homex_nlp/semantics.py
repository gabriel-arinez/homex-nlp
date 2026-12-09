"""Relaciones conservadoras sobre texto literal; no depende de pesos externos."""

import re

from homex_nlp.contracts.evidence import Candidate, Warning
from homex_nlp.contracts.item import Color, Component
from homex_nlp.furniture_knowledge import lexicon, material_entry, recovery_material_context
from homex_nlp.rules import (
    NUMBER_WORDS,
    _commercial_count_match,
    _commercial_count_pattern,
    decimal_from_text,
    is_explicitly_negated,
    money,
)

COMPONENTES = (
    r"gabinetes?(?:\s+(?:superior(?:es)?|inferior(?:es)?))?|creden(?:z|ci)as?(?:\s+(?:integrada|lateral|superior|inferior))?|"
    r"cubos?\s+m[oó]vil(?:es)?|mesas?\s+(?:superior|inferior|interior)|fald[oó]n(?:es)?|niveles?|"
    r"panel frontal|panel(?:es)?|repisas?(?: interior(?:es)?| lateral(?:es)?| abiertas?)?|divisi[oó]n(?:es)?(?: interior(?:es)?)?|cubiertas?(?: superior(?:es)?)?|patas?(?: met[aá]licas?)?|estructura|tableros?|mes[oó]n(?:es)?(?: superior(?:es)?)?|"
    r"me\s+son(?=\s+engrosad[oa]s?\s+(?:a|de)\b)|"
    r"lateral(?:es)?|tapa(?!\s+cantos?\b)|mesada|cuerpo|casilleros?|cajoneras?(?:\s+(?:superior|inferior))?|cajoner[ií]a(?:\s+m[oó]vil)?|creden(?:z|ci)a\s+integrada|(?:caj[oó]n(?:es)?|gavetas?)(?: lateral(?:es)?)?|"
    r"marcos?|puertas?(?: abatibles| inferior(?:es)?)?|papeleros?|archivador(?:es)?|estantes?(?:\s+(?:superior|inferior))?|m[oó]dulos?(?:\s+(?:laterales?|centrales?|superior|inferior))?"
)
MATERIALES = (
    r"melam[ií]nic[oa]s?|menam[ií]nic[oa]s?|"
    r"melamin[ae](?:\s+MDP)?|MDP|MDF|"
    r"vidrio(?:\s+templado)?|aluminio|acero(?:\s+inoxidable)?|met[aá]lic[oa]s?|metal|madera"
)
COLORES = (
    r"blanc[oa]|negr[oa](?: mate)?|gris(?: claro| oscuro| ceniza)?|"
    r"olmo|roble(?: claro| oscuro)?|nogal|no-gal|haya|transparente|madera clara"
)
MATERIALES = "|".join(x["pattern"] for x in lexicon()["materials"]) + "|" + MATERIALES
COLORES = lexicon()["colors"] + "|" + COLORES
NUMEROS = "|".join(NUMBER_WORDS)
NUMERO = _commercial_count_pattern()
# Rectificaciones internas inequívocas: exige una señal positiva ("mejor")
# y una nueva cantidad explícita. No interpretamos un "no dos cajones"
# como instrucción suficiente para alterar la ficha.
CORRECCION_PIEZA = re.compile(
    rf"\s*[,;.]?\s*(?:no\s*,?\s*mejor|perd[oó]n\s*,?\s*mejor|"
    rf"corrijo\s*,?\s*mejor|mejor)\s+{NUMERO}\s+",
    re.I,
)
AMBIGUA_PIEZA = re.compile(rf"\s*[,;.]?\s*no\s*,\s*{NUMERO}\s+", re.I)
AMBIGUA_CANTIDAD = re.compile(
    rf"\s*[,;.]?\s*no\s*,\s*(?P<numero>{NUMERO})\b"
    rf"(?=\s*(?:[,;.]|$))",
    re.I,
)
CORRECCION_CANTIDAD = re.compile(
    rf"\s*[,;.]?\s*(?:no\s*,?\s*mejor|perd[oó]n\s*,?\s*mejor|"
    rf"corrijo\s*,?\s*mejor|mejor)\s+(?P<numero>{NUMERO})\b"
    rf"(?=\s*(?:[,;.]|$))",
    re.I,
)

# Cuando el ASR omite signos en correcciones ENCADENADAS, nunca se
# acepta silenciosamente la cantidad anterior ni una intermedia.
CORRECCION_INCOMPLETA = re.compile(
    rf"\s*[,;.]?\s*(?:no\s*,?\s*mejor|perd[oó]n\s*,?\s*mejor|"
    rf"corrijo\s*,?\s*mejor|mejor)\s+(?P<numero>{NUMERO})\b",
    re.I,
)


def _explicit_part_attachment(fragment):
    """A positive local link, not a nearest-component assignment."""
    return bool(
        re.fullmatch(
            r"\s*(?:(?:de\s+)?(?:"
            + MATERIALES
            + r")(?:\s+(?:"
            + COLORES
            + r"))?\b\s*)?(?:,\s*)?con\b\s+(?:(?:"
            + NUMERO
            + r")\s+)?",
            fragment,
            re.I,
        )
    )


def completar_relaciones(item, candidates, text, warnings):
    """Asocia sólo dentro de la cláusula de una pieza, sin propagar atributos."""

    def descriptive_component(start, value):
        return re.match(r"(?:caj[oó]n(?:es)?|gavetas?|marcos?)\b", value, re.I) and re.search(
            r"\b(?:marca|modelo)\s+(?:(?:el|la|los|las)\s+)?$", text[:start], re.I
        )

    # A literal brand/model value is not an introduced physical drawer.
    rejected = set()
    for candidate in candidates:
        if candidate.label == "ACCESORIO" and descriptive_component(
            candidate.start, candidate.text
        ):
            candidate.decision = "REJECTED"
            candidate.reason = "Brand/model literal, not a physical component or accessory"
            rejected.add(candidate.candidate_id)
    item.accessories = [
        a for a in item.accessories if not any(e in rejected for e in a.evidence_ids)
    ]
    component_mentions = list(re.finditer(r"\b(?:" + COMPONENTES + r")\b", text, re.I))

    def physical_frame(mention):
        if not re.fullmatch(r"marcos?", mention.group(), re.I):
            return True
        following = text[mention.end() :]
        if re.match(r"\s+(?:(?:de|en)\s+)?(?:" + MATERIALES + r")\b", following, re.I):
            return True
        # Physical measurement evidence must be contiguous or explicitly span
        # the owner noun. A nearby price, duration or unrelated axis is not proof.
        for measure in [*item.dimensions, *item.thicknesses]:
            if measure.unit is None and getattr(measure, "axis", None) is None:
                continue
            ref = next((c for c in candidates if c.candidate_id in measure.evidence_ids), None)
            if ref and (
                ref.start <= mention.start() < mention.end() <= ref.end
                or ref.start >= mention.end()
                and re.fullmatch(r"\s+(?:(?:de|en)\s+)?", text[mention.end() : ref.start], re.I)
            ):
                return True
        for accessory in item.accessories:
            ref = next((c for c in candidates if c.candidate_id in accessory.evidence_ids), None)
            if (
                ref
                and ref.start >= mention.end()
                and _explicit_part_attachment(text[mention.end() : ref.start])
            ):
                return True
        if re.match(r"\s*(?:[.,;]|$)", following):
            owner_ends = [
                m.end() for m in component_mentions if not re.fullmatch(r"marcos?", m.group(), re.I)
            ] + [c.end for c in candidates if c.label == "PRODUCTO" and c.decision == "ACCEPTED"]
            return any(
                end <= mention.start() and _explicit_part_attachment(text[end : mention.start()])
                for end in owner_ends
            )
        return False

    piezas = [
        pieza
        for pieza in component_mentions
        if physical_frame(pieza)
        and not (
            descriptive_component(pieza.start(), pieza.group())
            or
            # The ASR alias needs an introduced composition, not a bare noun.
            re.match(r"credencia\b", pieza.group(), re.I)
            and not re.search(
                r"\b(?:con|incluye|incorpora)\s+(?:un[ao]?\s+)?$", text[: pieza.start()], re.I
            )
            and not re.search(r"\bintegrada\b", pieza.group(), re.I)
            or
            # «repisas laterales» usa un adjetivo, no otra pieza.
            re.fullmatch(r"lateral(?:es)?", pieza.group(), re.I)
            and re.search(
                r"\b(?:repisas?|(?:caj[oó]n(?:es)?|gavetas?)|m[oó]dulos?|paneles?|puertas?|soportes?)\s+$",
                text[max(0, pieza.start() - 30) : pieza.start()],
                re.I,
            )
            or (
                re.fullmatch(r"archivadores?", pieza.group(), re.I)
                and re.search(r"\bpara\s+$", text[: pieza.start()], re.I)
            )
            or
            # No duplicar un producto principal como componente propio.
            any(
                c.label == "PRODUCTO"
                and c.decision == "ACCEPTED"
                and c.start == pieza.start()
                and c.end >= pieza.end()
                for c in candidates
            )
            or pieza.group().lower().startswith("tablero")
            and re.search(
                r"\bestructura\s+(?:con|en|de)\s+$",
                text[max(0, pieza.start() - 40) : pieza.start()],
                re.I,
            )
            or (
                re.fullmatch(r"puertas?", pieza.group(), re.I)
                and re.search(
                    r"\bestante\s+de\s+(?:" + NUMERO + r")\s+$",
                    text[max(0, pieza.start() - 50) : pieza.start()],
                    re.I,
                )
            )
            or (
                re.fullmatch(r"caj[oó]n(?:es)?|papeleros?|archivador(?:es)?", pieza.group(), re.I)
                and re.search(
                    r"\bcajoner[ií]a(?:\s+m[oó]vil)?\s+con\b[^.;\n]{0,80}$",
                    text[max(0, pieza.start() - 90) : pieza.start()],
                    re.I,
                )
            )
        )
    ]

    # Una cajonera integrada reiterada como «cajonera con N cajones»
    # describe su contenido, no una segunda pieza. No fusionar «otra».
    repeated = []
    for index, pieza in enumerate(piezas):
        if (
            pieza.group().casefold() == "cajonera"
            and re.match(
                r"\s+con\s+" + NUMERO + r"\s+(?:caj[oó]n(?:es)?|gavetas?)\b",
                text[pieza.end() :],
                re.I,
            )
            and not re.search(
                r"\b(?:otra|segunda|dos|2)\s+$",
                text[max(0, pieza.start() - 15) : pieza.start()],
                re.I,
            )
            and any(
                old.group().casefold() == "cajonera"
                and re.match(r"[^.;]{0,45}\bintegrad[ao]\b", text[old.end() : pieza.start()], re.I)
                for old in piezas[:index]
            )
        ):
            repeated.append(pieza)
            candidates.append(
                Candidate(
                    candidate_id=f"c{len(candidates) + 1}",
                    label="COMPONENTE",
                    start=pieza.start(),
                    end=pieza.end(),
                    text=pieza.group(),
                    source="RULE",
                    decision="REJECTED",
                    reason="Reiteración descriptiva de la cajonera integrada",
                )
            )
    piezas = [p for p in piezas if p not in repeated]
    piezas_originales = piezas[:]
    # Una pausa de ASR tras «no,» no basta para decidir qué pieza se pidió.
    piezas_ambiguas = []
    for anterior, siguiente in zip(piezas_originales, piezas_originales[1:]):
        if AMBIGUA_PIEZA.fullmatch(text[anterior.end() : siguiente.start()]):
            for pieza in (anterior, siguiente):
                if pieza not in piezas_ambiguas:
                    piezas_ambiguas.append(pieza)
    negadas = [
        pieza
        for pieza in piezas
        if pieza not in piezas_ambiguas and is_explicitly_negated(text, pieza.start())
    ]
    piezas = [pieza for pieza in piezas if pieza not in negadas and pieza not in piezas_ambiguas]
    for negada in negadas:
        candidates.append(
            Candidate(
                candidate_id=f"c{len(candidates) + 1}",
                label="COMPONENTE",
                start=negada.start(),
                end=negada.end(),
                text=negada.group(),
                source="RULE",
                decision="REJECTED",
                reason="Componente explícitamente excluido",
            )
        )

    colores_explicitos = list(re.finditer(r"\b(?:" + COLORES + r")\b", text, re.I))

    def es_material(match):
        entry = material_entry(match.group())
        if entry and entry.get("recovery") and not recovery_material_context(text, match.start()):
            return False
        return not any(c.start() <= match.start() < c.end() for c in colores_explicitos)

    def evidencia(match, label, value=None, component=None, decision="ACCEPTED", reason=None):
        if (
            label in {"MATERIAL", "COLOR"}
            and decision == "ACCEPTED"
            and is_explicitly_negated(text, match.start())
        ):
            decision = "REJECTED"
            reason = "Atributo explícitamente excluido"
        if label == "COLOR" and match.group().casefold() == "no-gal":
            value = "nogal"
        if label == "MATERIAL" and re.fullmatch(r"melamine(?:\s+MDP)?", match.group(), re.I):
            value = re.sub("melamine", "melamina", match.group(), flags=re.I)
            warnings.append(
                Warning(
                    code="UNKNOWN_TERM",
                    path="/candidates",
                    severity="INFO",
                    message="Se interpretó 'melamine' como 'melamina'; confirme el material.",
                )
            )
        if (
            label == "COLOR"
            and re.fullmatch(r"cedro|cerezo", match.group(), re.I)
            and re.search(
                r"\bmadera\s+(?:de\s+)?$", text[max(0, match.start() - 25) : match.start()], re.I
            )
        ):
            return None
        identifier = f"c{len(candidates) + 1}"
        candidates.append(
            Candidate(
                candidate_id=identifier,
                label=label,
                start=match.start(),
                end=match.end(),
                text=match.group(),
                source="RULE",
                normalized_value=value,
                component_ref=component,
                decision=decision,
                reason=reason,
            )
        )
        return identifier

    restricciones = [
        m.group().strip()
        for m in re.finditer(
            r"\b(?:sin|no\s+lleva)\s+(?:"
            + NUMERO
            + r"\s+)?(?:"
            + COMPONENTES
            + r"|chapas?(?: de seguridad)?|cerraduras?)\b",
            text,
            re.I,
        )
    ]
    if restricciones:
        item.observations = "; ".join(
            dict.fromkeys(filter(None, [item.observations, *restricciones]))
        )

    def cantidad_anterior(pieza):
        comienzo = max(0, pieza.start() - 200)
        antes = text[comienzo : pieza.start()]
        cantidad = re.search(r"\b(" + NUMERO + r")\s*$", antes, re.I)
        if not cantidad:
            return None
        inicio = comienzo + cantidad.start(1)
        fin = comienzo + cantidad.end(1)
        token = text[inicio:fin]
        parsed = _commercial_count_match(text, inicio, fin)
        if parsed is None and re.search(
            r"\b(?:metros?|cent[ií]metros?|mil[ií]metros?|m|cm|mm)\s+y\s+$",
            text[max(0, inicio - 40) : inicio],
            re.I,
        ):
            # A coordinated piece count is not a truncated dimension suffix.
            parsed = _commercial_count_match(token, 0, len(token))
        valor = parsed.value if parsed else None
        if not valor:
            return None
        return re.compile(re.escape(token)).match(text, inicio), valor

    for ambigua in piezas_ambiguas:
        identifier = evidencia(
            ambigua,
            "COMPONENTE",
            decision="UNRESOLVED",
            reason="Rectificación interna ambigua: falta señal afirmativa",
        )
        item.unresolved.append(identifier)
        cantidad = cantidad_anterior(ambigua)
        if cantidad:
            identifier = evidencia(
                cantidad[0],
                "CANTIDAD_INTERNA",
                cantidad[1],
                decision="UNRESOLVED",
                reason="Cantidad interna ambigua",
            )
            item.unresolved.append(identifier)
    # Descartar sólo la mención sustituida por una corrección inequívoca:
    # «tres cajones, no, mejor dos cajones» → un único componente de dos.
    descartadas = []
    for anterior, siguiente in zip(piezas, piezas[1:]):
        tramo = text[anterior.end() : siguiente.start()]
        if CORRECCION_PIEZA.fullmatch(tramo):
            descartadas.append(anterior)
    for antigua in descartadas:
        evidencia(
            antigua,
            "COMPONENTE",
            decision="REJECTED",
            reason="Pieza sustituida por rectificación explícita",
        )
        cantidad = cantidad_anterior(antigua)
        if cantidad:
            evidencia(
                cantidad[0],
                "CANTIDAD_INTERNA",
                cantidad[1],
                decision="REJECTED",
                reason="Cantidad interna rectificada",
            )
    piezas = [pieza for pieza in piezas if pieza not in descartadas]
    correcciones = bool(descartadas)
    incertidumbre = bool(piezas_ambiguas)

    # Explicitly nested frames end material ownership but not the enclosing
    # component's accessory scope. A frame may override it only with its own
    # positive local attachment, never merely because it was mentioned last.
    frame_parents = {
        index: index - 1
        for index, piece in enumerate(piezas)
        if index > 0
        and re.fullmatch(r"marcos?", piece.group(), re.I)
        and not re.fullmatch(r"marcos?", piezas[index - 1].group(), re.I)
        and _explicit_part_attachment(text[piezas[index - 1].end() : piece.start()])
    }
    ambitos = []
    for indice, pieza in enumerate(piezas):
        component = f"pieza-{indice + 1}"
        alias_asr = bool(re.fullmatch(r"me\s+son", pieza.group(), re.I))
        nombre = "mesón" if alias_asr else pieza.group()
        evidencia_id = evidencia(
            pieza,
            "COMPONENTE",
            value=nombre if alias_asr else None,
            component=component,
        )
        item.components.append(
            Component(component_id=component, name=nombre, evidence_ids=[evidencia_id])
        )
        if alias_asr:
            warnings.append(
                Warning(
                    code="UNKNOWN_TERM",
                    path="/item_proposal/components",
                    severity="INFO",
                    message="Se interpretó 'me son engrosado' como 'mesón'; confirme la pieza.",
                )
            )
        limite = piezas[indice + 1].start() if indice + 1 < len(piezas) else len(text)
        limite_oracion = limite
        separador_oracion = re.search(r";|[.](?!\d)", text[pieza.end() : limite_oracion])
        if separador_oracion:
            limite_oracion = pieza.end() + separador_oracion.start()
        separador = re.search(r";|[.,](?!\d)", text[pieza.end() : limite])
        if separador:
            limite = pieza.end() + separador.start()
        fin_ambito = re.search(
            r"\b(?:dimensiones|ancho|alto|profundidad|precio|pedido|cantidad)\b|,\s*(?:melamina|MDP|MDF|vidrio)\b",
            text[pieza.end() : limite],
            re.I,
        )
        if fin_ambito:
            limite = pieza.end() + fin_ambito.start()
        # Una nueva entidad coordinada corta el ámbito aunque su nombre
        # no esté en el vocabulario (p. ej. «y una etapa de 18 mm»).
        # No cortar en «con <N> cajones/puertas/...» ni en subpartes conocidas.
        nueva_entidad = re.search(
            rf"\by\s+{NUMERO}\s+"
            r"(?!(?:mm|cm|m|mil[ií]metros?|cent[ií]metros?|metros?|"
            r"caj[oó]n(?:es)?|gavetas?|puertas?|repisas?|papeleros?|archivador(?:es)?|espacios?)\b)\w+",
            text[pieza.end() : limite],
            re.I,
        )
        if nueva_entidad:
            limite = pieza.end() + nueva_entidad.start()
        ambitos.append((pieza.end(), limite))
        for material in re.finditer(r"\b(?:" + MATERIALES + r")\b", text, re.I):
            if (
                pieza.end() <= material.start() < limite
                or pieza.start() <= material.start() < material.end() <= pieza.end()
            ) and es_material(material):
                evidencia(material, "MATERIAL", component=component)
        cantidad = cantidad_anterior(pieza)
        # «tres cajones, no, mejor dos» sustituye únicamente la cantidad
        # del componente inmediatamente anterior. No extenderla a otra pieza.
        frontera = piezas_originales.index(pieza) + 1
        proxima = (
            piezas_originales[frontera].start() if frontera < len(piezas_originales) else len(text)
        )
        fragmento = text[pieza.end() : proxima]
        rectificacion = CORRECCION_CANTIDAD.match(fragmento)
        ambigua = AMBIGUA_CANTIDAD.match(fragmento) if not rectificacion else None
        if not rectificacion and not ambigua:
            # Una corrección explícita seguida de otra sin delimitadores no
            # satisface el patrón estricto: conservar todos los valores dudosos.
            ambigua = CORRECCION_INCOMPLETA.match(fragmento)
        # Varias rectificaciones sucesivas sin repetir la pieza no autorizan
        # a elegir una cantidad intermedia: se remite todo a revisión.
        if rectificacion and re.search(
            r"(?:[,;.]|\s)\s*no\s*,?\s*(?:mejor|\d+|" + NUMEROS + r")\b",
            fragmento[rectificacion.end() :],
            re.I,
        ):
            ambigua = rectificacion
            rectificacion = None
        if rectificacion or ambigua:
            # Do not retain superseded counts in the accessory evidence stream.
            for accessory in item.accessories:
                original = next(
                    (
                        c
                        for c in candidates
                        if c.candidate_id in accessory.evidence_ids and c.label == "ACCESORIO"
                    ),
                    None,
                )
                if original and original.start == pieza.start():
                    for c in candidates:
                        if c.candidate_id in accessory.evidence_ids:
                            c.decision = "UNRESOLVED" if ambigua else "REJECTED"
                            c.reason = "Internal count corrected or unresolved"
                    accessory.quantity = None
        if cantidad:
            estado = "UNRESOLVED" if ambigua else "REJECTED" if rectificacion else "ACCEPTED"
            identifier = evidencia(
                cantidad[0],
                "CANTIDAD_INTERNA",
                cantidad[1],
                component,
                decision=estado,
                reason="Cantidad interna dudosa"
                if ambigua
                else "Cantidad interna rectificada"
                if rectificacion
                else None,
            )
            if ambigua:
                item.unresolved.append(identifier)
        nueva_cantidad = rectificacion or ambigua
        if nueva_cantidad:
            comienzo = pieza.end() + nueva_cantidad.start("numero")
            token = nueva_cantidad.group("numero")
            parsed = _commercial_count_match(text, comienzo, comienzo + len(token))
            numero = parsed.value if parsed else None
            if numero is not None and numero > 0:
                nueva = re.compile(re.escape(token)).match(text, comienzo)
                identifier = evidencia(
                    nueva,
                    "CANTIDAD_INTERNA",
                    numero,
                    component,
                    decision="UNRESOLVED" if ambigua else "ACCEPTED",
                    reason="Cantidad interna dudosa" if ambigua else None,
                )
                if ambigua:
                    item.unresolved.append(identifier)
                    incertidumbre = True
                else:
                    correcciones = True
            # La rectificación encadenada también queda registrada como
            # evidencia UNRESOLVED: no seleccionar silenciosamente «dos»
            # cuando se dicta «dos, no, mejor cuatro».
            if ambigua and rectificacion is None:
                for adicional in re.finditer(
                    rf"(?:[,;.]|\s)\s*no\s*,?\s*mejor\s+(?P<numero>{NUMERO})\b",
                    fragmento[nueva_cantidad.end() :],
                    re.I,
                ):
                    token = adicional.group("numero")
                    comienzo = pieza.end() + nueva_cantidad.end() + adicional.start("numero")
                    match = re.compile(re.escape(token)).match(text, comienzo)
                    valor = NUMBER_WORDS.get(
                        token.casefold(), int(token) if token.isdigit() else None
                    )
                    if valor:
                        identifier = evidencia(
                            match,
                            "CANTIDAD_INTERNA",
                            valor,
                            component,
                            decision="UNRESOLVED",
                            reason="Correcciones sucesivas ambiguas",
                        )
                        item.unresolved.append(identifier)
        for atributo, patron in (
            ("COLOR", r"\b(?:" + COLORES + r")\b"),
            ("ACABADO", r"\b(?:epoxi|canto termosellado|" + lexicon()["finishes"] + r")\b"),
        ):
            for match in re.finditer(patron, text, re.I):
                if pieza.end() <= match.start() < limite:
                    evidencia(match, atributo, component=component)
        for dimension in item.dimensions:
            ref = next((c for c in candidates if c.candidate_id in dimension.evidence_ids), None)
            if (
                ref
                and ref.start < pieza.start() < ref.end
                and re.fullmatch(
                    r"(?:ancho|alto|altura|largo|profundidad|fondo)\s+de\s+",
                    text[ref.start : pieza.start()],
                    re.I,
                )
            ):
                dimension.component_ref = component
                ref.component_ref = component
            if ref and pieza.end() <= ref.start < limite:
                connector = text[pieza.end() : ref.start]
                if re.fullmatch(r"\s+(?:de|con)\s+", connector, re.I):
                    dimension.component_ref = component
                    ref.component_ref = component
        accessory_limit = limite_oracion
        next_owner = indice + 1
        while frame_parents.get(next_owner) == indice:
            next_owner += 1
        if next_owner > indice + 1:
            accessory_limit = piezas[next_owner].start() if next_owner < len(piezas) else len(text)
            sentence = re.search(r";|[.](?!\d)", text[pieza.end() : accessory_limit])
            if sentence:
                accessory_limit = pieza.end() + sentence.start()
        for accesorio in item.accessories:
            ref = next((c for c in candidates if c.candidate_id in accesorio.evidence_ids), None)
            if ref and pieza.end() <= ref.start < accessory_limit:
                if re.fullmatch(r"marcos?", pieza.group(), re.I) and not _explicit_part_attachment(
                    text[pieza.end() : ref.start]
                ):
                    continue
                accesorio.component_ref = component
                ref.component_ref = component
        # Capturar mención elíptica de archivador dentro de una cajonería (p. ej. «y uno archivador»).
        if re.match(r"cajoner[ií]a", nombre, re.I):
            from homex_nlp.contracts.item import Accessory

            for arch in re.finditer(
                rf"\by\s+(?P<num>{NUMERO})\s+(?P<noun>archivador(?:es)?)\b",
                text[pieza.end() : limite_oracion],
                re.I,
            ):
                abs_start = pieza.end() + arch.start("noun")
                abs_end = pieza.end() + arch.end("noun")
                if any(c.label == "ACCESORIO" and c.start <= abs_start < c.end for c in candidates):
                    continue
                parsed_num = _commercial_count_match(
                    text, pieza.end() + arch.start("num"), pieza.end() + arch.end("num")
                )
                qty = parsed_num.value if parsed_num else None
                acc_id = f"c{len(candidates) + 1}"
                candidates.append(
                    Candidate(
                        candidate_id=acc_id,
                        label="ACCESORIO",
                        start=abs_start,
                        end=abs_end,
                        text=arch.group("noun"),
                        source="RULE",
                        normalized_value=qty,
                        component_ref=component,
                        decision="ACCEPTED",
                    )
                )
                item.accessories.append(
                    Accessory(
                        name=f"cajón {arch.group('noun')}",
                        quantity=qty,
                        component_ref=component,
                        evidence_ids=[acc_id],
                    )
                )
        for thickness in item.thicknesses:
            referencia = next(
                (c for c in candidates if c.candidate_id in thickness.evidence_ids), None
            )
            if referencia and pieza.end() <= referencia.start < limite:
                thickness.component_ref = component
                referencia.component_ref = component
    for label, patron in (
        ("MATERIAL", MATERIALES),
        ("COLOR", COLORES),
    ):
        for match in re.finditer(r"\b(?:" + patron + r")\b", text, re.I):
            if label == "MATERIAL" and not es_material(match):
                continue
            if not any(inicio <= match.start() < fin for inicio, fin in ambitos) and not any(
                c.label == label and c.start == match.start() and c.end == match.end()
                for c in candidates
            ):
                evidencia(match, label)
    # Segmentación ASR: prefijo explícito «color» unido a un valor conocido.
    # No normalizar el texto ni reconocer sufijos dentro de palabras libres.
    for unido in re.finditer(r"\bcolor(?P<color>" + COLORES + r")\b", text, re.I):
        inicio = unido.start("color")
        literal = re.compile(re.escape(unido.group("color"))).match(text, inicio)
        componente = next(
            (
                item.components[i].component_id
                for i, (a, b) in enumerate(ambitos)
                if a <= inicio < b
            ),
            None,
        )
        evidencia(literal, "COLOR", component=componente)
    # Sólo el atributo contiguo del producto principal. No propagar colores
    # de piezas, negaciones, alternativas o rectificaciones a primary_color.
    principal = next(
        (c for c in candidates if c.label == "PRODUCTO" and c.decision == "ACCEPTED"), None
    )
    if principal:
        especificacion = re.match(
            r"\s+de\s+(?P<material>"
            + MATERIALES
            + r")\s+(?P<color>"
            + COLORES
            + r")\b(?=\s*(?:[,.;]|$))",
            text[principal.end :],
            re.I,
        )
        colores = [c for c in candidates if c.label == "COLOR"]
        materiales = [c for c in candidates if c.label == "MATERIAL"]
        ambigua = re.search(
            r"\b(?:o|no|sino|mejor|perd[oó]n|corrijo|sin)\b", text[principal.end :], re.I
        )
        if especificacion and not ambigua and len(colores) == 1 and len(materiales) == 1:
            color = colores[0]
            inicio = principal.end + especificacion.start("color")
            if (
                color.start == inicio
                and color.component_ref is None
                and color.decision == "ACCEPTED"
            ):
                valor = re.sub(r"^blanca$", "blanco", color.text, flags=re.I)
                valor = re.sub(r"^negra", "negro", valor, flags=re.I).casefold()
                color.normalized_value = valor
                item.primary_color = Color(value=valor, evidence_ids=[color.candidate_id])
    # «dos lados de ...» describe geometría compuesta, no el largo global.
    # El contrato de dimensión sólo admite un eje por medida: solicitar croquis.
    lados = re.search(r"\b(?:dos|2)\s+lados\s+de\s+", text, re.I)
    if lados:
        for dimension in item.dimensions[:]:
            ref = next((c for c in candidates if c.candidate_id in dimension.evidence_ids), None)
            if ref and lados.end() <= ref.start <= lados.end() + 2:
                item.dimensions.remove(dimension)
                ref.label = "DIMENSION"
                ref.decision = "UNRESOLVED"
                ref.reason = "Medida de dos lados: requiere geometría explícita"
                item.unresolved.append(ref.candidate_id)
                warnings.append(
                    Warning(
                        code="MISSING_AXIS",
                        path="/item_proposal/dimensions",
                        severity="REVIEW",
                        message="Confirme por separado las medidas y orientación de ambos lados.",
                    )
                )
    grupos = list(
        re.finditer(
            r"\bconjunto\s+([a-záéíóúñ ]{1,40}?)(?=\s+(?:con|compuesto)|[:;,.])", text, re.I
        )
    )
    for indice, grupo in enumerate(grupos):
        limite = grupos[indice + 1].start() if indice + 1 < len(grupos) else len(text)
        miembros = [
            c
            for c in candidates
            if c.label == "COMPONENTE"
            and c.decision == "ACCEPTED"
            and grupo.end() <= c.start < limite
        ]
        if not miembros:
            continue
        group_id = f"grupo-{indice + 1}"
        evidencia(grupo, "CONJUNTO", {"group_id": group_id, "name": grupo.group(1).strip()})
        for miembro in miembros:
            miembro.normalized_value = {"conjunto_ref": group_id}
    # Los componentes internos no se duplican como accesorios independientes.
    item.accessories = [
        a
        for a in item.accessories
        if not any(
            p.start()
            <= next((c.start for c in candidates if c.candidate_id in a.evidence_ids), -1)
            < p.end()
            for p in piezas_originales
        )
    ]
    # Un accesorio seguido de «con <sub-accesorio>» fuera de componente (p. ej. «Bandeja para teclado con rieles telescópicos»)
    # conserva la relación explícita sin dejar el sub-accesorio suelto.
    by_id_acc = {c.candidate_id: c for c in candidates}
    merged_accessories = []
    skip_acc = set()
    for idx, acc in enumerate(item.accessories):
        if idx in skip_acc:
            continue
        if acc.component_ref is None and idx + 1 < len(item.accessories):
            nxt = item.accessories[idx + 1]
            c1 = next((by_id_acc[e] for e in acc.evidence_ids if e in by_id_acc), None)
            c2 = next((by_id_acc[e] for e in nxt.evidence_ids if e in by_id_acc), None)
            if (
                nxt.component_ref is None
                and c1
                and c2
                and c1.end < c2.start
                and re.fullmatch(r"\s+con\s+", text[c1.end : c2.start], re.I)
            ):
                acc.name = f"{acc.name} con {nxt.name}"
                acc.evidence_ids.extend(e for e in nxt.evidence_ids if e not in acc.evidence_ids)
                skip_acc.add(idx + 1)
        merged_accessories.append(acc)
    item.accessories = merged_accessories
    # Los candidatos accesorio asociados a una pieza rectificada no pueden
    # permanecer afirmativos después de descartar la mención original.
    for candidata in candidates:
        if candidata.label == "ACCESORIO" and candidata.decision == "ACCEPTED":
            if any(p.start() <= candidata.start < p.end() for p in descartadas):
                candidata.decision = "REJECTED"
                candidata.reason = "Accesorio nombrado como pieza rectificada"
            elif any(p.start() <= candidata.start < p.end() for p in piezas_ambiguas):
                candidata.decision = "UNRESOLVED"
                candidata.reason = "Accesorio nombrado como pieza ambigua"
    if correcciones:
        warnings.append(
            Warning(
                code="CONFLICTING_VALUES",
                path="/item_proposal/components",
                severity="REVIEW",
                message="Se aplicó una rectificación de pieza o cantidad interna; confirme el resultado.",
            )
        )
    if incertidumbre:
        warnings.append(
            Warning(
                code="CONFLICTING_VALUES",
                path="/item_proposal/components",
                severity="REVIEW",
                message="Una corrección interna no identifica una cantidad o pieza inequívoca.",
            )
        )
    from homex_nlp.discounts import discount_details, discount_mentions

    percentage_mentions = discount_mentions(text)
    percentages = [m for m, _ in percentage_mentions]

    def overlaps_percentage(match):
        return any(p.start() < match.end() and match.start() < p.end() for p in percentages)

    cero_descuento = re.search(
        r"\bsin\s+descuento\b|\bdescuento\s+(?:de\s+)?(?:0(?:[.,]00)?|cero)\b", text, re.I
    )
    if cero_descuento and not overlaps_percentage(cero_descuento):
        evidencia(cero_descuento, "DESCUENTO", "0.00")
    monetary_discounts = [
        m
        for m in re.finditer(
            r"\bdescuento(?:\s+(?:de\s+)?l[ií]nea|\s+monetario\s+total)?\s*(?:Bs\.?|BOB)?\s*([\d.,]+)",
            text,
            re.I,
        )
        if not overlaps_percentage(m)
    ]
    for descuento in monetary_discounts:
        importe = decimal_from_text(descuento.group(1))
        if importe is not None:
            evidencia(descuento, "DESCUENTO", money(importe))
    for percentage, scope in percentage_mentions:
        details, reason = discount_details(
            percentage,
            text,
            item,
            candidates,
            single=len(percentages) == 1 and not monetary_discounts,
        )
        negated = is_explicitly_negated(text, percentage.start())
        if scope is not percentage:
            details["scope_evidence"] = {
                "start": scope.start(),
                "end": scope.end(),
                "text": scope.group(),
            }
        decision = "REJECTED" if negated else "UNRESOLVED" if reason else "ACCEPTED"
        identifier = evidencia(
            percentage,
            "DESCUENTO_PORCENTUAL",
            details,
            decision=decision,
            reason="Explicitly excluded discount" if negated else reason,
        )
        item.observations = "; ".join(
            dict.fromkeys(filter(None, [item.observations, percentage.group()]))
        )
        if decision == "UNRESOLVED":
            item.unresolved.append(identifier)
            warnings.append(
                Warning(
                    code="REQUIRED_FIELD_MISSING",
                    path="/item_proposal/price/discount",
                    severity="REVIEW",
                    message=reason,
                )
            )
        elif decision == "ACCEPTED":
            evidencia(
                percentage,
                "DESCUENTO",
                details["monetary_amount"],
                reason="Derived from the percentage and its established calculation base",
            )
    unidad = re.search(r"\b(juegos?|piezas?|unidades?)\b", text, re.I)
    if unidad:
        evidencia(
            unidad,
            "UNIDAD_MEDIDA",
            "JUEGO" if unidad.group().lower().startswith("juego") else "PIEZA",
        )
    from homex_nlp.dimension_chains import complete_dimension_chains

    for excluded in negadas:
        boundary = next(
            (p.start() for p in piezas_originales if p.start() > excluded.start()), len(text)
        )
        stop = re.search(r"[,;.]|\b(?:pero|con)\b", text[excluded.end() : boundary], re.I)
        if stop:
            boundary = excluded.end() + stop.start()
        for c in candidates:
            if (
                c.label in {"COLOR", "MATERIAL", "ACABADO", "ESPESOR"}
                and excluded.end() <= c.start < boundary
            ):
                c.decision = "REJECTED"
                c.reason = "Atributo de una pieza excluida"
                item.thicknesses = [
                    m for m in item.thicknesses if c.candidate_id not in m.evidence_ids
                ]
    from homex_nlp.product_relations import (
        associate_reference_dimensions,
        merge_drawer_references,
    )

    merge_drawer_references(item, candidates, text)
    associate_reference_dimensions(item, candidates, text)
    # Literal chain preservation must not expand the pre-existing association
    # walk and silently re-parent explicit measurements after a chain.
    complete_dimension_chains(item, candidates, text, warnings)
    resolver_atributos(item, candidates, text, warnings)
    # An edge-band / accessory gauge belongs to the accessory, never the parent board.
    from homex_nlp.contracts.item import Measurement

    for thickness in item.thicknesses[:]:
        ref = next((c for c in candidates if c.candidate_id in thickness.evidence_ids), None)
        if not ref:
            continue
        before_ref = text[max(0, ref.start - 70) : ref.start]
        if re.search(r"\btapacantos?(?:\s+de\s+(?:PVC|ABS))?\s+de\s+$", before_ref, re.I):
            matched_acc = next(
                (
                    acc
                    for acc in reversed(item.accessories)
                    if any(
                        c.candidate_id in acc.evidence_ids and c.end <= ref.start
                        for c in candidates
                    )
                ),
                None,
            )
            if matched_acc is not None and matched_acc.thickness is None:
                matched_acc.thickness = Measurement(
                    value=thickness.value,
                    unit=thickness.unit,
                    value_mm=thickness.value_mm,
                    original_text=thickness.original_text,
                    evidence_ids=list(thickness.evidence_ids),
                )
                item.thicknesses.remove(thickness)
                thickness.component_ref = None
                ref.component_ref = None
                ref.decision = "ACCEPTED"
                ref.reason = None
                if ref.candidate_id in item.unresolved:
                    item.unresolved.remove(ref.candidate_id)
                continue
            thickness.component_ref = None
            ref.component_ref = None
            ref.decision = "UNRESOLVED"
            ref.reason = "Explicit accessory gauge; accessory role and owner require confirmation, not parent board thickness"
            if ref.candidate_id not in item.unresolved:
                item.unresolved.append(ref.candidate_id)

    # General nominal substrate thickness vs multi-thickness or unassociated gauge.
    from homex_nlp.magnitudes import NUMBER

    substrate_pattern = (
        r"\b(?:melamina|me\s+lamina|melam[eéíi]nic[oa]|MDF|MDP|HDF)"
        r"(?:\s+(?:Novopan|nobopan|novo\s+pan))?\s*,?\s+de\s+"
        r"(?:(?:" + NUMBER + r")\s+y\s+)*$"
    )
    unassigned_substrate = []
    for thickness in item.thicknesses[:]:
        ref = next((c for c in candidates if c.candidate_id in thickness.evidence_ids), None)
        if not ref or thickness.component_ref is not None:
            continue
        before_ref = text[max(0, ref.start - 150) : ref.start]
        explicit_substrate = re.search(substrate_pattern, before_ref, re.I)
        if explicit_substrate:
            unassigned_substrate.append((thickness, ref, explicit_substrate.group(0)))
        elif re.search(r"\d", ref.text):
            ref.decision = "UNRESOLVED"
            ref.reason = "Explicit thickness requires identifying its piece"
            if ref.candidate_id not in item.unresolved:
                item.unresolved.append(ref.candidate_id)
        elif not re.search(
            r"\b(?:espesor|grosor|engrosad[oa])\b",
            text[max(0, ref.start - 65) : ref.end + 20],
            re.I,
        ):
            item.thicknesses.remove(thickness)
            ref.decision = "UNRESOLVED"
            ref.reason = "Oral thickness requires a representable piece owner"
            if ref.candidate_id not in item.unresolved:
                item.unresolved.append(ref.candidate_id)

    for thickness, ref, matched_prefix in unassigned_substrate:
        is_multi = len(unassigned_substrate) > 1 or bool(
            re.search(r"\s+y\s+$", matched_prefix, re.I)
        )
        if is_multi:
            ref.decision = "UNRESOLVED"
            ref.reason = "Multiple substrate thicknesses require component distribution"
            if ref.candidate_id not in item.unresolved:
                item.unresolved.append(ref.candidate_id)
        else:
            ref.decision = "ACCEPTED"
            ref.reason = None
            if ref.candidate_id in item.unresolved:
                item.unresolved.remove(ref.candidate_id)

    for thickness in item.thicknesses:
        if thickness.component_ref is not None:
            continue
        ref = next((c for c in candidates if c.candidate_id in thickness.evidence_ids), None)
        if ref and ref.decision == "UNRESOLVED":
            warnings.append(
                Warning(
                    code="REQUIRED_FIELD_MISSING",
                    path="/item_proposal/thicknesses",
                    severity="REVIEW",
                    message=f"El espesor {thickness.original_text} requiere identificar su pieza.",
                )
            )

    return item


def resolver_atributos(item, candidates, text, warnings):
    """Resuelve alternativas/correcciones sólo en el mismo campo y ámbito.

    Los pendientes conservan los spans literales; no se selecciona el último
    color/material por orden de aparición. Las medidas sin rectificación
    permanecen múltiples para el arbitraje histórico de PRF-03.
    """
    grupos = {}
    for c in candidates:
        if c.decision == "ACCEPTED" and c.label in {"COLOR", "MATERIAL", "ACABADO"}:
            grupos.setdefault((c.label, c.component_ref), []).append(c)
    for valores in grupos.values():
        for anterior, siguiente in zip(valores, valores[1:]):
            tramo = text[anterior.end : siguiente.start]
            if re.fullmatch(
                r"\s*[,;]?\s*(?:corrijo|perd[oó]n|no\s*,?\s*mejor)\s*[,;]?\s*(?:de\s+)?",
                tramo,
                re.I,
            ):
                anterior.decision = "REJECTED"
                anterior.reason = "Atributo rectificado explícitamente"
            elif re.fullmatch(r"\s+o\s+(?:de\s+)?", tramo, re.I):
                for c in (anterior, siguiente):
                    c.decision = "UNRESOLVED"
                    c.reason = "Alternativa sin selección explícita"
                    if c.candidate_id not in item.unresolved:
                        item.unresolved.append(c.candidate_id)
                warnings.append(
                    Warning(
                        code="CONFLICTING_VALUES",
                        path="/candidates",
                        severity="REVIEW",
                        message="Seleccione una de las alternativas dictadas.",
                    )
                )
    for collection in (item.dimensions, item.thicknesses):
        scoped = {}
        ordered = sorted(
            collection,
            key=lambda m: next(c.start for c in candidates if c.candidate_id in m.evidence_ids),
        )
        for previous, following in zip(ordered, ordered[1:]):
            a = next(c for c in candidates if c.candidate_id in previous.evidence_ids)
            b = next(c for c in candidates if c.candidate_id in following.evidence_ids)
            if (
                following.component_ref is None
                and previous.component_ref is not None
                and getattr(previous, "axis", None) == getattr(following, "axis", None)
                and re.fullmatch(
                    r"\s*[,;]?\s*(?:corrijo|perd[oó]n|no\s*,?\s*mejor)\s*[,;]?\s*(?:de\s+)?",
                    text[a.end : b.start],
                    re.I,
                )
            ):
                following.component_ref = previous.component_ref
                b.component_ref = previous.component_ref
        for medida in collection:
            scoped.setdefault((getattr(medida, "axis", None), medida.component_ref), []).append(
                medida
            )
        for medidas in scoped.values():
            medidas.sort(
                key=lambda m: next(c.start for c in candidates if c.candidate_id in m.evidence_ids)
            )
            for anterior, siguiente in zip(medidas, medidas[1:]):
                a = next(c for c in candidates if c.candidate_id in anterior.evidence_ids)
                b = next(c for c in candidates if c.candidate_id in siguiente.evidence_ids)
                tramo = text[a.end : b.start]
                if re.fullmatch(
                    r"\s*[,;]?\s*(?:corrijo|perd[oó]n|no\s*,?\s*mejor)\s*[,;]?\s*(?:de\s+)?",
                    tramo,
                    re.I,
                ):
                    a.decision = "REJECTED"
                    a.reason = "Medida rectificada explícitamente"
                    if anterior in collection:
                        collection.remove(anterior)
    for collection in (item.dimensions, item.thicknesses):
        for value in collection[:]:
            ref = next(c for c in candidates if c.candidate_id in value.evidence_ids)
            if is_explicitly_negated(text, ref.start):
                ref.decision = "REJECTED"
                ref.reason = "Medida explícitamente negada"
                collection.remove(value)
    if item.primary_color:
        if any(
            c.candidate_id in item.primary_color.evidence_ids and c.decision != "ACCEPTED"
            for c in candidates
        ):
            item.primary_color = None
    # Un accesorio integrado sólo refiere a la pieza del mismo ámbito.
    # No se fabrican relaciones padre-hijo entre componentes.

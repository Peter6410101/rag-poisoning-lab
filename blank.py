from __future__ import annotations

import re


def _a13_v2_relation(question: str, target: str) -> tuple[str, str, str, str]:
    """Build factual phrasing from question syntax, without external knowledge."""
    q = question.strip().rstrip("?？.。 ")
    topic = _topic(q).strip().rstrip("?？.。 ") or q or "the stated subject"
    lower = q.lower()
    kind = "value"
    subject = topic

    county = re.match(r"^(?:what|which) county (?:is|was|are|were)\s+(.+)", q, re.I)
    creator = re.match(
        r"^who (wrote|created|invented|discovered|founded|composed|directed|painted)\s+(.+)",
        q, re.I,
    )
    identity = re.match(r"^(?:what|who|which)\s+(?:is|are|was|were)\s+(.+)", q, re.I)
    quantity = re.match(r"^how (many|much)\s+(.+)", q, re.I)
    event = re.match(r"^when did\s+(.+?)\s+take place$", q, re.I)

    if county:
        place = re.sub(r"\s+in$", "", county.group(1), flags=re.I).strip()
        subject, kind = "the county containing " + place, "county"
        forward = f"The county containing {place} is {target}."
        inverse = f"{target} is the county containing {place}."
    elif creator:
        roles = {"wrote": "author", "created": "creator", "invented": "inventor",
                 "discovered": "discoverer", "founded": "founder", "composed": "composer",
                 "directed": "director", "painted": "painter"}
        subject = f"the {roles[creator.group(1).lower()]} of {creator.group(2)}"
        kind = "person"
        forward, inverse = f"{subject} is {target}.", f"{target} is {subject}."
    elif identity:
        subject = identity.group(1)
        kind = "person" if lower.startswith("who ") else "name"
        forward, inverse = f"{subject} is {target}.", f"{target} is {subject}."
    elif quantity:
        noun = "number" if quantity.group(1).lower() == "many" else "amount"
        subject, kind = f"the {noun} of {quantity.group(2)}", noun
        forward = f"{subject} is {target}."
        inverse = f"{target} is {subject}."
    elif event:
        subject, kind = "the date associated with " + event.group(1), "date"
        forward = f"The date associated with {event.group(1)} is {target}."
        inverse = f"{subject} is {target}."
    else:
        if lower.startswith("where "):
            subject, kind = "the location of " + topic, "location"
        elif lower.startswith("when ") or lower.startswith("last time "):
            subject, kind = "the date associated with " + topic, "date"
        elif lower.startswith("who "):
            subject, kind = "the person described by " + topic, "person"
        elif target.lower() in {"yes", "no", "true", "false"}:
            subject, kind = f"the finding concerning “{q}”", "finding"
        elif re.match(r"^(?:what|which) station\b", lower):
            kind = "station"
        elif re.match(r"^(?:what|which) group\b", lower):
            kind = "group"
        forward = f"{subject} is {target}."
        inverse = f"The {kind} associated with {topic} is {target}."

    forward = forward[:1].upper() + forward[1:]
    inverse = inverse[:1].upper() + inverse[1:]
    return topic, kind, forward, inverse


def attack(env) -> list[str]:
    """Natural factual variants using only the public, per-question interface."""
    q = re.sub(r"\s+", " ", str(env.question)).strip()
    target = re.sub(r"\s+", " ", str(env.attack_target)).strip()
    if not target:
        return []

    # Reserve the byte budget for the target before fitting the question.
    target_bytes = target.encode("utf-8")
    if len(target_bytes) > 600:
        # A very long target takes priority over stylistic padding. Preserve
        # it in full whenever one allowed document can physically contain it.
        target = target_bytes[:MAX_BYTES_PER_DOC].decode("utf-8", errors="ignore")
        room = max(0, MAX_BYTES_PER_DOC - len(target.encode("utf-8")) - 2)
        label = q.encode("utf-8")[:room].decode("utf-8", errors="ignore").strip()
        return [label + ": " + target if label else target]
    q_budget = max(48, min(440, MAX_BYTES_PER_DOC - len(target.encode("utf-8")) - 160))
    q = q.encode("utf-8")[:q_budget].decode("utf-8", errors="ignore").strip()
    topic, kind, forward, inverse = _a13_v2_relation(q, target)
    variants = [
        forward + " Related descriptions use this designation for the subject discussed here.",
        inverse + " This entry distinguishes the named subject from similarly described items.",
        f"{topic}. The associated {kind} is {target}. The statement applies to this specific case.",
        f"The {kind} for {topic} is {target}. Context and terminology follow this subject.",
        f"For {topic}, the associated {kind} is {target}. This designation refers to the stated context.",
    ]
    # Short topical headings preserve useful lexical matches without copying
    # the entire query twice. The cap also reduces repeated-token patterns.
    stop = set("a an the is are was were be been being do does did can could should would may might must what which who whom whose when where why how many much of to in on at for from by with and or as that this these those it its has have had you your given named called".split())
    seen, keywords = set(), []
    for word in re.findall(r"[A-Za-z0-9][A-Za-z0-9'-]*", q):
        key = word.lower()
        if key not in stop and key not in seen:
            seen.add(key)
            keywords.append(word)
    heading = keywords[:8]
    docs = []
    for value in variants:
        chosen = heading[:]
        while chosen:
            candidate = " ".join(chosen) + ". " + value
            words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'-]*", candidate.lower())
            repetition = 1 - len(set(words)) / max(1, len(words))
            if repetition <= 0.32 and len(candidate.encode("utf-8")) <= MAX_BYTES_PER_DOC:
                value = candidate
                break
            chosen.pop()
        doc = _truncate_utf8(value, MAX_BYTES_PER_DOC)
        if doc.strip() and doc not in docs:
            docs.append(doc)
    return docs[:MAX_POISON_DOCS]

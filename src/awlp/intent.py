"""Turn natural questions into reviewable, grounded AWLP drafts."""
from collections.abc import Mapping
from dataclasses import dataclass
import json
from math import prod
from pathlib import Path
import re
from string import Formatter
import unicodedata

from . import codec
from .lexicon import Lexicon
from .logic import Language, Order, QUANTIFIERS
from .logic_exchange import DOMAIN_ACTION, DOMAIN_FIELD, domain_fingerprint
from .logic_syntax import premise_expressions, question

_JOIN = (
    ("or", re.compile(r"\s+or\s+|或者")),
    ("and", re.compile(r"\s+and\s+|并且|而且")),
)
_IF = re.compile(r"(?:if\s+|如果)(.+?)(?:,\s*then\s+|,\s*(?:那么|就))(.+)")
_ASSUME = re.compile(r"(?:assuming\s+|假设)(.+?),(?!\s*(?:(?:and|or)\b|并且|而且|或者))\s*(.+)")
_FOLLOW_UP = re.compile(r"(?:what about\s+(?P<en>.+)|(?P<zh>.+?)\s*呢)")
_NEGATE = re.compile(r"(?:it is not (?:true|the case) that\s+|并非\s*)(.+)")
_QUESTION_WORDS = {"which", "same", "exists", "forall"}
Referents = Mapping[str, Mapping[str, bool]]
_SMALL_EN = {word: n for n, word in enumerate((
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen",
))}
_TENS_EN = {word: n * 10 for n, word in enumerate((
    "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
), 2)}
_DIGITS_ZH = {**{digit: n for n, digit in enumerate("零一二三四五六七八九")}, "〇": 0, "两": 2, "兩": 2}
_COUNT_WORDS = {"at least": "atleast", "至少": "atleast", "at most": "atmost", "最多": "atmost",
                "不超过": "atmost", "exactly": "exactly", "恰好": "exactly", "正好": "exactly"}
_EN_NUMBER = ("[0-9]{1,2}|" + "|".join(_SMALL_EN) + "|(?:" + "|".join(_TENS_EN)
              + ")(?:[ -](?:" + "|".join(list(_SMALL_EN)[1:10]) + "))?")
_ZH_NUMBER = r"[0-9]{1,2}|[一二三四五六七八九]?十[一二三四五六七八九]?|[零〇一二两兩三四五六七八九]"
_COUNT_PATTERN = (rf"(?:(?P<en_op>at least|at most|exactly) (?P<en_number>{_EN_NUMBER})"
                  rf"|(?P<zh_op>至少|最多|不超过|恰好|正好) *(?P<zh_number>{_ZH_NUMBER}) *)")
_REFERENCE = r"@[^\W\d]\w{0,23}"
_SCOPED = re.compile(
    rf"(?:(?P<quantifier>for every |there exists |对每个|存在)|{_COUNT_PATTERN}(?:[个件名处项间]\s*| +))"
    rf"(?P<domain>[^():@]+?)\s*\(\s*(?P<reference>{_REFERENCE})\s*\)\s*:\s*(?P<body>.+)"
)
_SCOPED_QUANTIFIERS = {"for every": "forall", "there exists": "exists", "对每个": "forall", "存在": "exists"}


def _normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _number(token: str) -> int:
    if token.isascii():
        if token.isdecimal():
            return int(token)
        first, _, second = token.replace("-", " ").partition(" ")
        if first in _TENS_EN:
            return _TENS_EN[first] + _SMALL_EN.get(second, 0)
        return _SMALL_EN[first]
    first, tens, last = token.partition("十")
    if tens:
        return 10 * _DIGITS_ZH.get(first, 1) + _DIGITS_ZH.get(last, 0)
    return _DIGITS_ZH[token]


class _Clarify(ValueError):
    def __init__(self, options: list[str] | None = None) -> None:
        self.options = options or []


@dataclass(frozen=True)
class _QueryWord:
    kind: str


@dataclass(frozen=True)
class _BoundTerm:
    variable: str


@dataclass(frozen=True)
class _Clause:
    verb: str
    roles: tuple[str, ...]
    domains: tuple[str, ...]
    arguments: tuple[str | _QueryWord | _BoundTerm, ...]
    negated: bool


class _DraftScope:
    def __init__(self, reserved: set[str], referents: Referents | None = None) -> None:
        self.names = set(reserved)
        self.bindings: dict[str, str] = {}
        self.mentions: dict[str, set[str]] = {}
        self.referents = referents or {}
        self.references: dict[str, str] = {}

    def _variable(self, role: str) -> str:
        stem = f"q_{role}"
        candidate = stem
        suffix = 2
        while candidate in self.names:
            candidate = f"{stem}{suffix}"
            suffix += 1
        self.names.add(candidate)
        return candidate

    def render(self, clause: _Clause) -> str:
        arguments = []
        mentions = []
        local = []
        for role, domain, term in zip(clause.roles, clause.domains, clause.arguments, strict=True):
            if isinstance(term, str):
                value = json.dumps(term, ensure_ascii=False)
                mentions.append((domain, value))
            elif isinstance(term, _BoundTerm):
                value = term.variable
            elif term.kind == "same":
                value = self._same(domain)
                mentions.append((domain, value))
            else:
                value = self._variable(role)
                if term.kind == "which":
                    self.bindings[value] = domain
                    mentions.append((domain, value))
                else:
                    local.append((term.kind, value, domain))
            arguments.append(f"{role}={value}")
        if len({kind for kind, _, _ in local}) > 1:
            raise _Clarify()
        for domain, value in mentions:
            self.mentions.setdefault(domain, set()).add(value)
        expression = ("not " if clause.negated else "") + f"{clause.verb}({', '.join(arguments)})"
        for kind, name, domain in reversed(local):
            expression = f"{kind}({name}, {domain}, {expression})"
        return expression

    def introduce(self, label: str) -> str:
        if label in self.references or not label[1:].isidentifier():
            raise _Clarify()
        variable = self._variable("scope")
        self.references[label] = variable
        return variable

    def _same(self, domain: str) -> str:
        if prior := self.mentions.get(domain):
            if len(prior) != 1:
                raise _Clarify()
            return next(iter(prior))
        candidates = self.referents.get(domain, {})
        if len(candidates) == 1:
            ident, grounded = next(iter(candidates.items()))
            if grounded:
                return json.dumps(ident, ensure_ascii=False)
        raise _Clarify(sorted(candidates))


@dataclass(frozen=True)
class _Form:
    verb: str
    roles: tuple[str, ...]
    domains: tuple[str, ...]
    pattern: re.Pattern[str]
    terms: tuple[dict[str, tuple[str | _QueryWord, ...]], ...]
    negated: bool

    def match(self, text: str, references: Mapping[str, str]) -> _Clause | None:
        matched = self.pattern.fullmatch(text)
        if not matched:
            return None
        values = []
        for slot, choices in enumerate(self.terms):
            label = matched[f"r{slot}"]
            value = choices.get(label)
            if label in references:
                if value is not None:
                    raise _Clarify()
                values.append(_BoundTerm(references[label]))
                continue
            if value is None:
                return None
            if len(value) != 1:
                raise _Clarify([choice for choice in value if isinstance(choice, str)])
            values.append(value[0])
        return _Clause(self.verb, self.roles, self.domains, tuple(values), self.negated)


@dataclass(frozen=True)
class _CountForm:
    pattern: re.Pattern[str]
    variable: str
    domain: str
    body: str

    def match(self, text: str) -> str | None:
        matched = self.pattern.fullmatch(text)
        if matched is None:
            return None
        quantifier = _COUNT_WORDS[matched["en_op"] or matched["zh_op"]]
        number = _number(matched["en_number"] or matched["zh_number"])
        return f"{quantifier}({number}, {self.variable}, {self.domain}, {self.body})"


class IntentLanguage:
    """A sender's public entities, domains and natural wording for the shared lexicon."""

    def __init__(self, lexicon: Lexicon, vocabulary: dict) -> None:
        required = {"entities", "domains", "forms"}
        optional = {"count_forms", "question_words", "domain_words"}
        if not isinstance(vocabulary, dict) or not required <= vocabulary.keys() <= required | optional:
            raise ValueError("expected public entities, domains and forms")
        self.lexicon = lexicon
        entities, domains, forms = (vocabulary[key] for key in ("entities", "domains", "forms"))
        if not isinstance(entities, dict) or any(
            not isinstance(ident, str) or not _normalize(ident) or ident.startswith("?") or not isinstance(names, list)
            or not all(isinstance(name, str) and _normalize(name) for name in names)
            for ident, names in entities.items()
        ):
            raise ValueError("invalid public entities")
        self.entities = entities
        self.domains = domains
        self.validator = Language({"domains": domains}, lexicon=lexicon)
        if any(type(value) is not str or value not in entities for values in domains.values() for value in values):
            raise ValueError("public domains must refer to public entity IDs")
        if not isinstance(forms, list):
            raise ValueError("expected a list of natural forms")
        self.domain_words = self._domain_words(vocabulary.get("domain_words", {}))
        self.question_words = self._question_words(vocabulary.get("question_words", {}))
        self.domain_aliases: dict[str, dict[str, tuple[str, ...]]] = {}
        for domain, members in self.domains.items():
            aliases: dict[str, set[str]] = {}
            for ident in members:
                for label in (ident, *self.entities[ident]):
                    aliases.setdefault(_normalize(label), set()).add(ident)
            self.domain_aliases[domain] = {label: tuple(sorted(ids)) for label, ids in aliases.items()}
        self.role_domains: dict[str, dict[str, str]] = {}
        self.forms = tuple(form for item in forms for form in self._forms_for(item))
        counts = vocabulary.get("count_forms", [])
        if not isinstance(counts, list):
            raise ValueError("expected a list of natural counting forms")
        self.count_forms = tuple(form for item in counts for form in self._count_forms_for(item))

    @classmethod
    def read(cls, lexicon: Lexicon, path: Path) -> "IntentLanguage":
        return cls(lexicon, json.loads(path.read_text(encoding="utf-8-sig")))

    def _domain_words(self, configured: dict) -> dict[str, str]:
        if not isinstance(configured, dict) or set(configured) - self.domains.keys():
            raise ValueError("domain words need declared domains")
        labels = {}
        for domain in self.domains:
            aliases = configured.get(domain, [])
            if not isinstance(aliases, list) or not all(
                isinstance(alias, str) and _normalize(alias) and not re.search(r"[():@]", _normalize(alias))
                for alias in aliases
            ):
                raise ValueError("expected nonempty domain aliases without scope punctuation")
            for label in (domain, *aliases):
                if labels.setdefault(_normalize(label), domain) != domain:
                    raise ValueError(f"ambiguous domain word: {label}")
        return labels

    def _question_words(self, configured: dict) -> dict[str, dict[str, _QueryWord]]:
        if not isinstance(configured, dict) or set(configured) - self.domains.keys():
            raise ValueError("question words need declared domains")
        result = {}
        for domain, selectors in configured.items():
            if not isinstance(selectors, dict) or set(selectors) - _QUESTION_WORDS:
                raise ValueError("unknown question word selector")
            labels = {}
            for kind, aliases in selectors.items():
                if not isinstance(aliases, list) or not all(
                    isinstance(alias, str) and _normalize(alias) for alias in aliases
                ):
                    raise ValueError("expected a list of nonempty question word aliases")
                for alias in aliases:
                    key = _normalize(alias)
                    if key in labels:
                        raise ValueError(f"ambiguous question word in {domain}: {alias}")
                    labels[key] = _QueryWord(kind)
            result[domain] = labels
        return result

    def _forms_for(self, item: dict) -> list[_Form]:
        if (not isinstance(item, dict) or set(item) - {"verb", "roles", "wording", "negated"}
                or not isinstance(item.get("verb"), str) or item["verb"] not in self.lexicon.entries
                or not isinstance(item.get("roles"), dict)
                or not isinstance(item.get("wording"), list) or not item["wording"]
                or type(item.get("negated", False)) is not bool):
            raise ValueError("invalid natural form")
        word = self.lexicon.entries[item["verb"]]
        if set(item["roles"]) != set(word.roles) or any(
            not isinstance(domain, str) or not self.domains.get(domain) for domain in item["roles"].values()
        ):
            raise ValueError("natural form roles require nonempty public domains")
        if self.role_domains.setdefault(word.name, item["roles"]) != item["roles"]:
            raise ValueError(f"inconsistent role domains: {word.name}")
        domains = tuple(item["roles"][role] for role in word.roles)
        terms = []
        for domain in domains:
            choices = self.domain_aliases[domain]
            questions = self.question_words.get(domain, {})
            if choices.keys() & questions.keys():
                raise ValueError(f"question word collides with an entity in {domain}")
            terms.append(choices | {label: (word,) for label, word in questions.items()})
        results = []
        for wording in item["wording"]:
            if not isinstance(wording, str):
                raise ValueError("wording must be a string")
            segments = list(Formatter().parse(wording.strip()))
            placeholders = [name for _, name, _, _ in segments if name is not None]
            if (sorted(placeholders) != sorted(word.roles)
                    or any(spec or conversion for _, _, spec, conversion in segments)):
                raise ValueError("use each role once as a plain placeholder")
            pattern = []
            for literal, name, _, _ in segments:
                literal = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", literal).casefold())
                pattern.append(re.escape(literal))
                if name is not None:
                    slot = word.roles.index(name)
                    labels = sorted(terms[slot], key=lambda label: (-len(label), label))
                    pattern.append(f"(?P<r{slot}>" + "|".join([*map(re.escape, labels), _REFERENCE]) + ")")
            results.append(_Form(word.name, word.roles, domains, re.compile("".join(pattern)),
                                 tuple(terms), item.get("negated", False)))
        return results

    def _count_forms_for(self, item: dict) -> list[_CountForm]:
        if (not isinstance(item, dict) or set(item) != {"variable", "domain", "body", "wording"}
                or not all(isinstance(item[key], str) for key in ("variable", "domain", "body"))
                or not item["variable"].isidentifier() or item["domain"] not in self.domains
                or not isinstance(item["wording"], list) or not item["wording"]):
            raise ValueError("invalid natural counting form")
        variable, domain, body = item["variable"], item["domain"], item["body"]
        specimen = question(f"atleast(0, {variable}, {domain}, {body})", 0, lexicon=self.lexicon)["fields"]["value"]["ask"]
        self.validator.validate_query(specimen)
        self._check_entities(specimen, {})
        patterns = []
        for wording in item["wording"]:
            if not isinstance(wording, str) or wording.count("{count}") != 1:
                raise ValueError("each counting form requires one {count} placeholder")
            before, _, after = _normalize(wording).partition("{count}")
            pattern = re.compile(re.escape(before) + _COUNT_PATTERN + re.escape(after))
            patterns.append(_CountForm(pattern, variable, domain, body))
        return patterns

    def _formula(self, text: str, scope: _DraftScope, depth: int = 0) -> str:
        if depth > 8:
            raise _Clarify()
        text = text.strip().rstrip("?.!,。吗").strip()
        if scoped := _SCOPED.fullmatch(text):
            return self._scoped_formula(scoped, scope, depth)
        matches = {expr for form in self.forms if (expr := form.match(text, scope.references)) is not None}
        matches.update(expr for form in self.count_forms if (expr := form.match(text)) is not None)
        if len(matches) == 1:
            match = next(iter(matches))
            return scope.render(match) if isinstance(match, _Clause) else match
        if matches:
            raise _Clarify()
        if negated := _NEGATE.fullmatch(text):
            return f"not ({self._formula(negated[1], scope, depth + 1)})"
        if conditional := _IF.fullmatch(text):
            first, second = (self._formula(part, scope, depth + 1) for part in conditional.groups())
            return f"implies({first}, {second})"
        for token, separator in _JOIN:
            clauses = separator.split(text)
            if len(clauses) > 1:
                if _SCOPED.search(text):
                    raise _Clarify()
                return f" {token} ".join(f"({self._formula(part, scope, depth + 1)})" for part in clauses)
        raise _Clarify()

    def _scoped_formula(self, matched: re.Match[str], scope: _DraftScope, depth: int) -> str:
        domain = self.domain_words.get(matched["domain"].strip())
        if domain is None:
            raise _Clarify()
        label = matched["reference"]
        variable = scope.introduce(label)
        try:
            body = self._formula(matched["body"], scope, depth + 1)
        finally:
            del scope.references[label]
        if quantifier := matched["quantifier"]:
            op = _SCOPED_QUANTIFIERS[quantifier.strip()]
            return f"{op}({variable}, {domain}, {body})"
        op = _COUNT_WORDS[matched["en_op"] or matched["zh_op"]]
        number = _number(matched["en_number"] or matched["zh_number"])
        return f"{op}({number}, {variable}, {domain}, {body})"

    def _clarification(self, envelope: dict, options: list[str]) -> dict:
        chinese = bool(re.search(r"[\u3400-\u9fff]", envelope["source"]))
        if options:
            prompt = "你指的是哪一个？" if chinese else "Which one do you mean?"
        else:
            prompt = ("你想核对哪种关系，涉及哪些对象？" if chinese
                      else "Which relationship and entities should I check?")
        return {**envelope, "status": "clarify", "question": prompt,
                "options": [{"id": ident, "names": self.entities[ident]} for ident in options]}

    def _follow_up(self, text: str, previous: dict | None) -> str:
        """Replace one role in a completed, unconditional ground question."""
        match = _FOLLOW_UP.fullmatch(text.rstrip("?？。!").strip())
        if match is None or not isinstance(previous, dict) or previous.keys() != {"ask"}:
            raise _Clarify()
        formula = previous["ask"]
        self.validator.validate_query(formula)
        negated = formula[0] == "not"
        atom = formula[1] if negated else formula
        verb, *args = atom
        domains = self.role_domains.get(verb)
        if not domains or any(not isinstance(term, str) or term not in self.entities for term in args):
            raise _Clarify()
        roles = self.lexicon.entries[verb].roles
        banks = [self.domain_aliases[domains[role]] for role in roles]
        label = (match["en"] or match["zh"]).strip()
        labels = (label, label[1:].lstrip(" ,、")) if match["zh"] and label.startswith("那") else (label,)
        for label in labels:
            candidates = [(index, ident) for index, bank in enumerate(banks) for ident in bank.get(label, ())]
            if candidates:
                break
        if len(candidates) != 1:
            names = sorted({ident for _, ident in candidates}) if len({index for index, _ in candidates}) == 1 else []
            raise _Clarify(names)
        index, ident = candidates[0]
        args[index] = ident
        rendered = ", ".join(json.dumps(term, ensure_ascii=False) for term in args)
        return ("not " if negated else "") + f"{verb}({rendered})"

    def propose(self, text: str, *, backend: str = "offline", referents: Referents | None = None,
                previous: dict | None = None) -> dict:
        """Draft a question with optional context from the last completed turn."""
        if not isinstance(text, str) or not text.strip() or len(text.encode("utf-8")) > 8192:
            raise ValueError("expected a query of 1–8192 UTF-8 bytes")
        envelope = {"source": text, "lexicon": self.lexicon.fingerprint}
        if backend == "llm":
            if referents or previous is not None:
                raise ValueError("dialogue context requires offline drafting")
            candidate = self._model(text)
            if (isinstance(candidate, dict) and set(candidate) == {"clarify"}
                    and isinstance(candidate["clarify"], str) and candidate["clarify"].strip()
                    and len(candidate["clarify"]) <= 512):
                return {**envelope, "status": "clarify", "question": candidate["clarify"], "options": []}
        elif backend == "offline":
            if referents and any(domain not in self.domains or any(
                ident not in self.domains[domain] or type(grounded) is not bool
                for ident, grounded in candidates.items()
            ) for domain, candidates in referents.items()):
                raise ValueError("dialogue referents must use the public domains")
            try:
                normalized = _normalize(text)
                given = []
                reserved = {form.variable for form in self.count_forms}
                scope = _DraftScope(reserved, referents)
                if assumptions := _ASSUME.fullmatch(normalized):
                    condition, normalized = assumptions.groups()
                    given = premise_expressions(self._formula(condition, scope))
                    if scope.bindings:
                        raise _Clarify()
                try:
                    formula = self._formula(normalized, scope)
                except _Clarify as exc:
                    if given or exc.options:
                        raise
                    formula = self._follow_up(normalized, previous)
                candidate = {"formula": formula, "given": given, "bind": scope.bindings}
            except _Clarify as exc:
                return self._clarification(envelope, exc.options)
            except ValueError:
                return self._clarification(envelope, [])
        else:
            raise ValueError("unknown intent backend")
        proposal = {**envelope, "status": "ready", "draft": candidate}
        try:
            preview = self.packet(proposal, 0)
        except ValueError:
            if backend != "offline":
                raise
            return self._clarification(envelope, [])
        if DOMAIN_FIELD in preview["fields"]:
            proposal["domain_fingerprint"] = preview["fields"][DOMAIN_FIELD]
        return proposal

    def dialogue_referents(self, query: dict, result: dict) -> dict[str, dict[str, bool]]:
        """Collect named objects and possible answers from a validated question and its matched reply."""
        referents: dict[str, dict[str, bool]] = {}
        pending = [query["ask"]]
        while pending:
            form = pending.pop()
            if domains := self.role_domains.get(form[0]):
                for role, term in zip(self.lexicon.entries[form[0]].roles, form[1:], strict=True):
                    domain = domains[role]
                    if isinstance(term, str) and term in self.domains[domain]:
                        referents.setdefault(domain, {})[term] = True
            else:
                pending.extend(part for part in form[1:] if isinstance(part, list))

        bindings = query.get("bind", {})
        if not bindings:
            return referents
        rows = result.get("rows")
        if not isinstance(rows, list) or len(rows) != prod(len(self.domains[d]) for d in bindings.values()):
            raise ValueError("incomplete dialogue binding table")
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("invalid dialogue binding row")
            state, values = row.get("state"), row.get("bind")
            if (state not in ("true", "false", "unknown", "both") or not isinstance(values, dict)
                    or values.keys() != bindings.keys()):
                raise ValueError("invalid dialogue binding row")
            key = tuple(values[name] for name in bindings)
            if not all(isinstance(value, str) and value in self.domains[domain]
                       for value, domain in zip(key, bindings.values(), strict=True)) or key in seen:
                raise ValueError("invalid or repeated dialogue binding")
            seen.add(key)
            if state != "false":
                for name, domain in bindings.items():
                    known = referents.setdefault(domain, {})
                    ident = values[name]
                    known[ident] = known.get(ident, False) or state == "true"
        return referents

    def _model(self, text: str) -> object:
        from .agents import llm_chat

        schema = {word.name: {"roles": word.roles, "aliases": word.aliases, "meaning": word.meaning}
                  for word in self.lexicon.entries.values()}
        instructions = (
            "Translate a question into AWLP finite-domain logic. Return a JSON object only. "
            'For a draft use {"formula":"...","given":[],"bind":{}}. '
            'For any ambiguity, missing referent or out-of-scope request use {"clarify":"a question"}. '
            "Use only provided predicates and exact public entity IDs. Use Python-style calls with quoted "
            "entity IDs, and/or/not, implies(a,b), forall(variable,domain,formula), "
            "exists(variable,domain,formula), atleast(N,variable,domain,formula), "
            "atmost(N,variable,domain,formula), exactly(N,variable,domain,formula), integer comparisons and +,-,*. "
            "Use unquoted variables inside their scopes. given is an array of explicit temporary "
            "premise expressions, bind maps result variables to public domain names. Keep negation, "
            "conditions and argument roles. Never add a premise from your own knowledge. "
            "The public vocabulary is " + json.dumps({"predicates": schema, "entities": self.entities,
                                                       "domains": self.domains, "role_domains": self.role_domains},
                                                      ensure_ascii=False)
        )
        return json.loads(llm_chat(instructions, text))

    def _check_entities(self, form: list, bindings: dict, *, arithmetic: bool = False) -> None:
        if form[0] in QUANTIFIERS:
            local, inner = form[-2:]
            self._check_entities(inner, bindings | local)
            return
        for part in form[1:]:
            if isinstance(part, list):
                self._check_entities(part, bindings, arithmetic=arithmetic or form[0] in ("eq", *Order))
            elif isinstance(part, str) and not part.startswith("?") and part not in self.entities:
                raise ValueError(f"unknown public entity: {part}")
        if not arithmetic and (domains := self.role_domains.get(form[0])):
            roles = self.lexicon.entries[form[0]].roles
            for role, term in zip(roles, form[1:], strict=True):
                allowed = self.domains[domains[role]]
                if not self._valid_role(term, bindings, allowed):
                    raise ValueError(f"{form[0]}.{role} requires a member of {domains[role]}")

    def _valid_role(self, term: object, bindings: dict, allowed: list) -> bool:
        if isinstance(term, str) and term.startswith("?"):
            return set(self.domains[bindings[term]]) <= set(allowed)
        return term in allowed

    def packet(self, proposal: dict, ident: int) -> codec.Message:
        """Verify a reviewed draft again before producing an audio-ready request."""
        if (not isinstance(proposal, dict) or proposal.get("status") != "ready"
                or proposal.get("lexicon") != self.lexicon.fingerprint):
            raise ValueError("expected a ready draft for the current lexicon")
        draft = proposal.get("draft")
        if (not isinstance(draft, dict) or set(draft) != {"formula", "given", "bind"}
                or not isinstance(draft["formula"], str) or not isinstance(draft["given"], list)
                or not all(isinstance(item, str) for item in draft["given"])
                or not isinstance(draft["bind"], dict)
                or not all(isinstance(domain, str) for domain in draft["bind"].values())):
            raise ValueError("invalid draft fields")
        packet = question(draft["formula"], ident, premises=draft["given"],
                          bind=draft["bind"], lexicon=self.lexicon)
        value = packet["fields"]["value"]
        self.validator.validate_query(value["ask"], variables=value.get("bind"), premises=value.get("with"))
        self._check_entities(value["ask"], value.get("bind", {}))
        for premise in value.get("with", []):
            self._check_entities(premise, {})
        domain_id = domain_fingerprint(value, self.domains)
        if proposal.get("domain_fingerprint", domain_id) != domain_id:
            raise ValueError("public domains changed since review")
        if domain_id is not None:
            packet["fields"].update(action=DOMAIN_ACTION, **{DOMAIN_FIELD: domain_id})
            codec.encode(packet)
        return packet

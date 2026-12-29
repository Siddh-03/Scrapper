"""Compile a search once. Send short positive terms to boards and evaluate locally."""
import re
from functools import lru_cache

# Only complete tokens are aliases. In particular Java, JavaScript, C, C++ and C# differ.
_GROUPS = (
    ("developer", "engineer", "programmer", "developers", "engineers"),
    ("writer", "writing", "writers"), ("copywriter", "copywriting"),
    ("designers", "designer"), ("intern", "internship", "interns"),
    ("freelance", "freelancer", "freelancing"), ("remote", "wfh", "telecommute"),
    ("react", "reactjs"), ("node", "nodejs"), ("next", "nextjs"),
    ("javascript", "js"), ("typescript", "ts"), ("frontend", "frontenddev"),
    ("sr", "senior"), ("jr", "junior"), ("accountant", "accountants"),
    ("recruiter", "recruiters"), ("marketer", "marketing"),
)
_ALIAS = {word: group[0] for group in _GROUPS for word in group}
_STOP = set("a an the and or of in for to jobs job at".split())
_PAIRS = (("quality assurance", "qa"), ("human resources", "hr"),
          ("search engine optimization", "seo"), ("work from home", "wfh"),
          ("front end", "frontend"), ("back end", "backend"), ("full stack", "fullstack"),
          ("copy writing", "copywriting"), ("machine learning", "ml"))
_TOKEN = re.compile(r'"[^"]*"|[()]|[^\s()"]+')


def _plain(text):
    text = re.sub(r"\b(react|next|node|vue)\.js\b", r"\1js", text.casefold())
    return " ".join(re.findall(r"[\w+#]+", text.replace("_", " ")))


def _words(plain):
    for phrase, token in _PAIRS:
        plain = re.sub(rf"\b{phrase}\b", token, plain)
    return {_ALIAS.get(word, word) for word in plain.split()}


def _parse(tokens):
    """Recursive descent, NOT > implicit or explicit AND > OR."""
    def peek():
        return tokens[-1] if tokens else None

    def unary():
        if peek() == "NOT":
            tokens.pop()
            return ("NOT", unary())
        if peek() == "(":
            tokens.pop()
            expr = either()
            if peek() != ")":
                raise ValueError("Close the parentheses in your search.")
            tokens.pop()
            return expr
        if peek() in (None, "AND", "OR", ")"):
            raise ValueError("Expected a keyword or quoted phrase.")
        token = tokens.pop()
        phrase = token.startswith('"')
        value = _plain(token)
        if not value:
            raise ValueError("Enter a search term.")
        return ("phrase" if phrase else "word", value)

    def both():
        expr = unary()
        while peek() not in (None, ")", "OR"):
            if peek() == "AND":
                tokens.pop()
            expr = ("AND", expr, unary())
        return expr

    def either():
        expr = both()
        while peek() == "OR":
            tokens.pop()
            expr = ("OR", expr, both())
        return expr

    result = either()
    if tokens:
        raise ValueError("Unexpected closing parenthesis.")
    return result


def _seeds(node):
    op, value, *right = node
    if op == "NOT":
        return [""]
    if not right:
        return [value]
    a, b = _seeds(value), _seeds(right[0])
    if op == "OR":
        return list(dict.fromkeys(a + b))
    if len(a) * len(b) > 8:
        raise ValueError("Use at most eight search alternatives.")
    return [f"{x} {y}".strip() for x in a for y in b]


@lru_cache(maxsize=256)
def compile_query(keyword):
    if len(keyword) > 240 or keyword.count('"') % 2:
        raise ValueError("Check quote pairs and keep the search under 241 characters.")
    tokens = _TOKEN.findall(keyword)
    boolean = any(t in ("AND", "OR", "NOT", "(", ")") or t.startswith('"') for t in tokens)
    if not boolean:
        plain = _plain(keyword)
        for phrase, token in _PAIRS:
            plain = re.sub(rf"\b{phrase}\b", token, plain)
        tokens = [w for w in plain.split() if w not in _STOP] or plain.split()
    tree = _parse(tokens[::-1])
    seeds = _seeds(tree) if boolean else [keyword.strip()]
    if not all(seeds) or len(seeds) > 8:
        raise ValueError("Use one to eight alternatives, each with a positive term.")
    if not boolean:
        for a, b in (("developer", "engineer"), ("engineer", "developer"),
                     ("writer", "writing"), ("qa", "quality assurance"),
                     ("hr", "human resources"), ("react", "reactjs")):
            alt = re.sub(rf"\b{a}\b", b, keyword, flags=re.I)
            if alt != keyword:
                seeds.append(alt)
                break
    return tree, tuple(seeds)


@lru_cache(maxsize=1024)
def _term_words(value):
    return frozenset(_words(value))


def keyword_matches(keyword, *texts):
    tree, _ = compile_query(keyword)
    plain = _plain(" ".join(str(t) for t in texts if t))
    words = _words(plain)

    def matches(node):
        op, value, *right = node
        if op == "phrase":
            return f" {value} " in f" {plain} "
        if op == "word":
            return _term_words(value) <= words
        if op == "NOT":
            return not matches(value)
        if op == "AND":
            return matches(value) and matches(right[0])
        return matches(value) or matches(right[0])

    return matches(tree)
